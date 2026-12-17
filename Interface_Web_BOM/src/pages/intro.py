"""Page Streamlit d'accueil « Outil d'Analyse BOM ».

Présente l'outil, les métriques d'utilisation, les distributeurs disponibles et
les étapes de fonctionnement.
"""

import streamlit as st
from src.Class.Data import lister_archives 


def intro():
    """Affiche la page d'accueil.

    Contenu : titre et description, métriques (nombre d'analyses archivées, date de
    la dernière activité), distributeurs disponibles, présentation du
    fonctionnement en 4 étapes et boutons de navigation vers la page d'analyse et la
    page des archives.
    """

    # 1. En-tête de la page
    st.title("Outil d'Analyse BOM")
    st.markdown(
        "Analysez automatiquement une ou plusieurs BOM afin de vérifier la disponibilité des composants et d'accéder aux informations techniques et commerciales."
    )

    st.divider()

    # 2. Aperçu rapide des métriques (base SQLite des archives)
    archives = lister_archives()
    nb_archives = len(archives)
    derniere_date = archives[0]["date_creation"] if archives else "Aucune"

    col1, col2 = st.columns(2)
    col1.metric(label="📁 Analyses archivées", value=nb_archives)
    col2.metric(label="🕒 Dernière activité", value=derniere_date)

    st.divider()
    st.subheader("Distributeurs disponibles")
    st.markdown(
        "Digikey, Mouser, Farnell, Future Electronics, Element14, Newark"
    )
    st.divider()
    # 3. Présentation simple du fonctionnement en 3 étapes
    st.subheader("Comment ça marche ?")

    c1, c2,c3, c4 = st.columns(4)
    with c1:
        st.info("**1. Importation**\n\nRechercher vos composants ou Chargez votre fichier BOM au format Excel ou CSV.")
    with c2:
        st.info("**2. Analyse Composants**\n\nRecherche des informations composants(status, spécifications, offres)")
    with c3:
        st.info("**3. Recherche d'équivalents**\n\nRecherche d'équivalents et remplissage des champs pour demande de composants")
    with c4:
        st.info("**4. Export & Archive**\n\nTéléchargez le rapport complété et retrouvez-le dans vos archives.")

    st.write("")  # Espacement vertical

    # 4. Boutons d'action pour naviguer directement vers les autres pages
    btn_col1, btn_col2, _ = st.columns([1.5, 1.5, 2])

    with btn_col1:
        if st.button("Analyser une BOM", type="primary", use_container_width=True):
            st.switch_page("pages/page_analyse.py")

    with btn_col2:
        if st.button("📂 Consulter les archives", use_container_width=True):
            st.switch_page("pages/archives.py")


if __name__ == '__main__' :
    intro()