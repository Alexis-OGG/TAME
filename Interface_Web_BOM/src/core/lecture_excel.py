"""Lecture d'un classeur Excel (BytesIO) pour affichage dans Streamlit.

Contexte : `pd.read_excel` lit une cellule FUSIONNÉE comme "valeur dans la 1re
ligne, NaN dans les suivantes". Un remplissage `df.ffill()` renseignerait aussi
les cellules réellement vides (elles reprendraient la valeur du dessus).

Principe : seul l'intérieur des plages fusionnées est rempli, avec openpyxl. Une
cellule vide hors fusion reste vide.
"""
import io

import pandas as pd
from openpyxl import load_workbook


def lire_excel_sans_fusion(data_excel: io.BytesIO) -> dict[str, pd.DataFrame]:
    """Retourne {nom_de_feuille: DataFrame} avec les fusions dépliées.

    - Chaque cellule d'une plage fusionnée reçoit la valeur de la cellule en haut à gauche.
    - Les cellules vides en dehors des fusions restent vides (None).
    - La 1re ligne de chaque feuille sert d'en-tête.
    - Les valeurs gardent leur type (dtype=object) : pas de 5 -> 5.0 à cause des vides.

    Parameters
    ----------
    data_excel : io.BytesIO
        Contenu du classeur Excel (le curseur est replacé au début).

    Returns
    -------
    dict[str, pandas.DataFrame]
        Un DataFrame par feuille (DataFrame vide si la feuille ne contient aucune ligne).
    """
    data_excel.seek(0)
    wb = load_workbook(data_excel, data_only=True)
    feuilles: dict[str, pd.DataFrame] = {}
    for ws in wb.worksheets:
        # list(...) : la collection change quand on dé-fusionne.
        for plage in list(ws.merged_cells.ranges):
            valeur = ws.cell(plage.min_row, plage.min_col).value
            bornes = (plage.min_row, plage.max_row, plage.min_col, plage.max_col)
            ws.unmerge_cells(str(plage))
            for ligne in range(bornes[0], bornes[1] + 1):
                for col in range(bornes[2], bornes[3] + 1):
                    ws.cell(ligne, col).value = valeur

        lignes = list(ws.values)
        if not lignes:
            feuilles[ws.title] = pd.DataFrame()
            continue
        entetes = ["" if h is None else str(h) for h in lignes[0]]
        feuilles[ws.title] = pd.DataFrame(lignes[1:], columns=entetes, dtype=object)
    return feuilles


def pour_affichage(df: pd.DataFrame) -> pd.DataFrame:
    """Prépare un DataFrame pour `st.dataframe` : les cellules vides restent vides.

    Parameters
    ----------
    df : pandas.DataFrame
        Données à afficher.

    Returns
    -------
    pandas.DataFrame
        DataFrame de chaînes, sans 'None' ni 'nan'.
    """
    return df.fillna("").astype(str)


if __name__ == "__main__":
    # Test : A2:A4 fusionnée ("MPN1"), B3 réellement vide, B4 non vide.
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Achat"
    ws.append(["MPN", "Distributeur", "Stock"])
    ws.append(["MPN1", "DigiKey", 10])
    ws.append([None, None, 0])
    ws.append([None, "Mouser", None])
    ws.merge_cells("A2:A4")
    buf = io.BytesIO()
    wb.save(buf)

    df = lire_excel_sans_fusion(buf)["Achat"]
    print(pour_affichage(df).to_string())
    assert list(df["MPN"]) == ["MPN1", "MPN1", "MPN1"]        # fusion dépliée
    assert df["Distributeur"].tolist() == ["DigiKey", None, "Mouser"]  # vide conservé
    assert df["Stock"].tolist() == [10, 0, None]
    print("OK")
