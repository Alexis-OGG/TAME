"""Page Streamlit « Archives des BOM analysées ».

Liste les analyses archivées, permet de supprimer des archives, d'afficher le
contenu des classeurs et de les exporter au format Excel.
"""

import streamlit as st
from src.Class.Data import *
import pandas as pd
from src.core.lecture_excel import pour_affichage,lire_excel_sans_fusion
def archives():
    """Affiche la liste des archives et le détail des lignes sélectionnées.

        * « Supprimer lignes cochées » supprime les archives sélectionnées
          (`supprimer_instance`) ;
        * le tableau permet la sélection multiple de lignes ;
        * pour chaque ligne sélectionnée : rechargement de l'archive
          (`load_archive`), affichage des feuilles du classeur (hors « Metadata ») et
          bouton d'export Excel.
    """
    st.title(body="Archives des BOM analysées")
    st.divider()
    data = lister_archives()
    if st.button("Supprimer lignes cochées"):
        for ligne in st.session_state.data["selection"]["rows"]:
            supprimer_instance(data[ligne])
        st.session_state.data= {'selection': {'rows': []}}
        st.rerun()    
    event = st.dataframe(data,on_select="rerun",key="data",selection_mode=["multi-row"],)
    
    
    st.divider()
    lignes_selectionnees = event.selection

    if lignes_selectionnees:
        for ligne in lignes_selectionnees["rows"]:
            st.subheader(f"Données brutes id : {data[ligne]["id"]}")
            line_data=load_archive(data[ligne]).data_excel
            feuilles_excel = lire_excel_sans_fusion(line_data)
            noms_onglets = list(feuilles_excel.keys())
            noms_onglets.remove("Metadata")
            onglets = st.tabs(noms_onglets)
            for onglet, nom_feuille in zip(onglets, noms_onglets):
                with onglet:
                    df = feuilles_excel[nom_feuille]
                    # df = df.ffill()
                    df_affichage = pour_affichage(df)
                    st.dataframe(
                        df_affichage, 
                        width="stretch",
                        column_config={
                            "Fiche technique": st.column_config.LinkColumn(
                                "Lien vers le PDF", # Titre affiché pour la colonne
                                display_text="Ouvrir le document" # Optionnel : remplace la longue URL par ce texte cliquable
                            )
                        }
                    )
            st.download_button(
                label="Exporter données BOM",
                data = line_data.getvalue(),
                file_name=f"BOM_data_{data[ligne]["id"]}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                icon=":material/download:",
            )


if __name__ == '__main__' :
    archives()