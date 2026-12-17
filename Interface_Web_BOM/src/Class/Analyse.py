"""Module Analyse : analyse d'un lot de composants (BOM) et export Excel.

Chaîne de traitement de la classe `Analyse` :
    1. Alimentation de la file de MPN : `add_mpn`, `extract_mpns` (texte libre,
       avec aide de l'IA) ou `find_list_mpn_excel` (fichier Excel) ;
    2. `analyse_components` : une `Demande` par MPN, interrogation parallèle des
       distributeurs ;
    3. `analyse_equiv_obso` (composants Obsolètes / NRND / À vérifier) ou
       `analyse_equiv_all` (tous les composants) : recherche et analyse
       d'équivalents (catégorisation + extraction de champs par IA) ;
    4. `exporter_excel` : classeur Excel en mémoire (feuilles Metadata, Achat,
       Technique, Obso_NRND).

Modèles Pydantic locaux : `Ref` (position d'une colonne dans un Excel),
`ExtractedPart` / `ExtractedParts` (composants extraits d'un texte libre) et
`MPN` (liste de MPN), utilisés comme schémas de sortie du LLM.
"""

from ..core.API_Distrib import *
from ..core.utils_excel import extraire_colonnes,extraire_liste_colonne,is_likely_mpn
import concurrent.futures
from .Demande import Demande
import time
from openpyxl.styles import Alignment, PatternFill, Font,Side,Border
import pandas as pd
from pathlib import Path
import datetime as dt
from .AI import Agent_AI
from pydantic import BaseModel
import re
import io
from pydantic import Field
import logging
logger = logging.getLogger(__name__)


class Ref(BaseModel):
  """Localisation d'une colonne dans un fichier Excel (schéma de sortie du LLM).

  Attributes
  ----------
  sheet : str | None
      Nom de la feuille.
  column : str | None
      Nom ou lettre de la colonne contenant les MPN.
  line : int | None
      Ligne de départ des données.
  """
  sheet: str|None
  column: str|None
  line: int|None

class ExtractedPart(BaseModel):
    """Composant extrait d'un texte libre (schéma de sortie du LLM).

    Attributes
    ----------
    manufacturer : str | None
        Nom du fabricant tel qu'écrit dans le texte (chaîne vide si absent).
    mpn : str | None
        Référence fabricant seule, sans le nom du fabricant (chaîne vide si absente).
    description : str | None
        Description du composant, renseignée uniquement en l'absence de MPN lorsque
        le texte décrit clairement un composant précis.
    """
    manufacturer: str|None = Field(description="Manufacturer name only, as written in the text. Empty string if absent.")
    mpn: str|None = Field(description="Part number only, WITHOUT the manufacturer name. Empty string if absent.")
    description: str|None = Field(description="Only if there is no MPN but the text clearly describes a specific component. Otherwise empty string.")

class ExtractedParts(BaseModel):
    """Liste de composants extraits d'un texte libre (schéma de sortie du LLM).

    Attributes
    ----------
    parts : list[ExtractedPart]
        Composants valides trouvés ; liste vide si aucun.
    """
    parts: list[ExtractedPart] = Field(description="Empty list if no valid component is found.")

class MPN(BaseModel):
  """Schéma de sortie du LLM : liste de références (MPN).

  Attributes
  ----------
  mpns : list[str]
      Références extraites, éventuellement accompagnées du fabricant.
  """
  mpns: list[str]

