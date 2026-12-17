"""Module Data : archivage persistant des analyses (SQLite + pickle).

Principe : chaque instance d'`Analyse` est sérialisée dans un fichier
`archive_<id>.pkl` (dossier data/archives) et référencée dans la base SQLite
`dataset.db` (table `archives` : id, date_creation, pkl_path).

Fonctions principales :
    init_archives()      crée la table si besoin
    archiver_instance()  sauvegarde une instance
    lister_archives()    liste les archives (récentes d'abord)
    load_archive()       recharge une instance
    supprimer_instance() supprime l'entrée SQLite et le .pkl

Les fichiers .pkl sont lus avec `pickle` : seules les archives produites par
cette application sont chargées.
"""

import sqlite3
import os 
import pickle
import logging
logger = logging.getLogger(__name__)

from contextlib import contextmanager
# Chemin de la base SQLite : <dossier parent du module>/data/archives/dataset.db
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)),"data","archives","dataset.db")
# Dossier de stockage des fichiers .pkl.
OBJECTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)),"data","archives")

@contextmanager
def get_db():
    """Gestionnaire de contexte pour une connexion SQLite.

    Valide (commit) si le bloc réussit, annule (rollback) en cas d'exception, et
    ferme toujours la connexion.

    Yields
    ------
    sqlite3.Connection
        Connexion ouverte sur la base `DB_PATH`.
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_archives():
    """Crée la table `archives` si elle n'existe pas.

    Appelée au démarrage de l'application.
    """
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS archives (
                id TEXT PRIMARY KEY,
                date_creation TEXT,
                pkl_path TEXT
            )
        """)

def archiver_instance(instance_objet, date_creation: str,archive_id:str):
    """Sauvegarde une instance en .pkl et référence son chemin dans SQLite.

    Parameters
    ----------
    instance_objet : Any
        Objet picklable (typiquement une `Analyse`).
    date_creation : str
        Date de création, stockée telle quelle (le tri SQL est alphabétique :
        le format ISO AAAA-MM-JJ HH:MM assure un tri chronologique).
    archive_id : str
        Identifiant de l'archive, utilisé dans le nom du fichier
        `archive_<id>.pkl` et comme clé primaire dans SQLite.
    """
    # Chemin du fichier .pkl de l'archive, construit à partir de son identifiant.
    pkl_path = os.path.join(OBJECTS_DIR , f"archive_{archive_id}.pkl")

    # Étape 1 : sérialisation de l'instance dans le fichier .pkl ;
    # étape 2 : référencement de l'archive dans SQLite.
    with open(pkl_path, "wb") as f:
        pickle.dump(instance_objet, f)

    with get_db() as conn:
        conn.execute(
            "INSERT INTO archives (id, date_creation, pkl_path) VALUES (?, ?, ?)",
            (archive_id, date_creation, str(pkl_path))
        )
    logger.info(f"Analyse enregistrée -> id: {archive_id} ")

def lister_archives() -> list[dict]:
    """Retourne toutes les archives, de la plus récente à la plus ancienne.

    Returns
    -------
    list[dict]
        Une entrée par archive : {"id", "date_creation", "pkl_path"}.
    """
    with get_db() as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            "SELECT id, date_creation, pkl_path FROM archives ORDER BY date_creation DESC"
        )
        return [dict(row) for row in cursor.fetchall()]

def supprimer_instance(selection):
    """Supprime une archive : ligne SQLite puis fichier .pkl associé.

    Parameters
    ----------
    selection : dict
        Entrée telle que renvoyée par `lister_archives()` (clé "id" utilisée).
    """
    with get_db() as conn:
        conn.execute(
            f"""DELETE FROM archives WHERE id = ? """,(selection["id"],)
          
        )
    pkl_path = os.path.join(OBJECTS_DIR , f"archive_{selection["id"]}.pkl")
    os.remove(pkl_path)
    logger.info(f"Analyse supprimée -> id: {selection["id"]}")

def load_archive(selection):
    """Recharge une instance archivée depuis son fichier .pkl.

    Parameters
    ----------
    selection : dict
        Entrée de `lister_archives()` (clé "id").

    Returns
    -------
    Any
        L'objet désérialisé (ex. une `Analyse`).
    """
    pkl_path = os.path.join(OBJECTS_DIR , f"archive_{selection["id"]}.pkl")
    with open(pkl_path, "rb") as f:
        data = pickle.load(f)
    return data
if __name__ == '__main__' :
    init_archives()