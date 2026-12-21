import json
import pandas as pd
import numpy as np
from src.Class.Demande import Demande
from src.core.API_Distrib import get_digikey_token
FILE_PATH_ORIGIN = "src/Macro/BT.json"
FILE_PATH_CHANGED = "src/Macro/BT_c_V3.json"
def create_BT_json():
    Base_technique = pd.read_excel(io="src/Macro/BT_Consult.xlsx",sheet_name="BT")

    # Base_technique.fillna("", inplace=True)
    Base_technique_json = {}
    for index,ligne in enumerate(Base_technique.iterrows()):
        if index==0:continue
        print(ligne)
        Base_technique_json[index] = {
            "REF_FAB":ligne[1]["REF_FAB"],
            "FAB": ligne[1]["FAB"] if ligne[1]["FAB"]!=np.nan else None ,
            "Status" : ligne[1]["ACTIF"],
        }
    
    with open(file=FILE_PATH_ORIGIN,mode="w") as file:
        string_text = json.dumps(Base_technique_json,indent=4)
        file.write(string_text)

def load_and_analyse():
    with open(file=FILE_PATH_CHANGED,mode='r') as file:
        data: dict = json.load(file)

    nb_restants = len(data)
    
    for cle in list(data.keys()):
        element = data[cle]

        #Composant déjà traité
        if element.get("Checked",False)==True:
            nb_restants-=1
            continue

        #Filtrage composants -> On ne prend pas en compte TRONICO et NON ACTIF (76 composants)
        if isinstance(element, dict) and (element.get("FAB") == "TRONICO" or element.get("Status") == "NON ACTIF" ) :
            element["Checked"] = True
            nb_restants-=1
            continue

        demande_comp = Demande(mpn=f"{element["REF_FAB"]} {element["FAB"]}")
        response = demande_comp.analyse_mpn(token_digykey=get_digikey_token(),Actif=False,Rohs=False,Type_Research=False)
        print(f"MPN {element["REF_FAB"]} {element["FAB"]} -> {response}")
        if response["Status"] == "Success" and 'Conexion API échouée (Erreur : 429)'!= response["content"].get("DigiKey",""):
            if demande_comp.global_status !="Actif":
                element["New_Status"] = demande_comp.global_status
            element["Checked"] = True
            nb_restants-=1
        else :
            element["Checked"] = False
        with open(file=FILE_PATH_CHANGED,mode="w") as file:
            string_text = json.dumps(data,indent=4)
            file.write(string_text)
    print("Nombre restant -> ",nb_restants)        
    
    # with open(file=FILE_PATH_CHANGED,mode="w") as file:
    #     string_text = json.dumps(data,indent=4)
    #     file.write(string_text)
if __name__ == '__main__' :
    load_and_analyse()