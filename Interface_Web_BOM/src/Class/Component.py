"""Module Component : un composant électronique (une référence distributeur).

Un `Component` regroupe les caractéristiques techniques, le statut de cycle de
vie, les offres (`Offre`) et, via l'IA, la catégorie et les champs extraits de la
datasheet.

Fonctionnalités principales :
    * `find_category`        : classe le composant (catégorie / sous-catégorie) par LLM ;
    * `fill_champs_category` : télécharge la datasheet, l'indexe (RAG) et extrait
                               les champs propres à la catégorie.

Le remplissage des caractéristiques à partir des distributeurs est réalisé par
`Demande.analyse_mpn`.

Fonctions utilitaires : `est_un_vrai_pdf`. Modèle de sortie IA : `Classifier`.
"""


from ..core.Codification_BT import get_champs,SUB_CATEGORIES
import concurrent.futures
from .Offre import Offre
from .AI import Agent_AI
from .RAG import Embeddings
from ..core.API_Distrib import *
import re
# from docling.datamodel.pipeline_options import (PdfPipelineOptions,HeadingHierarchyOptions)
# from docling.document_converter import DocumentConverter, PdfFormatOption,HttpSource
# from docling.datamodel.base_models import InputFormat
# from docling_core.types.doc.document import ImageRefMode
# from docling.chunking import HybridChunker

from seleniumbase import SB
# from selenium.webdriver.chrome.options import Options
import shutil
from pathlib import Path
import requests
from pydantic import BaseModel
import time
import os 


# Dossier de stockage des datasheets téléchargées : <dossier parent>/data/datasheets
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)),"data","datasheets")

class Classifier(BaseModel):
    """Sortie structurée attendue du LLM pour la classification d'un composant.

    Attributes
    ----------
    category : str
        Catégorie du composant.
    sub_category : str
        Sous-catégorie du composant.
    """
    category:str
    sub_category:str
def est_un_vrai_pdf(chemin_fichier: str) -> bool:
    """Vérifie qu'un fichier est réellement un PDF (et non une page HTML d'erreur ou anti-bot).

    Parameters
    ----------
    chemin_fichier : str
        Chemin du fichier à tester.

    Returns
    -------
    bool
        True si le fichier commence par la signature "%PDF" ; False sinon ou si la
        lecture échoue.
    """
    try:
        with open(chemin_fichier, "rb") as f:
            en_tete = f.read(4)
            # Un fichier PDF commence TOUJOURS par b'%PDF'
            return en_tete == b"%PDF"
    except Exception:
        return False

