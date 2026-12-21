"""Page Streamlit « Analyse de Composants (BOM) ».

Permet de saisir des MPN ou de charger une BOM (Excel/CSV), de lancer l'analyse
auprès des distributeurs, de rechercher des équivalents pour les composants
Obsolètes/NRND ou pour tous les composants, puis d'exporter ou d'archiver le
résultat.
"""

import streamlit as st
from src.Class.Analyse import Analyse
import pandas as pd
from src.core.lecture_excel import lire_excel_sans_fusion, pour_affichage  
from src.Class.Data import archiver_instance
import time
import uuid
import logging
logger = logging.getLogger(__name__)

def analyse_page():
    """Affiche la page d'analyse et orchestre le traitement via `st.session_state`.

    Déroulé de la page :
        1. options : IA locale ou cloud, recherche d'équivalents (composants
           NRND/OBSO ou tous), nombre maximal d'équivalents, sauvegarde automatique,
           saisie des MPN ("MPN1;MPN2;...") ou chargement d'une BOM ;
        2. au lancement : extraction des MPN (texte ou fichier), analyse des
           composants (`Analyse.analyse_components`) puis génération du classeur Excel ;
        3. tableau de bord (métadonnées de l'analyse) et liste des composants
           Obsolètes/NRND ;
        4. recherche d'équivalents (`Analyse.analyse_equiv_obso` ou
           `Analyse.analyse_equiv_all`) et affichage des résultats par onglet ;
        5. données brutes, export Excel, sauvegarde manuelle ou automatique
           (`archiver_instance`) ;
        6. messages d'information ou d'erreur par distributeur.

    États de session utilisés :
        button_state : analyse lancée (le bouton devient « Réinitialiser ») ;
        complete_status_1 / complete_status_2 : analyse des composants terminée /
            recherche d'équivalents terminée ;
        equiv_button_state / all_equiv_button_state : recherche d'équivalents demandée
            (composants NRND/OBSO / tous les composants) ;
        nombre_max_equiv, auto_save, is_saved, id_Analyse, debug, text, file, type_AI.
    """

    def click_button_equiv():
        """Inverse l'état du bouton de recherche d'équivalents (lancement ou annulation)."""
        st.session_state.equiv_button_state = not st.session_state.equiv_button_state 

    def click_button():
        """Gère le bouton principal : lancement ou réinitialisation de l'analyse.

        Lors d'une réinitialisation, les états de la session sont remis à zéro. Dans
        tous les cas, l'état du bouton est inversé et une nouvelle `Analyse` est créée
        avec un identifiant de 8 caractères (UUID4 tronqué).
        """
        if st.session_state.button_state :
            st.session_state.complete_status_1 = False
            st.session_state.complete_status_2 = False
            st.session_state.equiv_button_state=False
            st.session_state.all_equiv_button_state=False
            st.session_state.text = ""
            st.session_state.text = None
            st.session_state.is_saved = False
            st.session_state.debug=None
        st.session_state.button_state = not st.session_state.button_state
        st.session_state.Analyse = Analyse()
        st.session_state.id_Analyse = str(uuid.uuid4())[:8]

    def verifier_annulation():
        """Callback d'annulation transmis aux traitements.

        Returns
        -------
        bool
            True lorsque l'analyse a été réinitialisée (`button_state` à False).
        """
        return not st.session_state.button_state


    st.toggle("IA Local" if st.session_state.type_AI  else "IA Cloud",key="type_AI",disabled=not st.session_state.cloud_AI_available)
    if not st.session_state.cloud_AI_available:
        st.warning("Aucun provider LLM Cloud configuré dans l'environnement (.env vide ou incomplet).")
    if not st.session_state.local_AI_available:
        st.warning("Le serveur Ollama n'est pas lancé, veuillez ouvrir Ollama pour le lancer. Redémarrez ensuite l'interface.")
    st.title("Analyse de Composants (BOM)")
    col1, col2 = st.columns([0.7, 0.3])
    List_to_analyze=[]



    

    # Options d'analyse et bouton de lancement
    if not st.session_state.button_state :
        st.session_state.equiv_button_state = st.checkbox(label="Chercher équivalents pour composants NRND/OBSO uniquement")
        st.session_state.all_equiv_button_state = st.checkbox(label="Chercher équivalents pour tous les composants ")
        st.session_state.nombre_max_equiv = st.selectbox(label="Nombre max d'équivalents par composant (Augmente le temps d'exécution)",options=[1, 2, 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20],index=st.session_state.nombre_max_equiv-1)
        # print(st.session_state.nombre_max_equiv)
        st.session_state.auto_save = st.checkbox(label="Sauvegarder données automatiquement")
        with col1:
            st.session_state.text = st.text_input(label="FORMAT -> MPN1;MPN2;MPN3",placeholder="Rentrez un ou plusieurs composants",type='search')
        
        with col2:
            st.session_state.file = st.file_uploader(label="BOM",accept_multiple_files=False,type=[".csv",".xlsx",".xlsm"])
        label_bouton = "Lancer l'analyse"
        type_bouton = "primary"
    else:
        label_bouton = "❌Réinitialiser"
        type_bouton = "secondary"
    st.button(
            label_bouton, 
            type=type_bouton, # Style du bouton
            on_click=click_button, 
            key="btn_lancer"
        )
    # Vérification de la présence d'un texte ou d'un fichier avant l'analyse
    if st.session_state.button_state and not st.session_state.complete_status_1 :    
        response = {"Status":"Failed"}
        
        if st.session_state.text :
            logger.info("Analyse du ou des composants recherché(s)")
            with st.spinner("Analyse du ou des composants recherché(s)...", show_time=True):
                response = (st.session_state.Analyse).extract_mpns(str(st.session_state.text).split(";"),st.session_state.type_AI)
        elif st.session_state.file :
            with st.spinner("Analyse du fichier joint...", show_time=True):
                response = (st.session_state.Analyse).find_list_mpn_excel(st.session_state.file,st.session_state.type_AI,verifier_annulation)
                time.sleep(0.1)
                
            if response["Status"]=="Failed":
                logger.error(response)
                st.warning(body=f"""Aucun colonne MPN n'a pu être identifiée dans le fichier Excel ou csv """)
                st.session_state.button = False
            else:
                logger.info(response)
        # Aucune saisie
        else :
            st.warning(body="Veuillez entrer des données valides avant de lancer  l'analyse")
            st.session_state.button = False

        # Lancement de l'analyse lorsque les MPN sont valides
        if response["Status"]=="Success" :
            with st.spinner("Analyse du ou des composants identifié(s)...", show_time=True):
                logger.info("Analyse du ou des composants identifié(s)")
                response= (st.session_state.Analyse).analyse_components(False,False,verifier_annulation)               
                logger.info(f"Status Analyse composants : [gras]{response["Status"]}[/gras]")
                with st.spinner("Affichage des données...", show_time=True):
                    data = (st.session_state.Analyse).exporter_excel()
                st.session_state.debug = response["content"]
                if data["Status"]=="Success":
                    st.session_state.complete_status_1 = True
                    st.rerun()

    
    if st.session_state.complete_status_1 : 
        # Affichage du tableau de bord
        with st.spinner("Affichage tableau de bords...", show_time=True):
            # Ajout de l'identifiant de l'analyse
            st.session_state.Analyse.metadatas["ID"]=st.session_state.id_Analyse
            items_metadata = list(st.session_state.Analyse.metadatas.items())
            st.subheader("Tableau de Bords")
            metriques_par_ligne = 3
            for i in range(0, len(items_metadata), metriques_par_ligne):
                colonnes = st.columns(metriques_par_ligne)
                items_de_la_ligne = items_metadata[i : i + metriques_par_ligne]
                for col, (cle, valeur) in zip(colonnes, items_de_la_ligne):
                    with col:
                        st.metric(label=cle, value=valeur)
           
        
        #Gestion des équivalents
        liste_obso_nrnd = (st.session_state.Analyse).get_mpn_obso()
        liste_obso_nrnd.extend((st.session_state.Analyse).get_mpn_NRND())
        liste_obso_nrnd.extend((st.session_state.Analyse).get_mpn_verif())
        if liste_obso_nrnd : 
            st.divider()
            st.subheader("Gestion Composants Obsolètes/NRND")
            st.write(f"Liste -> {";".join(liste_obso_nrnd)}")
            # Bouton de recherche d'équivalents
            if not st.session_state.complete_status_2 :
                if not st.session_state.equiv_button_state and not st.session_state.all_equiv_button_state :
                    label_bouton = "Recher équivalents et demande de composant"
                    type_bouton = "primary"
                else:
                    label_bouton = "❌Annuler"
                    type_bouton = "secondary"
                col3, col4 = st.columns([0.5, 0.5])
                with col3:
                    st.button(
                            label_bouton, 
                            type=type_bouton, # Style du bouton
                            on_click=click_button_equiv, 
                        )
                with col4:
                    st.session_state.nombre_max_equiv = st.selectbox(label="Nombre max d'équivalents par composant (Augmente le temps d'exécution)",options=[1, 2, 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20],index=st.session_state.nombre_max_equiv-1)

        
        # Affichage des équivalents trouvés
        if st.session_state.complete_status_2 :
            feuilles_excel = lire_excel_sans_fusion(st.session_state.Analyse.data_excel)
            # feuilles_excel = pd.read_excel(st.session_state.Analyse.data_excel, sheet_name=None,engine='openpyxl')
            noms_onglets = list(feuilles_excel.keys())
            noms_onglets.remove("Metadata")
            noms_onglets.remove("Technique")
            noms_onglets.remove("Achat")
            if noms_onglets:
                onglets = st.tabs(noms_onglets)
                for onglet, nom_feuille in zip(onglets, noms_onglets):
                    with onglet:
                        df = feuilles_excel[nom_feuille]
                        df_affichage = pour_affichage(df)
                        st.dataframe(
                            df_affichage, 
                            width="stretch",
                            column_config={
                            "Fiche technique": st.column_config.LinkColumn(
                                "Lien vers le PDF", # Titre affiché pour la colonne
                                # display_text="Ouvrir le document" # Optionnel : remplace la longue URL par ce texte cliquable
                            )
                        })
            else:
                st.warning("Le ou les équivalents n'ont pas été trouvés")
            
        # Analyse des équivalents (composants NRND/OBSO ou tous les composants)
        if (st.session_state.equiv_button_state or st.session_state.all_equiv_button_state) and not st.session_state.complete_status_2 :
            if st.session_state.equiv_button_state:
                with st.spinner("Analyse du ou des composants Equivalents...", show_time=True):
                    response_obso = (st.session_state.Analyse).analyse_equiv_obso(st.session_state.nombre_max_equiv,st.session_state.type_AI,verifier_annulation)
                if response_obso["Status"]!="Failed":
                    with st.spinner("Affichage des données...", show_time=True):
                        data_obso = (st.session_state.Analyse).exporter_excel()
                        if data_obso["Status"]=="Success":
                            st.session_state.complete_status_2 = True
                            st.rerun()
                else:
                    st.session_state.complete_status_2 = True
                    st.rerun()
            elif st.session_state.all_equiv_button_state:
                with st.spinner("Analyse du ou des composants Equivalents...", show_time=True):
                    response_all_comp = (st.session_state.Analyse).analyse_equiv_all(st.session_state.nombre_max_equiv,st.session_state.type_AI,verifier_annulation)
                if response_all_comp["Status"]!="Failed":
                    with st.spinner("Affichage des données...", show_time=True):
                        data_comp = (st.session_state.Analyse).exporter_excel()
                        if data_comp["Status"]=="Success":
                            st.session_state.complete_status_2 = True
                            st.rerun()
                else:
                    st.session_state.complete_status_2 = True
                    st.rerun()
        
        # Affichage des données brutes
        st.divider()
        st.subheader("Données brutes")
        feuilles_excel = lire_excel_sans_fusion(st.session_state.Analyse.data_excel)
        # feuilles_excel = pd.read_excel(st.session_state.Analyse.data_excel, sheet_name=None,engine='openpyxl')
        noms_onglets = list(feuilles_excel.keys())
        noms_onglets.remove("Metadata")
        onglets = st.tabs(noms_onglets)
        for onglet, nom_feuille in zip(onglets, noms_onglets):
            with onglet:
                df = feuilles_excel[nom_feuille]
                # df = df.ffill()
                # df_affichage = df.astype(str)
                df_affichage = pour_affichage(df)
                st.dataframe(
                    df_affichage, 
                    width="stretch",
                    column_config={
                        "Fiche technique": st.column_config.LinkColumn(
                            "Lien vers le PDF", # Titre affiché pour la colonne
                            # display_text="Ouvrir le document" # Optionnel : remplace la longue URL par ce texte cliquable
                        )
                    }
                )
                
        #Bouton de téléchargement
        st.divider()
        st.download_button(
            label="Exporter données BOM",
            data = st.session_state.Analyse.data_excel.getvalue(),
            file_name=f"BOM_data_{st.session_state.id_Analyse}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            icon=":material/download:",
        )

        if st.button(
            label="Sauvegarder les données",
            type ="primary",
            on_click = archiver_instance,
            args=(st.session_state.Analyse,st.session_state.Analyse.metadatas["Date d'exécution"],st.session_state.id_Analyse)
        ) :
            st.session_state.is_saved = True
        if st.session_state.is_saved:
            st.success("✅ Données enregistrées")
        # Sauvegarde automatique
        if st.session_state.auto_save and not ((st.session_state.equiv_button_state) and not st.session_state.complete_status_2) and not st.session_state.is_saved:
            archiver_instance(st.session_state.Analyse,st.session_state.Analyse.metadatas["Date d'exécution"],st.session_state.id_Analyse)

    if st.session_state.debug :
        st.divider()
        st.subheader("Informations distributeurs :")
        for mpn , errors in st.session_state.debug.items():
            lignes_erreurs = "\n".join(
                [f"- **{dist}** : {msg}" for dist, msg in errors.items()]
            )
            if lignes_erreurs:
                st.warning(f"**{mpn}**\n{lignes_erreurs}")
           
if __name__ == '__main__' :
    analyse_page()