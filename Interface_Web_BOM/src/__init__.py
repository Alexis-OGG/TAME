"""Point d'entrée de l'application Streamlit « Mon Application BOM ».

Initialise la journalisation, la configuration de la page et les variables
d'état de session, puis déclare la navigation entre les pages (accueil,
analyse de composants, archives). Le point d'entrée est la fonction `main()`.
"""

import streamlit as st
from src.Class.Analyse import Analyse
import logging
from src.core.logging_config import setup_logging
import os
from dotenv import load_dotenv
import requests
load_dotenv()



def ollama_disponible():
    """
    Vérifie si le serveur Ollama est accessible.

    Returns
    -------
    bool
        True si Ollama répond, False sinon.
    """
    try:
        response = requests.get(
            "http://localhost:11434/api/tags",
            timeout=2
        )
        return response.status_code == 200

    except requests.exceptions.RequestException:
        return False

def main():
    """Configure l'application et lance la navigation multi-pages.

    Étapes :
        1. configuration de la journalisation ;
        2. mise en page large et titre de l'onglet ;
        3. initialisation, s'ils sont absents, des états de `st.session_state` ;
        4. déclaration des pages et lancement de la navigation.

    États de session initialisés :
        Analyse : instance d'`Analyse` en cours ;
        button_state, equiv_button_state, all_equiv_button_state : états des
            boutons de lancement de l'analyse et de recherche d'équivalents ;
        text, file : saisie de MPN et fichier BOM ;
        complete_status_1, complete_status_2 : fin de l'analyse des composants / de
            la recherche d'équivalents ;
        auto_save, is_saved : sauvegarde automatique et état d'enregistrement ;
        debug : messages d'erreur par distributeur ;
        id_Analyse : identifiant de l'analyse en cours ;
        nombre_max_equiv : nombre maximal d'équivalents par composant (1 par défaut) ;
        cloud_AI_available : première clé d'API cloud définie (GEMINI, GROQ, OPENAI
            ou ANTHROPIC), sinon None ;
        type_AI : mode d'IA (False = cloud, True = local ; local si aucune clé cloud).
    """
    setup_logging(logging.INFO)
    st.set_page_config(layout="wide", page_title="Mon Application BOM")
    # Variables d'état de la session
    if 'Analyse' not in st.session_state:
            st.session_state.Analyse = Analyse()
    if 'button_state' not in st.session_state:
        st.session_state.button_state = False
    if 'text' not in st.session_state:
            st.session_state.text = ""
    if 'file' not in st.session_state:
                st.session_state.file = None
    if 'equiv_button_state' not in st.session_state:
        st.session_state.equiv_button_state = False
    if 'complete_status_1' not in st.session_state:
        st.session_state.complete_status_1 = False
    if 'complete_status_2' not in st.session_state:
        st.session_state.complete_status_2 = False

    if 'auto_save'not in st.session_state:
        st.session_state.auto_save = False  
    if 'is_saved'not in st.session_state:
            st.session_state.is_saved = False  
    if 'debug'not in st.session_state:
        st.session_state.debug = None  
    if "id_Analyse" not in st.session_state:
        st.session_state.id_Analyse = None
    if "all_equiv_button_state" not in st.session_state:
        st.session_state.all_equiv_button_state=False
    if "nombre_max_equiv" not in st.session_state:
        st.session_state.nombre_max_equiv=1
    if "cloud_AI_available" not in st.session_state:
        st.session_state.cloud_AI_available= os.getenv("GITHUB_COPILOT_ENABLED") or os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if "local_AI_available" not in st.session_state:
            st.session_state.local_AI_available=ollama_disponible()
    if 'type_AI' not in st.session_state:
        st.session_state.type_AI = not st.session_state.cloud_AI_available # False = cloud, True = local

    page_intro = st.Page(
            "pages/intro.py", 
            title="Informations générales", 
            icon=":material/info:", 
            default=True  # Définit cette page comme page d'accueil au lancement
    )

    page_analyse = st.Page(
        "pages/page_analyse.py", 
        title="Analyse de Composants (BOM)", 
        icon=":material/analytics:", )
    page_archives = st.Page(
        "pages/archives.py", 
        title="Archives", 
        icon=":material/folder:"
    )
    pg = st.navigation([page_intro,page_analyse,page_archives])
    pg.run()


if __name__ == '__main__' :

    main()