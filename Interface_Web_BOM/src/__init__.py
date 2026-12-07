import streamlit as st
from src.Class.Analyse import Analyse
import logging
from src.core.logging_config import setup_logging
import os
from dotenv import load_dotenv
load_dotenv()

def main():
    setup_logging(logging.INFO)
    st.set_page_config(layout="wide", page_title="Mon Application BOM")
    #Variable State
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
        st.session_state.cloud_AI_available= os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if 'type_AI' not in st.session_state:
        st.session_state.type_AI = not st.session_state.cloud_AI_available #False = cloud , True = local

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