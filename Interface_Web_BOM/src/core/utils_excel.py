"""Utilitaires de lecture de fichiers Excel et CSV pour la détection des MPN d'une BOM.

Fonctions :
    extraire_colonnes()       décrit les en-têtes de chaque feuille sous forme de prompt pour l'IA ;
    extraire_liste_colonne()  extrait les valeurs d'une colonne désignée ;
    is_likely_mpn()           teste si un mot ressemble à une référence fabricant.
"""


import pandas as pd
from pathlib import Path
import warnings
import re 
def extraire_colonnes(uploaded_file):
  """Décrit les en-têtes de chaque feuille d'un classeur Excel (ou d'un CSV) sous forme de prompt pour l'IA.

  Les 50 premières lignes de chaque feuille sont analysées. Pour chaque feuille,
  les lignes et colonnes vides sont ignorées, puis la première ligne dont le
  nombre de cellules renseignées atteint 80 % du maximum est retenue comme ligne
  d'en-têtes (le premier tableau identifié de la feuille est utilisé). Un CSV est
  lu avec détection du séparateur (encodage utf-8, puis latin-1 en repli) et
  traité comme une feuille unique nommée "CSV_File".

  Parameters
  ----------
  uploaded_file : str | file-like
      Chemin ou objet fichier (par ex. fichier téléversé dans Streamlit) au format
      Excel ou CSV.

  Returns
  -------
  dict
      {"Status": "Success", "content": texte} où le texte est un prompt listant,
      pour chaque feuille, son nom, l'index de la ligne d'en-têtes et les noms de
      colonnes ; ou {"Status": "Failed", "content": message d'erreur}.
  """
  try : 
    warnings.filterwarnings('ignore', category=UserWarning, module='openpyxl')
        
        # 1. Remise à zéro du pointeur de fichier (indispensable avec Streamlit)
    if hasattr(uploaded_file, 'seek'):
        uploaded_file.seek(0)
        
    # 2. Vérification de l'extension pour savoir si c'est un CSV ou Excel
    est_csv = False
    if hasattr(uploaded_file, 'name') and uploaded_file.name.lower().endswith('.csv'):
        est_csv = True
    elif isinstance(uploaded_file, str) and uploaded_file.lower().endswith('.csv'):
        est_csv = True

    # 3. Lecture du fichier selon son type
    if est_csv:
      try:
          df_csv = pd.read_csv(uploaded_file, header=None, nrows=50, sep=None, engine='python', encoding='utf-8')
      except UnicodeDecodeError:
          if hasattr(uploaded_file, 'seek'):
              uploaded_file.seek(0) # On rembobine le fichier avant de réessayer
          df_csv = pd.read_csv(uploaded_file, header=None, nrows=50, sep=None, engine='python', encoding='latin-1')
      
      excel_data = {"CSV_File": df_csv}
    else:
        excel_data = pd.read_excel(uploaded_file, sheet_name=None, header=None, nrows=50)
        
    texte_pour_ia = "Identify the exact column reference for the electronic components (Manufacturer Part Number,REF) and the Bill of Materials (BOM)/Nomenclature sheet. Return null if not found. Here are the available columns per sheet:\n"
    for nom_feuille, df in excel_data.items():
        df = df.dropna(how='all').dropna(axis=1, how='all')
        if df.empty:
          continue
      
        df_bouche = df.ffill(axis=0)
        max_cases_remplies = df_bouche.count(axis=1).max()
        seuil_acceptation = max_cases_remplies * 0.8
        lignes_candidates = df_bouche[df_bouche.count(axis=1) >= seuil_acceptation]

        if lignes_candidates.empty:
          continue
        ligne_entetes_index = lignes_candidates.index[0]
        vraies_colonnes = df.loc[ligne_entetes_index].dropna().astype(str).tolist()

        vraies_colonnes = [col.strip().replace('\n', ' ') for col in vraies_colonnes if col.strip()]
        colonnes_texte = ", ".join(vraies_colonnes)
        texte_pour_ia += f"- [sheet : {nom_feuille} ] (line : {ligne_entetes_index}) : {colonnes_texte}\n"
    return {"Status" : "Success", "content" : texte_pour_ia}
  except Exception as e:
    print(e)
    return {"Status" : "Failed", "content" : str(e)}

def extraire_liste_colonne(fichier_excel, response):
    """Extrait les valeurs d'une colonne désignée sous forme de liste de chaînes.

    La localisation de la colonne est donnée par `response` (schéma `Ref` :
    feuille, ligne d'en-têtes, nom de colonne). Les valeurs vides sont ignorées,
    les espaces de début/fin supprimés et les retours à la ligne remplacés par des
    espaces. Un CSV est lu avec détection du séparateur (utf-8, puis latin-1 en repli).

    Parameters
    ----------
    fichier_excel : str | file-like
        Chemin ou objet fichier au format Excel ou CSV.
    response : Ref
        Objet portant les attributs `sheet` (nom de la feuille), `line` (index
        Python, à partir de 0, de la ligne d'en-têtes) et `column` (nom exact de la
        colonne).

    Returns
    -------
    dict
        {"Status": "Success", "content": list[str]} ou {"Status": "Failed",
        "content": message d'erreur}, notamment si la colonne n'existe pas à la
        ligne indiquée.
    """

    try : 
      warnings.filterwarnings('ignore', category=UserWarning, module='openpyxl')
      nom_feuille = response.sheet
      ligne_entete_index = response.line
      nom_colonne = response.column
      
      # 1. Remise à zéro du pointeur de fichier
      if hasattr(fichier_excel, 'seek'):
          fichier_excel.seek(0)
          
      # 2. Vérification de l'extension
      est_csv = False
      if hasattr(fichier_excel, 'name') and fichier_excel.name.lower().endswith('.csv'):
          est_csv = True
      elif isinstance(fichier_excel, str) and fichier_excel.lower().endswith('.csv'):
          est_csv = True

      # 3. Lecture selon le type
      if est_csv:
        try:
            df = pd.read_csv(fichier_excel, header=ligne_entete_index, sep=None, engine='python', encoding='utf-8')
        except UnicodeDecodeError:
            if hasattr(fichier_excel, 'seek'):
                fichier_excel.seek(0)
            df = pd.read_csv(fichier_excel, header=ligne_entete_index, sep=None, engine='python', encoding='latin-1')
      else:
          df = pd.read_excel(fichier_excel, sheet_name=nom_feuille, header=ligne_entete_index)
      df_columns = df.columns.astype(str).str.strip().str.replace('\n', ' ')

      if nom_colonne not in df_columns:
          return {"Status" : "Failed", "content" : f"La colonne '{nom_colonne}' n'existe pas à cette ligne"}
      donnees_brutes = df[nom_colonne]
      liste_strings = donnees_brutes.dropna().astype(str).str.strip().str.replace('\n', ' ').tolist()
      liste_finale = [val for val in liste_strings if val]
      
      return {"Status" : "Success", "content" : liste_finale}
    except Exception as e:
          print(e)
          return {"Status" : "Failed", "content" : str(e)}

def is_likely_mpn(word):
    """Indique si un mot peut être une référence fabricant (MPN).

    Critères : longueur comprise entre 2 et 30 caractères et au moins un chiffre.

    Parameters
    ----------
    word : str
        Mot à tester.

    Returns
    -------
    bool
        True si le mot satisfait les critères.
    """
    if len(word) < 2 or len(word) > 30:
        return False
    # Contient au moins une lettre et au moins un chiffre
    if not (re.search(r'[0-9]', word)):
        return False
    return True