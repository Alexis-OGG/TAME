"""Module Demande : analyse d'UN numéro de pièce (MPN) auprès des distributeurs.

Une `Demande` interroge en parallèle DigiKey, Mouser, Farnell et Future
Electronics (fonctions `query_*` et `normalize_status` importées de
`..core.API_Distrib`), fusionne les réponses en objets `Component` (un par
référence distributeur trouvée), calcule un statut global de cycle de vie et
peut rechercher et analyser des composants équivalents quand la pièce est
obsolète.

Statuts utilisés, par ordre de gravité : "Obsolète" > "Non Recommandé" (NRND) >
"À vérifier" > "Actif" > "Autre" ; "Unknown" tant que rien n'a été analysé. Le
statut global vaut "À vérifier" lorsque des composants "Obsolète" et "Actif"
coexistent.
"""

import concurrent.futures
from .Offre import Offre
from ..core.API_Distrib import *
from .Component import Component
import re
import logging
logger = logging.getLogger(__name__)


class Demande:
    """Demande d'analyse pour un MPN donné.

    Attributes
    ----------
    mpn_demande : str
        MPN recherché tel que saisi par l'utilisateur.
    list_mpn_response : list[Component]
        Composants trouvés chez les distributeurs (la recherche peut renvoyer
        plusieurs références proches : variantes, conditionnements...).
    equivalent : list[tuple[Demande, str, int]]
        Alternatives suggérées : (`Demande` du MPN équivalent, origine de la
        proposition, note de la source).
    nb_equivalent_ask : int | None
        Nombre d'équivalents demandé lors de la dernière recherche.
    global_status : str
        Statut le plus défavorable parmi les composants trouvés ("Unknown" avant
        analyse).
    istreated : bool
        True une fois `analyse_mpn` terminée avec succès.
    Equiv_treated : bool
        True une fois la recherche d'équivalents effectuée.
    productNumber : str | None
        Référence DigiKey du produit (renseignée par `analyse_mpn`).
    CategoryID : Any | None
        Identifiant de catégorie DigiKey.
    Mouser_parameters, Farnell_Descriptions, Newark_Descriptions, Element14_Descriptions :
        Descriptions renvoyées par les distributeurs, utilisées pour la recherche
        paramétrique d'équivalents.
    Digikey_Parameter, Farnell_Parameters, Newark_Parameters, Element14_Parameters : list
        Paramètres techniques renvoyés par les distributeurs.
    """
    def __init__(self,mpn):
        """Initialise une demande vide pour le MPN `mpn` (aucun appel réseau à ce stade).

        Parameters
        ----------
        mpn : str
            MPN à analyser.
        """
        self.mpn_demande:str=mpn
        self.list_mpn_response:list[Component]= []
        self.equivalent:list[tuple[Demande,str,int]]=[]
        self.nb_equivalent_ask= None
        self.global_status="Unknown"
        self.istreated:bool=False 
        self.Equiv_treated:bool=False
        self.productNumber=None

        #Recherche Paramétriques
        self.Mouser_parameters = None
        self.Farnell_Descriptions:list=[]
        self.Newark_Descriptions:list=[]
        self.Element14_Descriptions:list=[]
        self.CategoryID=None

        #Comparaison Paramètres
        self.Element14_Parameters:list=[]
        self.Newark_Parameters:list=[]
        self.Farnell_Parameters:list=[]
        self.Digikey_Parameter:list=[]
        
    def __find_gobal_status(self):
        """Calcule `self.global_status` à partir des statuts des composants trouvés.

        Le statut le plus grave l'emporte : Obsolète > Non Recommandé > À vérifier >
        Actif > Autre. Si des composants "Obsolète" et "Actif" coexistent, le statut
        global est "À vérifier".
        """
        liste_state=[]
        for mpn in self.list_mpn_response:
            liste_state.append(mpn.status)
        if "Obsolète" in liste_state and "Actif" in liste_state:
            self.global_status= "À vérifier"
        else:
            PRIORITE = ["Obsolète", "Non Recommandé", "À vérifier", "Actif","Autre"]
            for s in PRIORITE:
                if s in liste_state:
                    self.global_status= s
                    break

        # for mpn in self.list_mpn_response:
        #     if mpn.status == "Obsolète":
        #         self.global_status=mpn.status
        #     elif mpn.status == "Non Recommandé" and self.global_status!="Obsolète":
        #         self.global_status=mpn.status
        #     elif mpn.status == "Actif" and self.global_status!="Obsolète" and self.global_status!="Non Recommandé":
        #         self.global_status=mpn.status
        #     elif mpn.status == "Autre" and self.global_status!="Obsolète" and self.global_status!="Non Recommandé" and self.global_status!="Actif":
        #         self.global_status=mpn.status
    
    def __get_mpn_equiv(self):
        """Retourne la liste des MPN équivalents à la demande.

        Returns
        -------
        list[str]
            MPN des demandes présentes dans `self.equivalent`.
        """
        liste=[]
        for demande in self.equivalent:
            liste.append(demande[0].mpn_demande)
        return liste   
    
    def get_liste_mpn_equiv(self):
        """Retourne la liste des MPN équivalents trouvés.

        Returns
        -------
        list[str]
            MPN des demandes présentes dans `self.equivalent`.
        """
        liste_temp:list[str]=[]
        for comp in self.equivalent:
             liste_temp.append(comp[0].mpn_demande)
        return liste_temp

    def get_liste_mpn_response(self):
        """Retourne la liste des références distributeur trouvées pour ce MPN.

        Returns
        -------
        list[str]
            Référence (`mpn`) de chaque `Component` de `list_mpn_response`.
        """
        liste_temp:list[str]=[]
        for comp in self.list_mpn_response:
                liste_temp.append(comp.mpn)
        return liste_temp

    def analyse_mpn(self,token_digykey,Actif=True,Rohs=True,Type_Research=False):
            """Interroge les distributeurs en parallèle et construit les `Component`/`Offre`.

            Étapes :
                1. requêtes simultanées (ThreadPoolExecutor) vers DigiKey, Mouser, Farnell,
                   Future Electronics ;
                2. séparation erreurs / réponses valides ;
                3. mémorisation des informations de recherche (référence et paramètres
                   DigiKey, descriptions Mouser/Farnell) et des alternatives proposées ;
                4. pour chaque offre : normalisation des champs, puis création du `Component`
                   (ou complément d'un composant existant ayant la même référence et le même
                   fabricant) et ajout des `Offre` (une par conditionnement) ;
                5. calcul du statut global.

            Le statut d'un composant existant est remplacé lorsque la nouvelle offre est
            "Obsolète" ou que son statut actuel est "Autre". Si aucun distributeur ne répond
            correctement, un `Component` de référence "Aucun" est ajouté à
            `list_mpn_response`.

            Parameters
            ----------
            token_digykey : str
                Jeton d'accès DigiKey (cf. `get_digikey_token`).
            Actif, Rohs : bool
                Filtres transmis tels quels aux fonctions `query_*`.
            Type_Research : bool
                Mode de recherche transmis tel quel aux fonctions `query_*`.

            Returns
            -------
            dict
                {"Status": "Success", "content": {distributeur: message_erreur}} ;
                {"Status": "Failed",  "content": {distributeur: message_erreur}} si aucun
                distributeur n'a répondu correctement.

            Notes
            -----
            * Format attendu d'une réponse distributeur :
              {"offres": [{"REF", "fabricant", "datasheet", "status", "Description",
              "Temp_fonc", "Temp_stock", "humidity", "Floor_life", "Rohs", "Reach",
              "boitier", "Dimensions", "Package": [{"Distributeur", "Conditionnement",
              "Stock_Disponible", "MOQ", "Prix": [{"Prix_Unitaire", "Quantite"}]}]}],
              "alternatives": [str]} ou {"Erreur": str}.
            * Un champ vide ("") est complété par la valeur d'un autre distributeur quand
              il y en a une (fusion « premier renseigné gagne »).
            * Les caractères spéciaux sont retirés de la référence distributeur.
            """
            # Réponses brutes par distributeur.
            results = {}
            liste_status=[]
            # Les 4 API sont appelées en même temps (gain de temps : on attend la plus lente).
            # logger.info(f"[jaune]=== DEBUT {self.mpn_demande}===[/jaune]")
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
                future_dk = executor.submit(query_digikey, self.mpn_demande,token_digykey,Actif,Rohs,Type_Research)
                future_ms = executor.submit(query_mouser, self.mpn_demande,Actif,Rohs,Type_Research)
                future_fu = executor.submit(query_future_electronics, self.mpn_demande,Actif,Rohs,Type_Research)
                future_fn = executor.submit(query_element14, self.mpn_demande,Actif,Rohs,Type_Research,store_id="farnell_fr")     
                future_nw = executor.submit(query_element14_rate_limited, self.mpn_demande,Actif,Rohs,Type_Research,store_id="newark_us")      
                future_el = executor.submit(query_element14_rate_limited, self.mpn_demande,Actif,Rohs,Type_Research,store_id="element14_sg")
                
                
                #Attente des API
                results["DigiKey"] = future_dk.result()
                results["Mouser"] = future_ms.result()
                results["Farnell"] = future_fn.result()
                results["Future_Electronics"] = future_fu.result()
                results["Newark"] = future_nw.result()
                results["Element14"] = future_el.result()
            # Collecte des messages d'erreur renvoyés par les distributeurs.
            erreurs = {}
            for dist, data in results.items():
                if isinstance(data, dict) and "Erreur" in data  :
                    erreur = data.get("Erreur", "Réponse vide")
                    logger.info(f"[magenta]Erreur {dist} sur {self.mpn_demande} : {erreur} [/magenta]")
                    erreurs[dist]=(erreur)
    
            # On ne garde que les distributeurs qui ont répondu sans erreur.
            valid_results = {dist: data for dist, data in results.items() if data and "Erreur" not in data}
            # print(json.dumps(valid_results,indent=2,ensure_ascii=False))
            if not valid_results:
                target_component=Component(mpn="Aucun")
                # logger.info(f"[jaune]===FIN {self.mpn_demande}===[/jaune]")
                self.list_mpn_response.append(target_component)
                return {
                    "Status": "Failed", "content" :erreurs,
                }
            #Récupération PN si Digikey
            PN_sub= valid_results.get("DigiKey",None)
            Keywords_mouser= valid_results.get("Mouser",None)
            Keywords_Farnell= valid_results.get("Farnell",None)
            Keywords_Newark= valid_results.get("Newark",None)
            Keywords_Element14= valid_results.get("Element14",None)
            if PN_sub :
                self.productNumber = PN_sub.get("PN",None)
                self.CategoryID = PN_sub.get("CategoryID",None)
                self.Digikey_Parameter = PN_sub.get("Parameters",None)
            if Keywords_mouser :
                self.Mouser_parameters = Keywords_mouser.get("Descriptions")
            if Keywords_Farnell:
                self.Farnell_Descriptions = Keywords_Farnell.get("Descriptions")
                self.Farnell_Parameters = Keywords_Farnell.get("Parameters")
            if Keywords_Newark:
                self.Newark_Descriptions = Keywords_Newark.get("Descriptions")
                self.Newark_Parameters = Keywords_Newark.get("Parameters")
            if Keywords_Element14:
                self.Element14_Descriptions = Keywords_Element14.get("Descriptions")
                self.Element14_Parameters = Keywords_Element14.get("Parameters")
            # Regroupement de toutes les offres
            toutes_offres = []
            # toutes_alternatives = set()
            for dist, data in valid_results.items():
                toutes_offres.extend(data.get("offres", []))
                for alt in data.get("alternatives", []):
                            if alt and alt != self.mpn_demande:
                                self.equivalent.append((Demande(alt),f"Alternative {dist}",4))
            # Chaque alternative devient une `Demande` à analyser plus tard (cf. find_and_analyse_equiv).
            # for comp,dist in list(toutes_alternatives):
            #     if comp != self.mpn_demande : self.equivalent.append((Demande(comp),f"Alternative {dist}"))

            # Pour chaque offre : valeurs vides ("") si l'information est absente, puis fusion dans un Component.
            # Pour Reach, une valeur contenant "Non" est ignorée (traitée comme absente).
            for offre in toutes_offres:
                chargement = ""

                ref_dist = re.sub(r'[:;$@}{#¤£&"|`^=+§*_]',"",offre["REF"])
                fabricant = chargement if offre["fabricant"]==""else offre["fabricant"]
                datasheet=chargement if offre["datasheet"]==""else offre["datasheet"]
                status=normalize_status(offre["status"])
                Temp_fonc = chargement if offre["Temp_fonc"]=="" else offre["Temp_fonc"]
                Description = chargement if offre["Description"]=="" else offre["Description"]
                Temp_Stock = chargement if offre["Temp_stock"]=="" else offre["Temp_stock"]
                humidity = chargement if offre["humidity"]=="" else offre["humidity"]
                Floor_life = chargement if offre["Floor_life"]=="" else offre["Floor_life"]
                Rohs_value = chargement if offre["Rohs"]=="" else offre["Rohs"]
                Reach = chargement if offre["Reach"]=="" or "Non" in offre["Reach"] else offre["Reach"]
                boitier = chargement if offre["boitier"]=="" else offre["boitier"]
                Dimensions = chargement if offre["Dimensions"]=="" else offre["Dimensions"]
                
                # Cherche si un Component existe déjà pour cette référence distributeur.
                target_component= next((comp for comp in self.list_mpn_response if comp.mpn == ref_dist and are_same_manufacturer(comp.Fabricant,fabricant)), None)
                # Composant déjà connu : on complète uniquement les champs encore vides.
                if target_component :
                    if status==("Obsolète" or "Non Recommandé") or target_component.status == "Autre" : target_component.status = status
                    if target_component.Fabricant==chargement: target_component.Fabricant = fabricant
                    if target_component.Fiche_Technique==chargement: target_component.Fiche_Technique = datasheet
                    if target_component.Temp_fonc==chargement: target_component.Temp_fonc = Temp_fonc
                    if target_component.Description==chargement: target_component.Description = Description
                    if target_component.Temp_stock==chargement:target_component.Temp_stock=Temp_Stock
                    if target_component.humidity==chargement:target_component.humidity=humidity
                    if target_component.Rohs==chargement:target_component.Rohs=Rohs_value
                    if target_component.Reach==chargement:target_component.Reach=Reach
                    if target_component.boitier==chargement: target_component.boitier=boitier
                    if target_component.Dimensions==chargement: target_component.Dimensions=Dimensions
                    if target_component.Floor_life==chargement: target_component.Floor_life=Floor_life
                else:
                    target_component=Component(mpn=ref_dist,Temp_fonc=Temp_fonc,Description=Description,Temp_stock=Temp_Stock,humidity=humidity,Floor_life=Floor_life,Rohs=Rohs_value,Reach=Reach,boitier=boitier,Dimensions=Dimensions,fabricant=fabricant,datasheet=datasheet,status=status)
                    self.list_mpn_response.append(target_component)
    
                # Une `Offre` par conditionnement ; la grille de prix est mise en forme en texte (ex. '0.12 € (< 100)').
                packages = offre["Package"]
                for pkg in packages:
                    target_component.offres.append(Offre(Distributeur= pkg["Distributeur"],Conditionnement= pkg["Conditionnement"],Stock= pkg["Stock_Disponible"],Prix_Unitaire= (" ".join([f"{p['Prix_Unitaire']} € (< {p['Quantite'] })" for p in pkg["Prix"]]) if pkg["Prix"] else "N/A") ,status=status,MOQ= pkg["MOQ"]))
                
            # Analyse terminée : marque la demande comme traitée et calcule le statut global.
            self.istreated = True
            self.__find_gobal_status()
            # logger.info(f"[jaune]===FIN {self.mpn_demande}===[/jaune]")
            return {"Status": "Success", "content":erreurs}

    def find_and_analyse_equiv(self,token_digykey,type_AI,Actif=True,Rohs=True,Type_Research=False,nb_max_equiv=1,fonction_annulation=None):
        """Recherche des équivalents à la pièce et les analyse chez les distributeurs.

        Utilisé pour les composants obsolètes ou NRND. Trois sources sont interrogées
        dans l'ordre, jusqu'à obtenir `nb_max_equiv` équivalents :
            1. conseils des distributeurs (alternatives déjà collectées dans
               `self.equivalent`) ;
            2. outil Cross-Reference DigiKey (`query_digikey_sub`) ;
            3. recherche paramétrique à partir des descriptions et paramètres renvoyés
               par les distributeurs (Mouser, Farnell, Newark, Element14, DigiKey).

        Chaque candidat est dédoublonné puis analysé avec `analyse_mpn` ; ceux dont
        l'analyse échoue sont écartés. Le résultat est trié par note et stocké dans
        `self.equivalent`.

        Parameters
        ----------
        token_digykey : str
            Jeton DigiKey.
        type_AI : bool
            Backend IA (True = local Ollama, False = cloud).
        Actif, Rohs, Type_Research : bool
            Filtres de recherche.
        nb_max_equiv : int
            Nombre maximum d'équivalents à retenir.
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation : la recherche s'arrête entre deux sources si elle
            renvoie True.

        Returns
        -------
        dict
            {"Status": "Success", "content": "<analysés>/<retenus> Equivalents analysé(s)"}.
        """
        self.nb_equivalent_ask=nb_max_equiv

        #Equivalents Distributeurs
        def src_distributeurs()->list[tuple[Demande, str]]:
            """Source n°1 : équivalents déjà proposés par les distributeurs.

            Returns
            -------
            list[tuple[Demande, str, int]]
                Contenu de `self.equivalent`.
            """
            logger.info("[cyan]Recherche parmis les conseils distributeurs...[/cyan]")
            # print("Trouvés",self.equivalent)
            return self.equivalent

        #Equivalents Digikey
        def src_digikey_sub()->list[tuple[Demande, str]]:
            """Source n°2 : substitutions de l'outil Cross-Reference DigiKey.

            La note de chaque candidat dépend du type de relation renvoyé par DigiKey :
            "mfr recommended" et "direct" = 5, "upgrade" = 4, "similar" = 3,
            "parametric equivalent" = 2.

            Returns
            -------
            list[tuple[Demande, str, int]]
                (Demande du candidat, "Alternative Digikey <relation>", note) ; liste vide si
                la requête échoue.
            """
            liste= []
            # print("Seek : ",self.productNumber or self.mpn_demande)
            dico={
                "mfr recommended": 5,
                "direct" : 5,
                "similar" : 3,
                "upgrade" : 4,
                "parametric equivalent":2
            }
            logger.info("[cyan]Recherche parmis l'outil Cross-Reference Digikey...[/cyan]")
            response = query_digikey_sub(self.productNumber or self.mpn_demande,token_digykey)
            if response["Status"]=="Success":
                for (comp,score) in response["content"]:
                    liste.append((Demande(comp),f"Alternative Digikey {score}",dico[score.lower()]))  
            return liste

        #Equivalents Paramétrique
        def src_description()->list[tuple[Demande, str]]:
            """Source n°3 : recherche paramétrique chez les distributeurs.

            Interroge Mouser, Farnell, Newark, Element14 (à partir des descriptions) et
            DigiKey (catégorie et filtres de paramètres, retirés un par un jusqu'à obtenir
            plusieurs offres, dans la limite de 10 essais) lorsque ces informations sont
            disponibles. Les références identiques à la demande et les offres dont le statut
            n'est pas "Actif" sont ignorées. Chaque nouveau composant est encapsulé dans une
            `Demande` déjà marquée comme traitée, avec son statut global.

            Returns
            -------
            list[tuple[Demande, str, int]]
                (Demande du candidat, "Recherche paramétriques <distributeur>", note 2).
            """
            
            liste : list[tuple[Demande, str]] = []
            results = {}  
            

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:           
                
                list_mpn_response : list[Component]= []   
                #via Mouser    
                if self.Mouser_parameters :
                    logger.info("[cyan]Recherche Paramétrique Mouser...[/cyan]")
                    # print("Mouser -> ",self.Mouser_parameters)
                    future_ms = executor.submit(query_mouser, self.Mouser_parameters[0],Actif,Rohs,True)
                    results["Mouser"] = future_ms.result()
                # Via Farnell
                if self.Farnell_Descriptions:
                    logger.info("[cyan]Recherche Paramétrique Farnell...[/cyan]")
                    # print("Farnell -> ",self.Farnell_Descriptions)
                    future_fn = executor.submit(query_element14_rate_limited, self.Farnell_Descriptions[0],Actif,Rohs,True,store_id="farnell_fr")
                    results["Farnell"] = future_fn.result()
                # Via Newark
                if self.Newark_Descriptions:
                    logger.info("[cyan]Recherche Paramétrique Newark...[/cyan]")
                    # print("Newark -> ",self.Farnell_Descriptions)
                    future_nw = executor.submit(query_element14_rate_limited, self.Newark_Descriptions[0],Actif,Rohs,True,store_id="newark_us")
                    results["Newark"] = future_nw.result()
                # Via Element14
                if self.Element14_Descriptions:
                    logger.info("[cyan]Recherche Paramétrique Element14...[/cyan]")
                    # print("Element14 -> ",self.Farnell_Descriptions)
                    future_el = executor.submit(query_element14_rate_limited, self.Element14_Descriptions[0],Actif,Rohs,True,store_id="element14_sg")
                    results["Element14"] = future_el.result()
                # via Digikey
                if self.Digikey_Parameter and self.CategoryID:
                    logger.info("[cyan]Recherche Paramétrique Digikey...[/cyan]")
                    # print("Digikey -> Category:",self.CategoryID)
                    extras = {
                        "CategoryFilter" : {"Id":self.CategoryID},
                        "ParameterFilters" : self.Digikey_Parameter
                    }
                    tempo = {"Erreur" : "Aucun produits trouvés"}
                    tries=0
                    while (tempo == {"Erreur" : "Aucun produits trouvés"} or len(tempo.get("offres",[]))<=1) and tries<10:
                        future_dk = executor.submit(query_digikey, "",token_digykey,Actif,Rohs,True,extras)
                        tempo = future_dk.result()
                        tries +=1
                        extras["ParameterFilters"].pop()
                    results["DigiKey"] = tempo
            
                
            # print(results)
            
            valid_results = {dist: data for dist, data in results.items() if data and "Erreur" not in data}
            # Regroupement de toutes les offres
        
            # toutes_alternatives = set()
            for dist, data in valid_results.items():
                offres = data.get("offres",[])
                for offre in offres:
                        chargement = ""
        
                        ref_dist = re.sub(r'[:;$@}{#¤£&"|`^=+§*_]',"",offre["REF"])
                        if ref_dist in self.mpn_demande or ref_dist==self.mpn_demande:
                            continue
                        fabricant = chargement if offre["fabricant"]==""else offre["fabricant"]
                        datasheet=chargement if offre["datasheet"]==""else offre["datasheet"]
                        status=normalize_status(offre["status"])
                        if status !="Actif":
                            continue
                        Temp_fonc = chargement if offre["Temp_fonc"]=="" else offre["Temp_fonc"]
                        Description = chargement if offre["Description"]=="" else offre["Description"]
                        Temp_Stock = chargement if offre["Temp_stock"]=="" else offre["Temp_stock"]
                        humidity = chargement if offre["humidity"]=="" else offre["humidity"]
                        Floor_life = chargement if offre["Floor_life"]=="" else offre["Floor_life"]
                        Rohs_value = chargement if offre["Rohs"]=="" else offre["Rohs"]
                        Reach = chargement if offre["Reach"]=="" or "Non" in offre["Reach"] else offre["Reach"]
                        boitier = chargement if offre["boitier"]=="" else offre["boitier"]
                        Dimensions = chargement if offre["Dimensions"]=="" else offre["Dimensions"]
                        
                        # Cherche si un Component existe déjà pour cette référence distributeur.
                        target_component= next((comp for comp in list_mpn_response if comp.mpn == ref_dist and are_same_manufacturer(comp.Fabricant,fabricant)), None)
                        # Composant déjà connu : on complète uniquement les champs encore vides.
                        if target_component :
                            if status==("Obsolète" or "Non Recommandé") or target_component.status == "Autre" : target_component.status = status
                            if target_component.Fabricant==chargement: target_component.Fabricant = fabricant
                            if target_component.Fiche_Technique==chargement: target_component.Fiche_Technique = datasheet
                            if target_component.Temp_fonc==chargement: target_component.Temp_fonc = Temp_fonc
                            if target_component.Description==chargement: target_component.Description = Description
                            if target_component.Temp_stock==chargement:target_component.Temp_stock=Temp_Stock
                            if target_component.humidity==chargement:target_component.humidity=humidity
                            if target_component.Rohs==chargement:target_component.Rohs=Rohs_value
                            if target_component.Reach==chargement:target_component.Reach=Reach
                            if target_component.boitier==chargement: target_component.boitier=boitier
                            if target_component.Dimensions==chargement: target_component.Dimensions=Dimensions
                            if target_component.Floor_life==chargement: target_component.Floor_life=Floor_life
                        else:
                            demande = Demande(mpn=ref_dist)
                            target_component=Component(mpn=ref_dist,Temp_fonc=Temp_fonc,Description=Description,Temp_stock=Temp_Stock,humidity=humidity,Floor_life=Floor_life,Rohs=Rohs_value,Reach=Reach,boitier=boitier,Dimensions=Dimensions,fabricant=fabricant,datasheet=datasheet,status=status)
                            demande.list_mpn_response.append(target_component)
                            liste.append((demande, f"Recherche paramétriques {dist}",2))
            
                        # Une `Offre` par conditionnement ; la grille de prix est mise en forme en texte (ex. '0.12 € (< 100)').
                        packages = offre["Package"]
                        for pkg in packages:
                            target_component.offres.append(Offre(Distributeur= pkg["Distributeur"],Conditionnement= pkg["Conditionnement"],Stock= pkg["Stock_Disponible"],Prix_Unitaire= (" ".join([f"{p['Prix_Unitaire']} € (< {p['Quantite'] })" for p in pkg["Prix"]]) if pkg["Prix"] else "N/A") ,status=status,MOQ= pkg["MOQ"]))
                        
            # Analyse terminée : marque la demande comme traitée et calcule le statut global.
            for d,src_type,note in liste:
                d.istreated = True
                d.__find_gobal_status()
            # print(liste)
            return liste
            
        def concat(liste:list[tuple[Demande, str]]):
            """Dédoublonne les candidats par MPN et limite leur nombre à `nb_equivalent_ask`.

            Parameters
            ----------
            liste : list[tuple[Demande, str, int]]
                Candidats (Demande, origine, note).

            Returns
            -------
            list[tuple[Demande, str, int]]
                Candidats uniques, dans l'ordre d'arrivée, au plus `nb_equivalent_ask`.
            """
            liste_mpn =[]
            final:list[tuple[Demande, str]] = []
            for d,type_src,score in liste:
                if d.mpn_demande in liste_mpn or len(final)>=self.nb_equivalent_ask:
                    continue
                liste_mpn.append(d.mpn_demande)
                final.append((d,type_src,score))
            return final
        
        def find_all_equivalent():    
            """Parcourt les sources, analyse les candidats retenus et les trie par note.

            S'arrête dès que `nb_equivalent_ask` candidats sont réunis ou que
            `fonction_annulation` renvoie True.

            Returns
            -------
            tuple[list[tuple[Demande, str, int]], int]
                (candidats triés par note, nombre de candidats analysés avec succès).
            """
            nb_analyzed=0
            found : list[tuple[Demande, str]]=[]
            sources = [src_distributeurs,src_digikey_sub,src_description]    
            for source in sources:
                if fonction_annulation and fonction_annulation():
                    break
                new = source()
                if new == []:
                    continue
                found = concat(found + new)
                for d,type_src,score in found[:]:
                    if not d.istreated :
                        response = d.analyse_mpn(token_digykey=token_digykey,Actif=Actif,Rohs=Rohs,Type_Research=False)
                        if response["Status"]=="Failed" : 
                            found.remove((d,type_src,score))
                        else:
                            nb_analyzed+=1
                if len(found) >= self.nb_equivalent_ask:
                    break
            found = sorted(found,key=lambda x : x[2])
            logger.info("[cyan]Tri des composants trouvés...[/cyan]")
            return (found,nb_analyzed)    
        
        # Recherche et analyse des équivalents (distributeurs, Cross-Reference DigiKey, recherche paramétrique).
        self.equivalent,nb_analyzed = find_all_equivalent()
        self.Equiv_treated = True
        logger.info(f"{len(self.equivalent)} sur {self.nb_equivalent_ask} équivalents trouvés pour {self.mpn_demande}")
        return {"Status" :"Success","content":f"{nb_analyzed}/{len(self.equivalent)} Equivalents analysé(s)"}

    def delta_equiv_calcul(self):
        """Réservée au calcul des écarts entre la demande et ses équivalents ; n'effectue aucun traitement."""
        pass

    def __str__(self):
        """Résumé texte de la demande.

        Returns
        -------
        str
            MPN, équivalents, statut global et détail de chaque composant.
        """
        texte = f"""
            ====== DEMANDE MPN : {self.mpn_demande} ======
            Equivalent(s) : {self.get_liste_mpn_equiv()}
            status global : {self.global_status}
            ====== DETAILS =====\n"""
        for comp in self.list_mpn_response:
            texte+= comp.__str__()

        return texte

# Test manuel : analyse d'un MPN d'exemple et affichage du résultat.
if __name__=="__main__":
    token = get_digikey_token()
    demande = Demande("5206052-3")
    print(demande.analyse_mpn(token,False,False,False))
    print(demande)