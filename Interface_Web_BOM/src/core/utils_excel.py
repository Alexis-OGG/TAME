
import pandas as pd
from pathlib import Path
import warnings
import re 
def extraire_colonnes(uploaded_file):
  """
  Goal : 
    Cette fonction Analyse les 50 premières ligne de chaque feuille d'un Classeur Excel etextrait le noms des colonnes du premier tableau identifié de la feuill. 
    Cette fonction n'est pas efficace si plusieurs tableaux sont présents dans une même feuille
  Input : Chemin de fichier Excel
  Output : Prompt IA listes entêtes de chaque feuille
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
    """
    Extrait les données d'une colonne spécifique sous forme de liste de strings.
    
    :param fichier_excel: Chemin vers le fichier (str)
    :param nom_feuille: Nom de la feuille Excel (str)
    :param ligne_entete_index: Numéro de la ligne d'en-tête (Index Python commençant à 0. 
                               Si c'est la ligne 10 dans Excel, mettre 9).
    :param nom_colonne: Nom exact de la colonne (str)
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
    """Vérifie si un mot ressemble à un MPN (Lettres + Chiffres, taille > 4)"""
    if len(word) < 2 or len(word) > 30:
        return False
    # Contient au moins une lettre et au moins un chiffre
    if not (re.search(r'[0-9]', word)):
        return False
    return True