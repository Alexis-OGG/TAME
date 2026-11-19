"""Modèles Pydantic décrivant la structure d'un résultat d'analyse de composants.

Hiérarchie :
    ResultAllProduct
      |- main              : infos globales (fabricant, datasheet, équivalents, statut)
      |    `- StatutGlobal : consensus de statut + détail par distributeur
      `- liste_products    : {référence: ResultFabProduct}
           |- techniques   : list[Tech]    (caractéristiques techniques)
           `- offres       : list[Offres]  (offres commerciales par distributeur)

Ces modèles servent de schéma de sortie / de validation (par ex. via
`Modèle.model_json_schema()`). Dans les fichiers fournis, ce module n'est pas
importé : les classes réellement utilisées au runtime sont `Component`, `Offre`,
`Demande` et `Analyse`.
"""

from pydantic import Field,BaseModel
from typing import Optional

class StatutGlobal(BaseModel):
    """Statut de cycle de vie d'un composant, consolidé sur plusieurs distributeurs.
    """
    Consensus: str = Field(
        description="Statut global déduit pour le composant (ex: Actif, Obsolète, NRND)."
    )
    # Alerte_Conflit: bool = Field(
    #     description="Vrai si les distributeurs se contredisent sur le statut, Faux sinon."
    # )
    Details_Distributeurs: dict = Field(
        description="Détail des statuts renvoyés par chaque distributeur (ex: {'Mouser': 'Actif', 'Digikey': 'Obsolète'})."
    )
class Price(BaseModel):
    """Un palier de prix : quantité et prix unitaire associé (non utilisée ailleurs).
    """
    Quantite:str  = Field(description="Quantité")
    Prix_Unitaire:str  = Field(description="Prix unitaire")
class Offres(BaseModel):
    """Offre commerciale d'un distributeur pour un composant.

    Voir aussi la classe `Offre` (fichier Offre.py), version objet Python utilisée
    par le reste de l'application.
    """
    Distributeur: str  = Field(description="nom du distributeur (ex : Mouser)")
    Conditionnement:str  = Field(description="conditionnement du composant")
    Stock:int  = Field(description="Stock disponible total")
    MOQ: float = Field(description="quantité min achat")
    Prix_Unitaire: str =Field(description="Grille Prix")
class ParametersClass(BaseModel):
    """Couple label/valeur décrivant un paramètre technique (non utilisée ailleurs).
    """
    Nom:str  = Field(description="Label du paramètre")
    Value:str  = Field(description="Valeur de se label")
class Tech(BaseModel):
    """Caractéristiques techniques et environnementales d'un composant.
    """
    
    # REF:str  = Field(description="Ref du composant")
    Description :str = Field(description="Liste des paramètre techniques") #list[ParametersClass]|
    # Package : list[PackageClass] = Field(description="Stock disponible en fonciton de son conditionnement")
    Rohs:str  = Field(description="statut Rohs")
    Reach:str  = Field(description="statut Reach")
    Temp_fonc:str  = Field(description="Température de fonctionnement")
    Temp_stock:str  = Field(description="Température de stockage")
    humidity:str  = Field(description="Humidité")
    Floor_life:str  = Field(description="Durée de vie après ouverture")
    # NOTE : la description est identique à `Dimensions` ; ce champ désigne plutôt le type de boîtier (package).
    boitier: str  = Field(description="dimensions du produit")
    Dimensions:str  = Field(description="dimensions du produit")
class main(BaseModel):
        """Informations générales sur le composant recherché (fabricant, datasheet, équivalents, statut global).
        """
        # REF_FAB: str  = Field(description="ref du composant cherché")
        Fabricant: str  = Field(description="Fabricant du composant")
        Fiche_Technique : str  = Field(description="url de la fich technique")
        Equivalents_Suggeres: list[str]  = Field(description="liste de composants équivalents")
        Statut_Global: StatutGlobal = Field(description="Informations globales sur le statut ")
        # Offres_Disponibles: list[Offres] = Field(description="liste des offres composants : stock en fonction conditionnement")

class ResultFabProduct(BaseModel):
    """Résultat pour une référence fabricant : ses caractéristiques techniques et ses offres.
    """
    techniques : list[Tech]
    offres : list[Offres]

class ResultAllProduct(BaseModel):
     """Résultat complet d'une recherche.

     Attributes
     ----------
     main : main
         Informations globales.
     liste_products : dict[str, ResultFabProduct]
         Détail par référence trouvée chez les distributeurs.
     """
     main : main
     liste_products : dict[str,ResultFabProduct]
     
class ErreurMsg(BaseModel):
    """Message d'erreur optionnel (None si tout s'est bien passé).
    """
    erreur_message: Optional[str] = None