class Component:
    """Composant électronique identifié par une référence distributeur (`mpn`).

    Parameters
    ----------
    mpn : str
        Référence du composant.
    Temp_fonc, Temp_stock : str
        Températures de fonctionnement / de stockage.
    Description : str
        Description commerciale (sert à la catégorisation IA).
    humidity : str
        Niveau de sensibilité à l'humidité.
    Floor_life : str
        Durée de vie après ouverture du conditionnement.
    Rohs, Reach : str
        Statuts de conformité.
    boitier, Dimensions : str
        Type de boîtier et dimensions.
    fabricant : str
        Nom du fabricant.
    status : str
        Cycle de vie : "Actif", "Obsolète", "Non Recommandé", "Autre" ou "Unknown".
    status_details : str
        Détail du statut par distributeur.
    datasheet : str
        URL de la fiche technique (un préfixe "//" est complété en "https:").
    category : tuple[str]
        (catégorie, sous-catégorie) ; ("Unknown", "Unknown") tant que non classé.
    keywords_to_find_equivalent : dict
        Mots-clés de recherche de composants équivalents, par distributeur.

    Attributes
    ----------
    offres : list[Offre]
        Offres (stock, MOQ, prix) de tous les distributeurs.
    md_datasheet : str | None
        Chemin local du PDF de la datasheet téléchargée (None tant qu'elle n'est pas
        téléchargée).
    champs : dict[int, tuple[str, str]]
        {index_du_champ: (nom_du_champ, valeur_extraite)} rempli par `fill_champs_category`.
    """


    # Les paramètres en minuscules (fabricant, datasheet) alimentent les attributs Fabricant / Fiche_Technique.
    def __init__(self,
                 mpn,
                 Temp_fonc="",
                 Description="",
                 Temp_stock="",
                 humidity="",
                 Floor_life="",
                 Rohs="",
                 Reach="",
                 boitier="",
                 Dimensions="",
                 fabricant="",
                 status="Unknown",
                 status_details="",
                 datasheet="",
                 category:tuple[str]=("Unknown","Unknown"),
                 keywords_to_find_equivalent={}):
        """Initialise le composant (voir la classe pour le détail des paramètres).

        Les paramètres `fabricant` et `datasheet` alimentent respectivement les
        attributs `Fabricant` et `Fiche_Technique` ; `status_details` alimente
        `Details_Distributeurs`.
        """
        #Variables modifiables
        self.mpn=mpn
        # URL « protocol-relative » (//site/doc.pdf) -> on force https.
        if datasheet.startswith("//"):
                    datasheet = "https:" + datasheet
        self.Fiche_Technique=datasheet
        self.Temp_fonc = Temp_fonc
        self.Description=Description
        self.Temp_stock=Temp_stock
        self.humidity=humidity
        self.Floor_life=Floor_life
        self.Rohs=Rohs
        self.Reach=Reach
        self.boitier=boitier
        self.Dimensions=Dimensions
        self.Fabricant=fabricant
        self.status=status
        self.Details_Distributeurs=status_details
        self.category=category
        self.keywords_to_find_equivalent = keywords_to_find_equivalent #Dictionnaire qui contient pour chaque distributeur/Fournisseur des mot-clés de recherche de composant équivalent
        # Offres associées à ce composant (une par conditionnement).
        self.offres=[] #Liste offre associé aux mpn entières
        self.parameters = None
        #Variables IA
        # Chemin local du PDF de la datasheet (None tant qu'elle n'est pas téléchargée).
        self.md_datasheet=None
        # Résultats de l'extraction RAG : {index: (nom, valeur)}.
        self.champs={}
        # self.donnees_extraites = {}
        # self.liste_noms_champs_attendus=[]

    def __download_datasheet(self,url):
        """Télécharge la datasheet PDF vers `OUT_DIR/tempo.pdf` et mémorise son chemin.

        Stratégie :
            1. téléchargement direct (`requests`) avec un User-Agent de navigateur ;
            2. si le serveur bloque (403/429) ou renvoie autre chose qu'un PDF, repli sur
               un navigateur automatisé (SeleniumBase en mode UC/headless) qui ouvre
               l'URL et récupère le PDF téléchargé.

        Parameters
        ----------
        url : str
            URL de la datasheet.

        Returns
        -------
        dict
            {"Status": "Success"} ou {"Status": "Failed", ...}.
        """
        # Fichier temporaire de destination de la datasheet.
        destination = os.path.join(OUT_DIR,f"tempo.pdf")
        debut_md = time.time()
        print("# Datasheet Download ...")
        try : 
            # Téléchargement direct avec un User-Agent de navigateur pour limiter les blocages.
            response = requests.get(url,headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36 Edg/156.0.0.0"})
            response.raise_for_status()
            if response.status_code in [403,429]:
                raise ValueError("Erreur 403 ou 429")
            with open(destination, 'wb') as f:
                f.write(response.content)
            # Certains sites renvoient une page HTML (anti-bot) avec un code 200 : on la rejette.
            if not est_un_vrai_pdf(destination):
                os.remove(destination)
                raise ValueError("Erreur 403 ou 429")
            self.md_datasheet=destination
        
        except Exception as e:
            # Repli sur un navigateur automatisé (SeleniumBase).
            with SB(uc=True, headless=True,external_pdf=True) as sb:
                dl_dir = Path(sb.get_downloads_folder())
                before = os.listdir(dl_dir)
                sb.goto(url)
                sb.sleep(3)
                
                # Détecte le fichier téléchargé par le navigateur en comparant le contenu du dossier avant/après.
                new = [p for p in os.listdir(dl_dir) if p not in before]
                if new==[] : 
                        return {"Status":"Failed","content":"Aucun pdf trouvé"}
                file_pdf=os.path.join(dl_dir,new[0])
                shutil.copy2(file_pdf, destination)
                os.remove(file_pdf)                
                self.md_datasheet=destination
    
        # Vérification finale : le fichier doit exister sur le disque.
        fin_md = time.time()
        if os.path.exists(self.md_datasheet) :
            print(f"# Datasheet Download Complete ({round(fin_md-debut_md)} secs)")
            return {"Status":"Success"}
        else:
            print(f"La datasheet n'a pas pu être convertie")
            return {"Status":"Failed"}

    def update(self, **kwargs):
        """Met à jour des attributs existants par mots-clés.

        Exemple : `comp.update(category=("CAPTEURS", "CAPTEUR_TEMP"), Fiche_Technique="https://...")`.

        Les clés inconnues sont signalées par un print et ignorées ; une URL commençant
        par "//" reçoit le préfixe "https:".

        Parameters
        ----------
        **kwargs
            Couples {nom_de_l_attribut: nouvelle_valeur}.
        """
        for cle, valeur in kwargs.items():
            if hasattr(self, cle):
                if cle=="Fiche_Technique" and valeur.startswith("//"):
                    valeur = "https:" + valeur
                setattr(self, cle, valeur)
            else:
                print(f"L'attribut '{cle}' n'existe pas dans cette classe.")

    def find_category(self,type_AI,fonction_annulation=None):
        """Classe le composant (catégorie, sous-catégorie) à partir de sa description, par LLM.

        Le modèle choisit parmi `SUB_CATEGORIES` (base de catégories) et répond selon le
        schéma `Classifier`. Le résultat est stocké dans `self.category`.

        Parameters
        ----------
        type_AI : bool
            Backend IA (True = local Ollama, False = cloud).
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation.

        Returns
        -------
        dict
            {"Status": "Success"|"Failed", "content": message}. Échec si la description
            est vide ou si la réponse du LLM est invalide.
        """
        if self.Description=="":
            return {"Status":"Failed","content":"Aucune Description du composant, à ajouter manuellement"}
        else:
            format = Classifier.model_json_schema()
            
            prompt = f"""You are a components classifier agent. Answer the question with the context.
                    CONTEXT :
                    Description (french or english) : {self.Description} 
                    Available categories and sub-category : {SUB_CATEGORIES}
                    QUESTION : What is the category and the sub-category ? 
                    RESPONSE :"""
            agent =Agent_AI(format=format,type=type_AI)
            agent.add_messages(content=prompt)
            try :
                first = Classifier.model_validate_json(agent.run(think=False,fonction_annulation=fonction_annulation))
                self.category=(first.category,first.sub_category)
                return {"Status":"Success","content":f"Catégorie attribuée [{self.mpn}] : {self.category}"}
            except:
                return {"Status":"Failed","content":f"Catégorie no attribuée"}

    def fill_champs_category(self,type_AI,fonction_annulation=None):
            """Extrait de la datasheet les champs propres à la catégorie du composant.

            Étapes :
                1. garde-fous : catégorie connue de la base (`get_champs`) et URL de datasheet présente ;
                2. téléchargement du PDF si nécessaire ;
                3. indexation du PDF dans une base vectorielle (`Embeddings.index_document_V2`) ;
                4. pour chaque champ : question au RAG (`rag_query`), résultat stocké dans `self.champs`.

            Un appel au RAG est effectué par champ de la catégorie.

            Parameters
            ----------
            type_AI : bool
                Backend IA / embeddings (True = local Ollama, False = cloud).
            fonction_annulation : Callable[[], bool] | None
                Callback d'annulation.

            Returns
            -------
            dict
                {"Status": "Success"|"Failed", "content": message}.
            """
            # Liste des champs à extraire pour la catégorie : dicts {index, name, description, keywords}, ou un str d'erreur.
            champs = get_champs(self.category[0],self.category[1])
            #1ère Guardrail : Vérification des inputs
            print("==============GUARDRAILS n°1 : INPUTS EXISTENCE==============")
            # get_champs renvoie une chaîne si la catégorie n'existe pas dans la base.
            if isinstance(champs,str):
                print("STATE : Failed")
                return{"Status":"Failed","content": f" Erreur : Champs non trouvés. La catégorie du composant n'est pas présent dans la base de données TAME."}
            if self.Fiche_Technique=="":
                print("STATE : Failed")
                return{"Status":"Failed","content": f" Erreur : Datasheet non trouvée. Mettre à jour le composant pour ajouter la datasheet."}
            print("STATE : Success")

            # Télécharge la datasheet seulement si elle n'est pas déjà sur le disque.
            if self.md_datasheet == None:
                # response = self.__Create_md_modeles_docling(self.Fiche_Technique)
                response = self.__download_datasheet(self.Fiche_Technique)
                if response["Status"]=="Failed":
                    return{"Status":"Failed","content": f" Erreur : Accès à la datasheet non autorisé"}
            

            # Base vectorielle en mémoire dédiée à cette extraction.
            data = Embeddings(type=type_AI)
            data.index_document_V2(mpn=self.mpn,fichier=self.md_datasheet)
            # sections = self.__get_list_section()
            # for section in sections:
            #     data.index_document(doc_id=section["infos"],text=section['text'])
            # data.index_document(doc_id=self.mpn,text=self.md_datasheet)
            # Une question par champ, avec la description et des mots-clés pour guider la recherche.
            for champ in champs:
                # prompt = f"{champ["description"]} ({champ["keywords"]})"
                # Question en anglais (les datasheets sont majoritairement en anglais).
                prompt = f"What is the {champ["description"]} value for the {self.mpn} ? ({champ["keywords"]})"
                self.champs[champ["index"]] = (champ["name"],data.rag_query(prompt,fonction_annulation=fonction_annulation))
            return{"Status":"Success","content": f"Remplissage des champs complets. Vérifier que tous les champs sont bien complétés"}
    
    # def analyse_mpn(self,token_digykey,Actif=True,Rohs=True,Type_Research=False):
    #             """Interroge les 4 distributeurs en parallèle et remplit CE composant.

    #             Variante de `Demande.analyse_mpn` pour un `Component` seul : mêmes API
    #             (DigiKey, Mouser, Farnell, Future Electronics) et même format de réponse.

    #             Parameters
    #             ----------
    #             token_digykey : str
    #                 Jeton DigiKey.
    #             Actif, Rohs, Type_Research : bool
    #                 Filtres transmis aux fonctions `query_*`.

    #             Returns
    #             -------
    #             dict
    #                 {"Status": "Success"} ou {"Status": "Failed", "content": message d'erreur}.

    #             Notes
    #             -----
    #             * La PREMIÈRE offre écrase les attributs via `update` (y compris `mpn`, avec la
    #               référence distributeur, et les valeurs vides) ; les offres suivantes ne
    #               complètent que les champs encore vides.
    #             * `toutes_alternatives` regroupe les alternatives proposées par les distributeurs.
    #             """
    #             # Réponses brutes par distributeur.
    #             results = {}
    #             # Les 4 API sont appelées en parallèle.
    #             with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
    #                 future_dk = executor.submit(query_digikey, self.mpn,token_digykey,Actif,Rohs,Type_Research)
    #                 future_ms = executor.submit(query_mouser, self.mpn,Actif,Rohs,Type_Research)
    #                 future_fn = executor.submit(query_element14, self.mpn,Actif,Rohs,Type_Research,store_id="farnell_fr")
    #                 future_nw = executor.submit(query_element14, self.mpn,Actif,Rohs,Type_Research,store_id="newark_us")
    #                 future_el = executor.submit(query_element14, self.mpn,Actif,Rohs,Type_Research,store_id="element14_sg")
    #                 future_fu = executor.submit(query_future_electronics, self.mpn,Actif,Rohs,Type_Research)
                    
    #                 #Attente des API
    #                 results["DigiKey"] = future_dk.result()
    #                 results["Mouser"] = future_ms.result()
    #                 results["Farnell"] = future_fn.result()
    #                 results["Future_Electronics"] = future_fu.result()
    #                 results["Newark"] = future_nw.result()
    #                 results["Element14"] = future_el.result()
        
    #             # On ne garde que les distributeurs qui ont répondu sans erreur.
    #             valid_results = {dist: data for dist, data in results.items() if data and "Erreur" not in data}
    #             if not valid_results:
    #                 erreurs = {
    #                 distributeur: valeur.get("Erreur", "Réponse vide")
    #                 if isinstance(valeur, dict)
    #                 else "Réponse vide"
    #                 for distributeur, valeur in results.items()
    #                 }
            
    #                 return {
    #                     "Status": "Failed", "content" :f"Aucun distributeur n'a retourné de résultat valide : {erreurs}",
    #                 }
    #             # Regroupement de toutes les offres
    #             toutes_offres = []
    #             toutes_alternatives = set()
    #             for data in valid_results.values():
    #                 toutes_offres.extend(data.get("offres", []))
    #                 for alt in data.get("alternatives", []):
    #                             if alt:
    #                                 toutes_alternatives.add(alt)
    #             # for comp in list(toutes_alternatives):
    #             #     self.equivalent.append(Demande(comp))
    #             # Drapeau : False tant que la 1re offre n'a pas été traitée, True ensuite.
    #             first_offer=False
    #             for offre in toutes_offres:
    #                 chargement = ""
    
    #                 ref_dist = re.sub(r'[:;$@}{#¤£&"|`^=+§*_]',"",offre["REF"])
    #                 fabricant = chargement if offre["fabricant"]==""else offre["fabricant"]
    #                 datasheet=chargement if offre["datasheet"]==""else offre["datasheet"]
    #                 status=normalize_status(offre["status"])
    #                 Temp_fonc = chargement if offre["Temp_fonc"]=="" else offre["Temp_fonc"]
    #                 Description = chargement if offre["Description"]=="" else offre["Description"]
    #                 Temp_Stock = chargement if offre["Temp_stock"]=="" else offre["Temp_stock"]
    #                 humidity = chargement if offre["humidity"]=="" else offre["humidity"]
    #                 Floor_life = chargement if offre["Floor_life"]=="" else offre["Floor_life"]
    #                 Rohs = chargement if offre["Rohs"]=="" else offre["Rohs"]
    #                 Reach = chargement if offre["Reach"]=="" or "Non" in offre["Reach"] else offre["Reach"]
    #                 boitier = chargement if offre["boitier"]=="" else offre["boitier"]
    #                 Dimensions = chargement if offre["Dimensions"]=="" else offre["Dimensions"]
                    
                    
    #                 # Offres suivantes : on complète uniquement les champs encore vides.
    #                 if first_offer :
    #                     if status==("Obsolète" or "Non Recommandé") or self.status == "Autre" : self.status = status
    #                     if self.Fabricant==chargement: self.Fabricant = fabricant
    #                     if self.Fiche_Technique==chargement: self.Fiche_Technique = datasheet
    #                     if self.Temp_fonc==chargement: self.Temp_fonc = Temp_fonc
    #                     if self.Description==chargement: self.Description = Description
    #                     if self.Temp_stock==chargement:self.Temp_stock=Temp_Stock
    #                     if self.humidity==chargement:self.humidity=humidity
    #                     if self.Rohs==chargement:self.Rohs=Rohs
    #                     if self.Reach==chargement:self.Reach=Reach
    #                     if self.boitier==chargement: self.boitier=boitier
    #                     if self.Dimensions==chargement: self.Dimensions=Dimensions
    #                     if self.Floor_life==chargement: self.Floor_life=Floor_life
    #                 else:

    #                     # 1re offre : initialise tous les attributs du composant.
    #                     self.update(mpn=ref_dist,Temp_fonc=Temp_fonc,Description=Description,Temp_stock=Temp_Stock,humidity=humidity,Floor_life=Floor_life,Rohs=Rohs,Reach=Reach,boitier=boitier,Dimensions=Dimensions,Fabricant=fabricant,Fiche_Technique=datasheet,status=status)
    #                     first_offer=True
        
    #                 # Une `Offre` par conditionnement ; prix mis en forme en texte (ex. '0.12 € (< 100)').
    #                 packages = offre["Package"]
    #                 for pkg in packages:
    #                     self.offres.append(Offre(Distributeur= pkg["Distributeur"],Conditionnement= pkg["Conditionnement"],Stock= pkg["Stock_Disponible"],Prix_Unitaire= (" ".join([f"{p['Prix_Unitaire']} € (< {p['Quantite'] })" for p in pkg["Prix"]]) if pkg["Prix"] else "N/A") ,MOQ= pkg["MOQ"]))
    #             return {"Status": "Success"}
    
    def __str__(self):
        """Résumé texte complet du composant.

        Returns
        -------
        str
            Identité, caractéristiques techniques, champs extraits et offres.
        """
        texte = f"""
            === COMPOSANT  ===
            MPN : {self.mpn}
            Status : {self.status}
            Description : {self.Description} 
            Fabricant : {self.Fabricant}
            Etat : {self.status}
            Datasheet : {self.Fiche_Technique}
            Category : {self.category}
            champs : {self.champs}
            == Techniques ==
            Dimension : {self.Dimensions}
            Boîtier : {self.boitier}
            Reach : {self.Reach}
            Rohs : {self.Rohs}
            Durée vie Stockage : {self.Floor_life}
            Humidité Stockage : {self.humidity}
            Température de Fonctionnement : {self.Temp_fonc}
            Température de Stockage : {self.Temp_stock}
        """
        for offre in self.offres:
            texte += offre.__str__()
        return(texte)


# Test manuel : extraction des champs d'un capteur de température (catégorie forcée, datasheet TI).
if __name__ =="__main__":
    from dotenv import load_dotenv
    load_dotenv()
    debut = time.time()
    Composant = Component(mpn="3039")
    # Composant.update(category=("CIRCUITS_INTEGRES","CI_MEMOIRE"),Fiche_Technique="http://www.phoenixcontact.com/us/products/1115661/pdf")
    # Composant.update(category=("CAPTEURS","CAPTEUR_TEMP"),Fiche_Technique="https://www.ti.com/general/docs/suppproductinfo.tsp?distId=10&gotoUrl=https%3A%2F%2Fwww.ti.com%2Flit%2Fgpn%2Flm35")
    print(Composant.fill_champs_category(type_AI=True))
    fin = time.time()
    print(f"Temps Query : {round(fin-debut)} s")


