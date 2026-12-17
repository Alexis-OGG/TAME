"""Module RAG : extraction d'informations depuis des datasheets PDF.

Chaîne : PDF -> markdown (pymupdf4llm) -> découpage en chunks par titres puis
par taille (LangChain) -> embeddings stockés dans ChromaDB (en mémoire) ->
recherche des chunks proches d'une question -> réponse extraite par un LLM.

Classe principale : `Embeddings` (`index_document_V2` pour indexer,
`rag_query` pour interroger).

Variables d'environnement : `GEMINI_API_KEY` (embeddings cloud), via .env.
"""

import chromadb
from chromadb.utils import embedding_functions
import pymupdf4llm
from .AI import Agent_AI
from docling_core.types.doc import DocItemLabel, SectionHeaderItem, TableItem, PictureItem
import re
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
# Taille cible maximale d'un morceau de texte.
MAX_CHARS = 1800  # ≈ 450 tokens
import os
# Les clés API (GEMINI_API_KEY...) sont lues dans l'environnement (fichier .env).

def clean_chunk(text: str) -> str:
    """Nettoie un chunk markdown avant vectorisation.

    Supprime les balises <br>, le gras/italique markdown, les lignes séparatrices de
    tableaux (|---|---|), les suites de cellules vides, et normalise les espaces et
    sauts de ligne.

    Parameters
    ----------
    text : str
        Texte markdown brut.

    Returns
    -------
    str
        Texte nettoyé.
    """
    text = re.sub(r"<br\s*/?>", " ", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", text)
    text = re.sub(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$", "", text, flags=re.M)  # |---|---|
    text = re.sub(r"(\|\s*){3,}", "| ", text)       # suites de cellules vides
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

class Embeddings:
    """Base vectorielle (ChromaDB en mémoire) pour indexer et interroger des datasheets.

    Parameters
    ----------
    type : bool
        True  -> embeddings LOCAUX (Ollama, modèle qwen3-embedding:0.6b), collection "Datasheets_local" ;
        False -> embeddings CLOUD (Gemini), collection "Datasheets_cloud".

    Attributes
    ----------
    type : bool
        Mode d'embeddings (True = local, False = cloud), également transmis à l'agent
        de réponse.
    client : chromadb.EphemeralClient
        Client ChromaDB en mémoire.
    collection : chromadb.Collection
        Collection contenant les chunks indexés.
    """
    def __init__(self,type=False):
        """Crée le client ChromaDB en mémoire et la collection associée au mode choisi.

        Parameters
        ----------
        type : bool, optional
            True pour les embeddings locaux (Ollama), False pour les embeddings cloud
            (Gemini, clé `GEMINI_API_KEY`).
        """
        self.type = type
        # Choix du backend d'embeddings (local Ollama ou cloud Gemini).
        if type:
            self.client= chromadb.EphemeralClient()
            self.collection = self.client.get_or_create_collection("Datasheets_local",embedding_function=embedding_functions.OllamaEmbeddingFunction(model_name='qwen3-embedding:0.6b'))
        else:
            self.client= chromadb.EphemeralClient()
            self.collection = self.client.get_or_create_collection("Datasheets_cloud",embedding_function=embedding_functions.GoogleGeminiEmbeddingFunction(api_key_env_var="GEMINI_API_KEY"))

    def __texte_embedding(self, chunk):
        """Construit le texte à vectoriser pour un chunk.

        Le texte est formé des titres "Titre1 > Titre2 > Titre3", suivis du corps nettoyé.
        Préfixer par les titres donne au chunk le contexte de sa section d'origine.

        Parameters
        ----------
        chunk : Document
            Chunk LangChain (page_content + metadata avec les clés "Header 1/2/3").

        Returns
        -------
        str
            Texte à envoyer à la fonction d'embedding.
        """
        titres = " > ".join(
            chunk.metadata[k] for k in ("Header 1", "Header 2", "Header 3")
            if k in chunk.metadata
        )
        corps = clean_chunk(chunk.page_content)
        return f"{titres}\n{corps}" if titres else corps

    def __chunk_V2(self,chemin_pdf):
        """Convertit un PDF en markdown puis le découpe en chunks.

        Le markdown est d'abord découpé par titres (niveaux 1 à 3), puis par taille
        (500 caractères avec 150 de recouvrement).

        Parameters
        ----------
        chemin_pdf : str
            Chemin du fichier PDF local.

        Returns
        -------
        list[Document]
            Chunks LangChain (page_content + metadata contenant les titres "Header 1/2/3").
        """
        # PDF -> markdown (tableaux et titres conservés).
        texte_markdown = pymupdf4llm.to_markdown(chemin_pdf)
        # Premier découpage : par titres markdown, pour garder la structure du document.
        headers_to_split_on = [
            ("#", "Header 1"),
            ("##", "Header 2"),
            ("###", "Header 3"),
        ]
        splits_par_titre = MarkdownHeaderTextSplitter(headers_to_split_on=headers_to_split_on).split_text(texte_markdown)
        # Second découpage : taille ~500 caractères avec 150 de recouvrement pour ne pas couper une information.
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,     
            chunk_overlap=150,   
            # separators=["\n\n", "\n", " ", ""]
        )
        chunks_bruts = text_splitter.split_documents(splits_par_titre)
        return chunks_bruts
    
    def index_document_V2(self,mpn,fichier):
        """Indexe une datasheet PDF dans ChromaDB.

        Les chunks sont envoyés par lots (10 au départ) ; si un lot échoue (timeout
        Ollama, limite d'API...), la taille du lot est divisée par 2 jusqu'à 1, et un
        chunk qui échoue seul est ignoré. La progression est affichée sur la sortie
        standard.

        Parameters
        ----------
        mpn : str
            Référence du composant : préfixe des ids ("<mpn>_<n>") et métadonnée "doc".
        fichier : str
            Chemin du PDF.

        Returns
        -------
        int
            Nombre de chunks produits (y compris ceux éventuellement ignorés).
        """
        chunks = self.__chunk_V2(fichier)
        # Taille de lot initiale (adaptative en cas d'erreur).
        BATCH_SIZE = 10 
        print(f"Vectorisation de {len(chunks)} morceaux en lots de {BATCH_SIZE}...")
        i = 0
        while i < len(chunks):
            try : 
                batch_chunks = chunks[i:i + BATCH_SIZE]
                # Insertion (upsert) du lot courant ; sa taille réduite limite le risque de timeout d'Ollama.
                self.collection.upsert(
                    documents=[self.__texte_embedding(c) for c in batch_chunks],
                    ids=[f"{mpn}_{j}" for j in range(i, i + len(batch_chunks))],
                    metadatas=[{"doc": mpn, **c.metadata} for c in batch_chunks]
                )
                print(f"Lot {i // BATCH_SIZE + 1} inséré avec succès.")
                i += len(batch_chunks)  

            # Échec du lot : on réduit sa taille ; à 1, le chunk fautif est abandonné.
            except :
                if BATCH_SIZE==1: 
                    print("impossible")
                    i += 1
                else:
                    BATCH_SIZE=round(BATCH_SIZE/2)
        return len(chunks)
    
    
   
    def rag_query(self,question,n_docs=3,fonction_annulation=None):
        """Répond à une question à partir des chunks les plus proches de la collection.

        Les `2 * n_docs` chunks les plus proches sont injectés dans un prompt
        d'extraction ; la réponse est produite par un agent IA sans outils, à
        température basse et sans raisonnement. La question, le contexte et la réponse
        sont affichés sur la sortie standard.

        Parameters
        ----------
        question : str
            Question (ex. "What is the Output Voltage value for the LM35 ?").
        n_docs : int
            Nombre de chunks affichés pour le debug ; `2 * n_docs` chunks sont récupérés
            et injectés dans le prompt.
        fonction_annulation : Callable[[], bool] | None
            Callback d'annulation transmis à l'agent.

        Returns
        -------
        str
            Valeur extraite avec son unité, ou "null" si introuvable.
        """
        # Agent IA (local ou cloud selon `type`) sans outils ni sortie structurée : simple question/réponse.
        agent = Agent_AI(type=self.type)
        
        # Recherche sémantique : les 2*n_docs chunks les plus proches de la question.
        results = self.collection.query(query_texts=[question], n_results=n_docs*2)
        # context = "  \n\n  ".join(results['documents'][0][:n_docs])
        context = "  \n".join(results['documents'][0])
        # Prompt d'extraction strict : valeur + unité, ou null si absente du contexte.
        prompt = f"""You are a data extraction agent. Return only the specific data ask from the question with unit.
        IF not found, answer null.
        CONTEXT :
        {context}
        QUESTION : {question}
        RESPONSE :"""

        # Affichage de debug (question, contexte, réponse).
        print("============Question============")
        print(question)
        print("============context============")
        print("  \n-------------------\n  ".join(results['documents'][0][:n_docs]))
        print("============RESPONSE============")
        # Température basse et sans raisonnement : on veut une extraction rapide et déterministe.
        content = agent.run(message=prompt,temperature=0.1,think=False,fonction_annulation=fonction_annulation)
        return content

# Test manuel : indexe une datasheet Murata d'exemple.
if __name__=="__main__":  
    from dotenv import load_dotenv
    load_dotenv()  
    import os
    test= Embeddings()
    OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)),"data","assets","GRM31CD70G107MEA8-01A-EN.pdf")
    # with open(os.path.join(OUT_DIR,"sortie.md"),"r",encoding='utf-8') as f:
    #     fichier = f.read()
    
    print(test.index_document_V2('GRM31CD70G107MEA8K',OUT_DIR))