class Analyse:
    """Lot d'analyse de composants : de la liste de MPN à l'export Excel.

    Parameters
    ----------
    liste_mpn : list[str]
        MPN initiaux (les doublons sont supprimés en conservant l'ordre).

    Attributes
    ----------
    id : str
        Identifiant de l'analyse (vide par défaut).
    liste_demandes : list[Demande]
        Une demande par MPN analysé.
    liste_mpn_demandes_echoue : list[str]
        MPN dont l'analyse a échoué.
    liste_to_treat : list[str]
        File d'attente des MPN à analyser.
    treated : list[str]
        MPN analysés avec succès.
    nb_obso : int
        Compteur cumulé des composants traités par `analyse_equiv_obso`.
    metadatas : dict[str, str]
        Informations affichées dans la feuille « Metadata » (auteur et date par défaut).
    data_excel : io.BytesIO | None
        Dernier classeur Excel généré par `exporter_excel`.

    Notes
    -----
    Statuts globaux utilisés : "Actif", "Obsolète", "Non Recommandé" (NRND), "À vérifier", "Autre".
    """
    def __init__(self,liste_mpn:list[str]=[]):
        """Prépare une analyse avec la file de MPN dédoublonnée et les métadonnées par défaut.

        Les métadonnées initiales contiennent l'auteur et la date d'exécution.

        Parameters
        ----------
        liste_mpn : list[str], optional
            MPN initiaux à analyser.
        """
        self.id=""
        self.liste_demandes:list[Demande]=[]
        self.liste_mpn_demandes_echoue:list[str]=[]
        self.liste_to_treat:list[str] = list(dict.fromkeys(liste_mpn))
        self.treated:list[str] =[]
        self.nb_obso=0
        self.metadatas={'Auteur': 'AUGER Alexis',"Date d'exécution": str(dt.datetime.now().strftime("%Y-%m-%d %H:%M")),}
        self.data_excel = None
    def add_mpn(self,mpn:str|list[str]):
        """Ajoute un ou plusieurs MPN à la file d'attente, sans doublon.

        Un MPN déjà en attente, déjà traité ou déjà en échec est ignoré.

        Parameters
        ----------
        mpn : str | list[str]
            MPN ou liste de MPN à ajouter.

        Returns
        -------
        dict
            {"Status": "Success"|"Failed", "content": message avec le nombre ajouté}.
        """
        try :
            nb=0
            if isinstance(mpn,str):
                if mpn not in self.liste_to_treat and mpn not in self.treated and mpn not in self.liste_mpn_demandes_echoue:
                    self.liste_to_treat.append(mpn)
                    nb+=1
            else:
                for elem in mpn:
                    
                    if elem not in self.liste_to_treat and elem not in self.treated and elem not in self.liste_mpn_demandes_echoue:
                        self.liste_to_treat.append(elem)
                        nb+=1
            return {"Status":"Success","content" : f" {nb} MPN ajouté(s) : {self.liste_to_treat}"}
        except :
            return {"Status":"Failed","content" : f" Erreur lors de l'ajout"}                   
    
    def __get_success_Demandes(self):
        """Retourne les demandes analysées avec succès (`istreated` à True).

        Returns
        -------
        list[Demande]
            Demandes dont l'analyse est terminée.
        """
        liste:list[Demande]=[]
        for demande in self.liste_demandes:
            if demande.istreated :
                liste.append(demande)
        return liste

    def get_nombre_obso(self):
            """Retourne le nombre de composants analysés dont le statut global est « Obsolète ».

            Returns
            -------
            int
                Nombre de demandes concernées.
            """
            i= 0
            for demande in self.liste_demandes:
                if demande.istreated and demande.global_status == "Obsolète"  :
                    i+= 1
            return i  
    def get_nombre_verif(self):
                """Retourne le nombre de composants analysés dont le statut global est « À vérifier ».

                Returns
                -------
                int
                    Nombre de demandes concernées.
                """
                i= 0
                for demande in self.liste_demandes:
                    if demande.istreated and demande.global_status == "À vérifier"  :
                        i+= 1
                return i  
    def get_nombre_NRND(self):
                """Retourne le nombre de composants analysés dont le statut global est « Non Recommandé » (NRND).

                Returns
                -------
                int
                    Nombre de demandes concernées.
                """
                i= 0
                for demande in self.liste_demandes:
                    if demande.istreated and  demande.global_status == "Non Recommandé" :
                        i+= 1
                return i  


    def get_mpn_obso(self):
        """Retourne les MPN demandés dont le statut global est « Obsolète ».

        Returns
        -------
        list[str]
            MPN des demandes concernées.
        """
        i= []
        for demande in self.liste_demandes:
            if demande.istreated and demande.global_status == "Obsolète"  :
                i.append(demande.mpn_demande)
        return i  
    def get_mpn_NRND(self):
        """Retourne les MPN demandés dont le statut global est « Non Recommandé » (NRND).

        Returns
        -------
        list[str]
            MPN des demandes concernées.
        """
        i= []
        for demande in self.liste_demandes:
            if demande.istreated and  demande.global_status == "Non Recommandé" :
                i.append(demande.mpn_demande)
        return i  
    def get_mpn_verif(self):
        """Retourne les MPN demandés dont le statut global est « À vérifier ».

        Returns
        -------
        list[str]
            MPN des demandes concernées.
        """
        i= []
        for demande in self.liste_demandes:
            if demande.istreated and  demande.global_status == "À vérifier" :
                i.append(demande.mpn_demande)
        return i  
    
    def extract_mpns(self,strings_list:list[str],type_AI,fonction_annulation=None):
        """Extrait des MPN à partir de lignes de texte libre (ex. cellules d'une BOM).

        Pour chaque ligne :
            1. nettoyage des caractères parasites puis découpage en mots ;
            2. une ligne d'un seul mot : ce mot est le MPN et la ligne est retirée de
               `strings_list` ; si plus aucune ligne ne reste, les MPN sont ajoutés à la
               file avec `add_mpn` ;
            3. les lignes restantes (plusieurs mots) sont regroupées et transmises à l'IA
               (sortie JSON conforme à `ExtractedParts`) : chaque composant donne
               "MPN Fabricant" ou, à défaut de MPN, sa description.
        Les éléments extraits sont ensuite ajoutés à la file avec `add_mpn`.

        Parameters
        ----------
        strings_list : list[str]
            Une ligne = un composant. La liste est modifiée : les lignes traitées sans
            l'IA en sont retirées.
        type_AI : bool
            Backend IA (True = local, False = cloud).
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation.

        Returns
        -------
        dict
            {"Status": "Success", "content": list[str]} ou {"Status": "Failed", "content": message}.
        """
        extracted_mpns = []
        try: 
            #1 ligne = 1 MPN
            for line in strings_list[:]:
                #Nettoyage caractères inutiles
                line= re.sub(r'[:;$@}{#¤£&"|`^=+§*_]', ' ', line)
                words = line.split()
                # Cas 1 : Un seul mot dans la ligne
                if len(words)==1:
                    extracted_mpns.append(words[0])
                    strings_list.remove(line)
                    if strings_list ==[]:
                        logger.info(f"[cyan]Eléments ajouté(s) : {extracted_mpns}[/cyan]")
                        self.add_mpn(extracted_mpns)
                        return {"Status" : "Success", "content" : extracted_mpns}
                    else:
                        continue

            # # Cas 2 : on garde les mots qui ressemblent à un MPN ; s'il n'y en a qu'un, c'est lui.
            # potential_mpns = [w for w in words if is_likely_mpn(w)]    
            # if len(potential_mpns) == 1:
            #     extracted_mpns.append(potential_mpns[0])
            #     continue
            # Cas 3 : ligne ambiguë (0 ou plusieurs candidats) -> l'IA tranche.
            logger.info(f"[cyan][{strings_list}][/cyan] -> Délégation à l'IA...")
            # message= f"""You are an expert in electronic components. 
            # Analyze the following text and extract the different Manufacturer Part Numbers (MPN) with their Manufacturer name, or description. 
            # If no valid MPN and no valid description are found, return NOT_FOUND
            # Text: {line}"""
            message = f"""Extract electronic components from the text below.

For each component fill:
- manufacturer: manufacturer name only ("" if not in the text)
- mpn: Manufacturer Part Number only, WITHOUT the manufacturer name ("" if none)
- description: ONLY if there is no MPN but the text clearly describes one specific component (type + key values). Otherwise "".

Rules:
1. Never list the same part twice (with and without the manufacturer).
2. A valid MPN is a short code (3-30 chars, no spaces) that identifies a part.
3. Ignore document/drawing/plan numbers, revision codes (IND 02, REV A), specification or panelization wording, quantities, dates, reference designators (R1, C12).
4. If nothing valid is found, return {{"parts": []}}.

Text: KEYSTONE  3039
Output: {{"parts":[{{"manufacturer":"KEYSTONE","mpn":"3039","description":""}}]}}

Text: SPECIFICATION 1355PCB001 IND 02 PLANS 1355CI001 IND 02 PANNELISATION PAN 511 REMO 019 IND 00
Output: {{"parts":[]}}

Text: VISHAY CRCW060320K0FKEA YAGEO RC0603FR-0720KL"
Output: {{"parts":[{{"manufacturer":"VISHAY","mpn":"CRCW060320K0FKEA","description":""}},{{"manufacturer":"YAGEO","mpn":"RC0603FR-0720KL","description":""}}]}}

Text: Resistor 10k 0603 1%
Output: {{"parts":[{{"manufacturer":"","mpn":"","description":"Resistor 10k 0603 1%"}}]}}

Text: {";".join(strings_list)}
Output:"""
            AI_extract_mpc_Agent = Agent_AI(type=type_AI, systemprompt= "You are a strict data extraction assistant. Output JSON only, never explain.",format=ExtractedParts.model_json_schema())
            response = AI_extract_mpc_Agent.run(message,think=False,fonction_annulation=fonction_annulation)
            response = ExtractedParts.model_validate_json(response)
            for elem in response.parts:
                if elem.mpn :
                    keywords = elem.mpn
                    if elem.manufacturer : keywords = keywords + " " + elem.manufacturer
                    extracted_mpns.append(keywords)
                elif elem.description:
                    extracted_mpns.append(elem.description)
                
            # extracted_mpns.extend(response.parts)
                
            # Dédoublonne en conservant l'ordre, puis ajoute à la file d'attente.
            logger.info(f"Eléments ajouté(s) : [cyan]{extracted_mpns}[/cyan]")
            self.add_mpn(extracted_mpns)
            return {"Status" : "Success", "content" : extracted_mpns}
        except Exception as e:
            return {"Status" : "Failed", "content" : str(e)}
     
    def add_metadatas(self,dico : dict[str,str]):
        """Ajoute ou met à jour des lignes de la feuille « Metadata » de l'export.

        Parameters
        ----------
        dico : dict[str, str]
            {propriété: valeur}, ex. {"Projet": "Analyse BOM"}.

        Returns
        -------
        dict
            {"Status": "Success"|"Failed", "content": message}.
        """
        try :
            self.metadatas.update(dico)
            return {"Status":"Success","content" : " Données ajoutées"}
        except :
            return {"Status":"Failed","content" :" Erreur lors de l'ajout"}

    def analyse_components(self,Actif=False,Rohs=True,fonction_annulation=None):
        """Analyse en parallèle (3 threads) tous les MPN de la file d'attente.

        Pour chaque MPN, une `Demande` interroge les distributeurs. Les MPN réussis vont
        dans `treated`, les autres dans `liste_mpn_demandes_echoue` ; dans les deux cas
        ils sortent de `liste_to_treat`. Les métadonnées de synthèse (nombre de MPN,
        taux de réussite, obsolètes, NRND, à vérifier...) sont mises à jour à la fin.

        Parameters
        ----------
        Actif, Rohs : bool
            Filtres transmis aux distributeurs.
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation : le traitement s'arrête lorsqu'elle renvoie True.

        Returns
        -------
        dict
            {"Status": "Success", "content": {mpn: erreurs_par_distributeur}}.
        """
        # Une `Demande` par MPN en attente.
        for mpn in self.liste_to_treat:
            self.liste_demandes.append(Demande(mpn=mpn))
        # Jeton OAuth DigiKey : un seul pour tout le lot.
        token_digykey = get_digikey_token()
        errors = {}
        logger.info(f"[cyan]Requêtes parallèles API en cours...[/cyan]")
        # 3 composants analysés en même temps (chacun interroge lui-même 4 distributeurs).
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
                # On lance l'analyse de plusieurs composants en même temps
                futures = {executor.submit(mpn.analyse_mpn,token_digykey,Actif,Rohs,False): mpn.mpn_demande for mpn in self.liste_demandes if not mpn.istreated}
                i=0
                for future in concurrent.futures.as_completed(futures):
                    if fonction_annulation and fonction_annulation() : break
                    mpn = futures[future]
                    
                    result = future.result()
                    if result["Status"]=="Success":
                        i+=1
                        logger.info(f"[vert]✅ Traité ({i}) : {mpn}[/vert]")
                        self.treated.append(mpn)
                    else:
                        self.liste_mpn_demandes_echoue.append(mpn)
                        logger.info(
                            f"❌ [rouge]Echouée : {mpn}[/rouge]",
                        )
                    # Conserve le détail des erreurs (par distributeur) pour chaque MPN.
                    errors[mpn] = result["content"]
                    self.liste_to_treat.remove(mpn)
                    time.sleep(0.5)        
        
        #Update Metadatas :
        self.metadatas.update({
            'Nombre de MPN identifié(s)' : len(self.treated)+len(self.liste_mpn_demandes_echoue)+len(self.liste_to_treat),
            'Nombre de MPN non analysé(s)' : len(self.liste_to_treat),
            'Nombre de MPN traité(s) avec succès' : len(self.treated),
            'Nombre de MPN ayant rencontré(s) une erreur' : len(self.liste_mpn_demandes_echoue),
            'Nombre de MPN obsolète(s)': self.get_nombre_obso(),
            'Nombre de MPN NRND': self.get_nombre_NRND(),
            'Nombre de MPN à vérifier': self.get_nombre_verif(),
            'Taux de réussite' :  f"{round(len(self.treated)/(len(self.liste_demandes)) * 100,ndigits=2) if len(self.liste_demandes)> 0 else "??"} %"
        })   
        return {"Status" : "Success","content":errors}

    def analyse_equiv_obso(self,nb_equivalents,type_AI,fonction_annulation=None):
        """Cherche et analyse des équivalents pour les composants obsolètes, NRND ou à vérifier.

        Pour chaque demande analysée dont le statut global est "Obsolète", "Non
        Recommandé" ou "À vérifier" et dont les équivalents n'ont pas encore été
        traités : recherche d'équivalents, analyse chez les distributeurs,
        catégorisation par IA puis extraction des champs depuis la datasheet (voir
        `Demande.find_and_analyse_equiv`).

        Parameters
        ----------
        nb_equivalents : int
            Nombre maximum d'équivalents à examiner par composant.
        type_AI : bool
            Backend IA (True = local, False = cloud).
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation.

        Returns
        -------
        dict
            {"Status": "Success"} si tout est traité ;
            {"Status": "Partial", "content": erreurs} si une partie seulement ;
            {"Status": "Failed", "content": erreurs} sinon. `erreurs` = [(mpn, message)].
        """
        #Liste des composants analysés
        # Jeton DigiKey pour la recherche d'équivalents.
        token_digykey = get_digikey_token()
        success_analyzed_demandes = self.__get_success_Demandes()

        #Anlayser composants 
        nb_local=0
        nb_success=0
        content_erros= []
        # On ne traite que les demandes analysées avec succès et dont le statut est Obsolète, Non Recommandé ou À vérifier.
        logger.info(f"Recherche Equivalents Composants OBSO/NRND...")
        for demande in success_analyzed_demandes:
            if (demande.global_status == "Obsolète" or demande.global_status == "Non Recommandé" or demande.global_status == "À vérifier") and not demande.Equiv_treated:
                self.nb_obso+=1
                nb_local+=1
                #Analyse + Catégorise + Remplissage champs
                response = demande.find_and_analyse_equiv(token_digykey=token_digykey,type_AI=type_AI,Actif=True,Rohs=True,nb_max_equiv=nb_equivalents,fonction_annulation=fonction_annulation)
                if demande.Equiv_treated : nb_success+=1
                else: content_erros.append((demande.mpn_demande,response["content"]))
        # Bilan : Success (tout traité), Partial (une partie), Failed (aucun).
        if nb_local==nb_success :
            logger.info(f"Status Recherche Equivalent(s) composant(s) OBSO/NRND/À vérifier :[vert] Success [/vert]")
            return {'Status' :'Success'}
        elif nb_local>nb_success and nb_success>0:
            logger.info(f"Status Recherche Equivalent(s) composant(s) OBSO/NRND/À vérifier :[orange] Partial [/orange]")
            logger.info(f"[orange]Erreur Analayse : {content_erros} [/orange]")
            return {'Status' :'Partial', 'content' : content_erros}
        else:
            logger.info(f"Status Recherche Equivalent(s) composant(s) OBSO/NRND/À vérifier :[rouge] Failed [/rouge]")
            logger.info(f"[rouge]Erreur Analayse : {content_erros} [/rouge]")
            return {'Status' :'Failed', 'content' : content_erros}

    def analyse_equiv_all(self,nb_equivalents,type_AI,fonction_annulation=None):
            """Cherche et analyse des équivalents pour tous les composants analysés.

            Pour chaque demande analysée dont les équivalents n'ont pas encore été traités :
            recherche d'équivalents, analyse chez les distributeurs, catégorisation par IA
            puis extraction des champs depuis la datasheet (voir
            `Demande.find_and_analyse_equiv`).

            Parameters
            ----------
            nb_equivalents : int
                Nombre maximum d'équivalents à examiner par composant.
            type_AI : bool
                Backend IA (True = local, False = cloud).
            fonction_annulation : Callable[[], bool] | None
                Callback d'annulation.

            Returns
            -------
            dict
                {"Status": "Success"} si tout est traité ;
                {"Status": "Partial", "content": erreurs} si une partie seulement ;
                {"Status": "Failed", "content": erreurs} sinon. `erreurs` = [(mpn, message)].
            """
            #Liste des composants analysés
            # Jeton DigiKey pour la recherche d'équivalents.
            token_digykey = get_digikey_token()
            success_analyzed_demandes = self.__get_success_Demandes()
    
            #Anlayser composants
            nb_local_all=0
            nb_success_all=0
            content_erros= []

            for demande in success_analyzed_demandes:
                if not demande.Equiv_treated:
                    nb_local_all+=1
                    #Analyse + Catégorise + Remplissage champs
                    response = demande.find_and_analyse_equiv(token_digykey=token_digykey,type_AI=type_AI,Actif=True,Rohs=True,nb_max_equiv=nb_equivalents,fonction_annulation=fonction_annulation)
                    if demande.Equiv_treated : nb_success_all+=1
                    else: content_erros.append((demande.mpn_demande,response["content"]))
            # Bilan : Success (tout traité), Partial (une partie), Failed (aucun).
            if nb_local_all==nb_success_all :
                logger.info(f"[vert]Bilan Recherche Equivalent tout composant : Success [/vert]")
                return {'Status' :'Success'}
            elif nb_local_all>nb_success_all and nb_success_all>0:
                logger.info(f"[orange]Bilan Recherche Equivalent tout composant : Partial [/orange]")
                logger.info(f"[orange]Erreur Analayse : {content_erros} [/orange]")
                return {'Status' :'Partial', 'content' : content_erros}
            else:
                logger.info(f"[rouge]Bilan Recherche Equivalent tout composant : Failed [/rouge]")
                logger.info(f"[rouge]Erreur Analayse : {content_erros} [/rouge]")
                return {'Status' :'Failed', 'content' : content_erros}
        
    def exporter_excel(
            self,
            # output:Path
            ):
        """Génère le classeur Excel du résultat (en mémoire, sans écrire sur disque).

        Feuilles produites :
            * Metadata   : propriétés de l'analyse (auteur, date, statistiques...) ;
            * Achat      : une ligne par offre (distributeur, conditionnement, stock, MOQ, grille de prix) ;
            * Technique  : une ligne par composant trouvé (statut, fabricant, températures, RoHS/REACH, boîtier, datasheet...) ;
            * Obso_NRND  : équivalents analysés (équivalent, MPN remplacé, statut, source, note /5,
                           description, RoHS, températures, boîtier, dimensions, fiche technique).
        Les feuilles Achat, Technique et Obso_NRND ne sont créées que si elles contiennent des lignes.

        Mise en forme : en-têtes colorés, volets figés, fusion des cellules d'un même MPN
        sur plusieurs lignes, coloration du statut (vert = Actif, rouge = Obsolète,
        orange = Non Recommandé), liens hypertextes vers les fiches techniques et
        largeurs de colonnes personnalisées.

        Returns
        -------
        dict
            {"Status": "Success", "content": io.BytesIO} ; le classeur est aussi conservé
            dans `self.data_excel`. {"Status": "Failed", "content": message} si aucune
            donnée n'est présente.
        """
        # Un jeu de lignes par feuille de données : Achat / Technique / Obso_NRND.
        lignes_excel_offres = [] 
        lignes_excel_technique = []
        lignes_obso = []
        # Rien à exporter si aucune analyse n'a été lancée.
        if self.liste_demandes == []:
            return {"Status":"Failed", "content" : "Aucune données présentes"}
        for demande in self.liste_demandes:
                # Une ligne « Technique » par composant trouvé, puis une ligne « Achat » par offre de ce composant.
                for mpn_response in demande.list_mpn_response:
                    lignes_excel_technique.append({
                        "MPN Identifié(s)": demande.mpn_demande,
                        "Equivalent(s) trouvé(s)" : '; '.join(demande.get_liste_mpn_equiv()),
                        "MPN Trouvé(s)" : mpn_response.mpn,
                        "Statut ": mpn_response.status,
                        "Fabricant": mpn_response.Fabricant,
                        "Description" : mpn_response.Description,
                        "Température de fonctionnement":mpn_response.Temp_fonc,
                        "Température de stockage":mpn_response.Temp_stock,
                        "Humidité":mpn_response.humidity,
                        "Status Rohs":mpn_response.Rohs,
                        "Statut Reach":mpn_response.Reach,
                        "Boîtier":mpn_response.boitier,
                        "Dimensions":mpn_response.Dimensions,
                        "Fiche technique" : mpn_response.Fiche_Technique
                    })
                    for offre in mpn_response.offres :   
                        lignes_excel_offres.append({
                            "MPN Identifié(s)": demande.mpn_demande,
                            "MPN Trouvé(s)" : mpn_response.mpn,
                            "Statut ": mpn_response.status,
                            "Fabricant": mpn_response.Fabricant,
                            "Distributeur": offre.Distributeur,
                            "Conditionnement": offre.Conditionnement ,
                            "Stock Dispo": offre.Stock,
                            "MOQ": offre.MOQ,
                            "Grille Tarifaire": offre.Prix_Unitaire,
                        })

                # Feuille Obso_NRND : uniquement pour les composants dont un équivalent a été analysé.
                if demande.Equiv_treated:
                    for mpn_equiv_t in demande.equivalent:
                        mpn_equiv, source,score = mpn_equiv_t
                        if mpn_equiv.istreated   : 
                            # lignes_obso.append({
                            #     "MPN Obsolète ou NRND": demande.mpn_demande,
                            #     "Equivalent(s) trouvé(s)" : mpn_equiv.mpn_demande,
                            #     "Statut ": mpn_equiv.global_status,
                            #     # Catégorie et champs extraits par l'IA (champs.get(i) = (nom, valeur) ; on exporte la valeur).
                            #     "FAMILLE": mpn_equiv.list_mpn_response[0].category[0],
                            #     "SS_FAMILLE": mpn_equiv.list_mpn_response[0].category[1],
                            #     "CHAMPS 1" : mpn_equiv.list_mpn_response[0].champs.get(1,(None,None))[1],
                            #     "CHAMPS 2" : mpn_equiv.list_mpn_response[0].champs.get(2,(None,None))[1],
                            #     "CHAMPS 3" : mpn_equiv.list_mpn_response[0].champs.get(3,(None,None))[1],
                            #     "CHAMPS 4" : mpn_equiv.list_mpn_response[0].champs.get(4,(None,None))[1],
                            #     "CHAMPS 5" : mpn_equiv.list_mpn_response[0].champs.get(5,(None,None))[1],
                            #     "CHAMPS 6" : mpn_equiv.list_mpn_response[0].champs.get(6,(None,None))[1],
                            #     "CHAMPS 7" : mpn_equiv.list_mpn_response[0].champs.get(7,(None,None))[1],
                            #     "CHAMPS 8" : mpn_equiv.list_mpn_response[0].champs.get(8,(None,None))[1],
                            #     "CHAMPS 9" : mpn_equiv.list_mpn_response[0].champs.get(9,(None,None))[1],
                            #     "CHAMPS 10" : mpn_equiv.list_mpn_response[0].champs.get(10,(None,None))[1],
                            # })
                            if mpn_equiv.list_mpn_response :
                                lignes_obso.append({
                                    "Equivalent(s) trouvé(s)" : mpn_equiv.mpn_demande,
                                    "Remplace": demande.mpn_demande,
                                    "Statut": mpn_equiv.global_status,
                                    "Source" : source,
                                    "Note (/5)" : score,
                                    "Description" : mpn_equiv.list_mpn_response[0].Description,
                                    "Status Rohs":mpn_equiv.list_mpn_response[0].Rohs,
                                    "Température de fonctionnement":mpn_equiv.list_mpn_response[0].Temp_fonc,
                                    "Température de stockage":mpn_equiv.list_mpn_response[0].Temp_stock,
                                    "Boîtier":mpn_equiv.list_mpn_response[0].boitier,
                                    "Dimensions":mpn_equiv.list_mpn_response[0].Dimensions,
                                    "Fiche technique" : mpn_equiv.list_mpn_response[0].Fiche_Technique
                                })
                            else:
                                 lignes_obso.append({
                                    "Equivalent(s) trouvé(s)" : mpn_equiv.mpn_demande,
                                    "Remplace": demande.mpn_demande,
                                    "Statut": mpn_equiv.global_status,
                                    "Source" : source,
                                    "Note (/5)" : score,
                                    "Description" : None,
                                    "Status Rohs":None,
                                    "Température de fonctionnement":None,
                                    "Température de stockage":None,
                                    "Boîtier":None,
                                    "Dimensions":None,
                                    "Fiche technique" :None

                                })
        
        # Tableau des métadonnées (propriété / valeur).
        df_meta = pd.DataFrame(list(self.metadatas.items()), columns=['Propriété', 'Valeur'])
        # Classeur construit en mémoire ; renvoyé à l'appelant (ex. bouton de téléchargement).
        output=io.BytesIO()

        with pd.ExcelWriter(output, engine="openpyxl") as writer:

            # Styles globaux
            header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
            key_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)
            key_font = Font(bold=True, color="333333", size=11)
            value_font = Font(color="000000", size=11)
            center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
            left_align_top = Alignment(horizontal="left", vertical="top", wrap_text=True)
            align_left = Alignment(horizontal="left", vertical="center", indent=1)
            link_font = Font(color="0563C1", underline="single")
            
            fine_border = Border(
                left=Side(style='thin', color='D9D9D9'),
                right=Side(style='thin', color='D9D9D9'),
                top=Side(style='thin', color='D9D9D9'),
                bottom=Side(style='thin', color='D9D9D9')
            )
            # Largeurs de colonnes : {colonne: [largeur_Achat, largeur_Technique, largeur_Obso_NRND]}.
            largueurs = {'A': [40,40,20], 'B': [40,40,30], 'C':[15,25,15], 'D': [30,15,30], 'E':[20,30,20] , 'F': [50,120,120], 'G': [10,15,20], 'H':  [10,15,20], 'I':[150,20,20], 'J': [20,20,30],'K': [20,20,30],'L': [20,20,40],'M': [20,40,20],'N': [20,40,20],'O':[20,40,20]}
        
            # === Feuille « Metadata » ===
            df_meta.to_excel(writer, sheet_name='Metadata', index=False)
            worksheet_metadata = writer.sheets['Metadata']
            worksheet_metadata.sheet_view.showGridLines = False

            #worksheet_metadata 
            for row in range(2, len(df_meta) + 2):
                cell_key = worksheet_metadata.cell(row=row, column=1)
                cell_value = worksheet_metadata.cell(row=row, column=2)
                
                # Style Colonne A (Les propriétés)
                cell_key.fill = key_fill
                cell_key.font = key_font
                cell_key.alignment = align_left
                cell_key.border = fine_border
                
                # Style Colonne B (Les valeurs)
                cell_value.font = value_font
                cell_value.alignment = align_left
                cell_value.border = fine_border
                
            # Ajuster la largeur des colonnes worksheet_metadata
            worksheet_metadata.column_dimensions['A'].width = 50
            worksheet_metadata.column_dimensions['B'].width = 50
            worksheet_metadata.column_dimensions['C'].width = 5 
            
            for cell in worksheet_metadata["1:1"]:
                if cell.value:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = center_align
                    cell.border = fine_border
            
            # === Feuille « Achat » ===
            if lignes_excel_offres:
                df_offres = pd.DataFrame(lignes_excel_offres)
                df_offres.to_excel(writer, index=False, sheet_name='Achat')
                worksheet_offres = writer.sheets['Achat']
                worksheet_offres.freeze_panes = "D1"
                for cell in worksheet_offres[1]:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = center_align
                #worksheet_offres
                # Fusion verticale : on parcourt les lignes ; quand la valeur de la colonne A change (rupture), le bloc [start_row, end_row] du même MPN est fusionné et son statut coloré.
                start_row = 2
                for i in range(2, len(df_offres) + 2):
                    is_last_row = (i == len(df_offres) + 1)
                    
                    # Condition de rupture : changement de MPN identifié (colonne A) ou dernière ligne de données.
                    rupture_ref = is_last_row or worksheet_offres.cell(row=i, column=1).value != worksheet_offres.cell(row=i+1, column=1).value
                    
                    # Alignement de la grille tarifaire
                    # worksheet_offres[f"J{i}"].alignment = left_align_top
        
                    if rupture_ref:
                        end_row = i
                        if start_row < end_row:
                            # Fusion des informations générales
                            for col in ['A']:
                                worksheet_offres.merge_cells(f"{col}{start_row}:{col}{end_row}")
                                worksheet_offres[f"{col}{start_row}"].alignment = center_align
        
                            # Fusion secondaire des MPN_trouvés
                            ref_start = start_row
                            for r in range(start_row, end_row + 1):
                                val_actuelle = worksheet_offres.cell(row=r, column=2).value
                                val_suivante = worksheet_offres.cell(row=r+1, column=2).value if r < end_row else None
                                worksheet_offres[f"B{ref_start}"].alignment = center_align
                                if val_actuelle != val_suivante:
                                    if ref_start < r:
                                        worksheet_offres.merge_cells(f"B{ref_start}:B{r}")
                                        worksheet_offres.merge_cells(f"C{ref_start}:C{r}")

                                    ref_start = r + 1
            
                        # Couleurs des statuts (Actif, Obsolète, Non Recommandé)
                        All_cell_status = worksheet_offres[f"C{start_row}:C{end_row}"]
                        for tuple in All_cell_status:
                            cell_status = tuple[0]
                            if cell_status.value == "Actif":
                                cell_status.fill = PatternFill(start_color="0DF34F", fill_type="solid")
                                cell_status.font = Font(color="040404", bold=True)
                            elif cell_status.value == "Obsolète":
                                cell_status.fill = PatternFill(start_color="EE1212", fill_type="solid")
                                cell_status.font = Font(color="040404", bold=True)
                            elif cell_status.value == "Non Recommandé":
                                    cell_status.fill = PatternFill(start_color="F69C0A", fill_type="solid")
                                    cell_status.font = Font(color="040404", bold=True)
                            
                        start_row = end_row + 1
                # Largeurs de colonnes sur-mesure
                for col_letter, width in largueurs.items():
                    worksheet_offres.column_dimensions[col_letter].width = width[0]
                worksheet_offres.auto_filter.ref =worksheet_offres.dimensions
            # === Feuille « Technique » ===
            if lignes_excel_technique:
                df_technique = pd.DataFrame(lignes_excel_technique)
                df_technique.to_excel(writer, index=False, sheet_name='Technique')
                worksheet_technique = writer.sheets['Technique']
                worksheet_technique.freeze_panes = "E1"
                for cell in worksheet_technique[1]:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = center_align
                #worksheet_technique
                # Même algorithme de fusion/coloration par bloc de MPN pour la feuille Technique.
                start_row = 2
                for i in range(2, len(df_technique) + 2):
                    # Détection de la dernière ligne de données de la feuille.
                    is_last_row = (i == len(df_technique) + 1)
                    
                    # Condition de rupture : changement de MPN identifié (colonne A) ou dernière ligne de données.
                    rupture_ref = is_last_row or worksheet_technique.cell(row=i, column=1).value != worksheet_technique.cell(row=i+1, column=1).value
                                    
                    # Alignement des colonnes A, B et C
                    worksheet_technique[f"A{i}"].alignment = center_align
                    worksheet_technique[f"C{i}"].alignment = center_align
                    worksheet_technique[f"B{i}"].alignment = left_align_top
                    
                    if rupture_ref:
                        end_row = i
                        if start_row < end_row:
                            # Fusion des informations générales
                            for col in ['A', 'B']:
                                worksheet_technique.merge_cells(f"{col}{start_row}:{col}{end_row}")
                                worksheet_technique[f"{col}{start_row}"].alignment = center_align
        
                            # Fusion secondaire des Distributeurs
                            # ref_start = start_row
                            # for r in range(start_row, end_row + 1):
                            #     val_actuelle = worksheet_technique.cell(row=r, column=4).value
                            #     val_suivante = worksheet_technique.cell(row=r+1, column=4).value if r < end_row else None
                            #     worksheet_technique[f"D{ref_start}"].alignment = center_align
                            #     if val_actuelle != val_suivante:
                            #         if ref_start < r:
                            #             worksheet_technique.merge_cells(f"D{ref_start}:D{r}")
                                        
                                    # ref_start = r + 1
                        worksheet_technique[f"C{start_row}"].alignment = center_align
                        # Lien hypertexte de la Fiche Technique
                        All_cell_lien = worksheet_technique[f"N{start_row}:N{end_row}"]
                        for tuple in All_cell_lien:
                            cell_lien = tuple[0]
                            if cell_lien.value and str(cell_lien.value).startswith("http"):
                                url = cell_lien.value
                                cell_lien.hyperlink = url
                                cell_lien.font = link_font
                                cell_lien.alignment = center_align
                            
        
                        # Couleurs des statuts (Actif, Obsolète, Non Recommandé)
                        All_cell_status = worksheet_technique[f"D{start_row}:D{end_row}"]
                        for tuple in All_cell_status:
                            cell_status = tuple[0]
                            if cell_status.value == "Actif":
                                cell_status.fill = PatternFill(start_color="0DF34F", fill_type="solid")
                                cell_status.font = Font(color="040404", bold=True)
                            elif cell_status.value == "Obsolète":
                                cell_status.fill = PatternFill(start_color="EE1212", fill_type="solid")
                                cell_status.font = Font(color="040404", bold=True)
                            elif cell_status.value == "Non Recommandé":
                                    cell_status.fill = PatternFill(start_color="F69C0A", fill_type="solid")
                                    cell_status.font = Font(color="040404", bold=True)
                            
                        start_row = end_row + 1
                # Largeurs de colonnes sur-mesure
                for col_letter, width in largueurs.items():
                    worksheet_technique.column_dimensions[col_letter].width = width[1]
                worksheet_technique.auto_filter.ref =worksheet_technique.dimensions
            # === Feuille « Obso_NRND » ===
            if lignes_obso:
                df_obso = pd.DataFrame(lignes_obso)
                df_obso.to_excel(writer, index=False, sheet_name='Obso_NRND')
                worksheet_obso = writer.sheets['Obso_NRND']
                worksheet_obso.freeze_panes = "D1"
                for cell in worksheet_obso[1]:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = center_align    
                    
                #worksheet_obso
                # Même algorithme de fusion/coloration par bloc de MPN pour la feuille Obso_NRND.
                start_row = 2
                for i in range(2, len(df_obso) + 2):
                    is_last_row = (i == len(df_obso) + 1)
                    
                    # Condition de rupture : changement du MPN remplacé (colonne B) ou dernière ligne de données.
                    rupture_ref = is_last_row or worksheet_obso.cell(row=i, column=2).value != worksheet_obso.cell(row=i+1, column=2).value
                    
                    # Alignement des cellules
                    # worksheet_obso[f"J{i}"].alignment = left_align_top
        
                    # Couleurs des statuts (Actif, Obsolète, Non Recommandé)
                    cell_status = worksheet_obso[f"C{i}"]
                    if cell_status.value == "Actif":
                        cell_status.fill = PatternFill(start_color="0DF34F", fill_type="solid")
                        cell_status.font = Font(color="040404", bold=True)
                    elif cell_status.value == "Obsolète":
                        cell_status.fill = PatternFill(start_color="EE1212", fill_type="solid")
                        cell_status.font = Font(color="040404", bold=True)
                    elif cell_status.value == "Non Recommandé":
                            cell_status.fill = PatternFill(start_color="F69C0A", fill_type="solid")
                            cell_status.font = Font(color="040404", bold=True)

                    # Lien hypertexte de la Fiche Technique
                    cell_lien = worksheet_obso[f"L{i}"]
                    if cell_lien.value and str(cell_lien.value).startswith("http"):
                        url = cell_lien.value
                        cell_lien.hyperlink = url
                        cell_lien.font = link_font
                        cell_lien.alignment = center_align


                    if rupture_ref:
                        end_row = i
                        if start_row < end_row:
                            # Fusion des informations générales
                            for col in ['B']:
                                worksheet_obso.merge_cells(f"{col}{start_row}:{col}{end_row}")
                                worksheet_obso[f"{col}{start_row}"].alignment = center_align
            
                        
                        start_row = end_row + 1
                # Largeurs de colonnes sur-mesure
                for col_letter, width in largueurs.items():
                    worksheet_obso.column_dimensions[col_letter].width = width[2]
                worksheet_obso.auto_filter.ref =worksheet_obso.dimensions


        # processed_data = output.getvalue()
        # processed_data = base64.b64encode(processed_data).decode('utf-8')
        # Mémorise le classeur pour un éventuel nouveau téléchargement sans recalcul.
        self.data_excel=output
        return {"Status":"Success","content":output}

    def find_list_mpn_excel(self,fichier_upload,type_AI,fonction_annulation=None):
        """Détecte la colonne des MPN dans un fichier Excel (via l'IA) et alimente la file.

        Étapes :
            1. lecture des colonnes du fichier (`extraire_colonnes`) ;
            2. l'IA désigne la feuille/colonne/ligne contenant les MPN (schéma `Ref`) ;
            3. extraction des cellules de cette colonne (`extraire_liste_colonne`) ;
            4. nettoyage / extraction des MPN (`extract_mpns`).

        Parameters
        ----------
        fichier_upload : Any
            Fichier Excel fourni par l'utilisateur.
        type_AI : bool
            Backend IA (True = local, False = cloud).
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation.

        Returns
        -------
        dict
            {"Status": "Success"} ou {"Status": "Failed", "content": ...} ; en cas
            d'exception, `content` contient l'exception interceptée.
        """
        # Étape 1 : lecture des colonnes du fichier.
        list_columns = extraire_colonnes(fichier_upload)
        
        if list_columns["Status"]=="Success":
            # print(list_columns["content"])
            try :
                # Étape 2 : l'IA indique où se trouvent les MPN (sortie JSON conforme à `Ref`).
                find_colomns_AI= Agent_AI(format=Ref.model_json_schema(),type=type_AI)
                
                response = find_colomns_AI.run(message=list_columns["content"],think=False,fonction_annulation=fonction_annulation)
                response = Ref.model_validate_json(response)
                # Étape 3 : récupération des valeurs de la colonne désignée.
                list_mpn_response = extraire_liste_colonne(fichier_upload,response)
                if list_mpn_response["Status"]=="Success":
                    # Étape 4 : extraction des MPN de chaque cellule et ajout à la file.
                    response_extraction = self.extract_mpns(list_mpn_response["content"],type_AI,fonction_annulation=fonction_annulation)
                    if response_extraction["Status"]=="Success":
                        return {"Status":"Success" }
                    else: return response_extraction
                else :
                    return list_mpn_response
            except Exception as e:
                print(e)
                return {"Status":"Failed","content":e}
        else :
            return list_columns

    def __str__(self):
        """Résumé texte de toutes les demandes analysées avec succès, numérotées.

        Returns
        -------
        str
            Texte concaténé des demandes traitées.
        """
        demande_success = self.__get_success_Demandes()
        texte = ""
        for index,demande in enumerate(demande_success):
            texte += (f"============DEMANDE n°{index+1}===========\n")
            texte += demande.__str__()
        return texte

# Test manuel : analyse d'un MPN d'exemple (l'export Excel et l'archivage pickle sont commentés plus bas).
if __name__=="__main__":
    test = Analyse()
    test.extract_mpns(["R-6002"],True)
    mes_metadonnees = {
        'Projet': 'Analyse BOM'}
    test.add_metadatas(mes_metadonnees)
    print(test.analyse_components(False,True))
    

    # test.exporter_excel(Path("C:/Users/alexis.auger/Documents/GitHub/Ollama/src/assets/V2.xlsx"))
    # with open(Path("C:/Users/alexis.auger/Documents/GitHub/Ollama/src/assets/test.pkl"),'wb')as f:
    #     pickle.dump(test,f)
