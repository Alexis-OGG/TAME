"""Modèles Pydantic décrivant la structure d'un résultat d'analyse de composants.

Hiérarchie :
    ResultAllProduct
      |- main              : infos globales (fabricant, datasheet, équivalents, statut)
      |    `- StatutGlobal : consensus de statut + détail par distributeur
      `- liste_products    : {référence: ResultFabProduct}
           |- techniques   : list[Tech]    (caractéristiques techniques)
           `- offres       : list[Offres]  (offres commerciales par distributeur)

Ces modèles servent de schéma de sortie et de validation (par ex. via
`Modèle.model_json_schema()`).
"""

from pydantic import Field,BaseModel
from typing import Optional

class StatutGlobal(BaseModel):
    """Statut de cycle de vie d'un composant, consolidé sur plusieurs distributeurs.

    Attributes
    ----------
    Consensus : str
        Statut global retenu pour le composant (ex. Actif, Obsolète, NRND).
    Details_Distributeurs : dict
        Statut renvoyé par chaque distributeur
        (ex. {'Mouser': 'Actif', 'Digikey': 'Obsolète'}).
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
    """Palier de prix : quantité et prix unitaire associé.

    Attributes
    ----------
    Quantite : str
        Quantité du palier.
    Prix_Unitaire : str
        Prix unitaire applicable au palier.
    """
    Quantite:str  = Field(description="Quantité")
    Prix_Unitaire:str  = Field(description="Prix unitaire")
class Offres(BaseModel):
    """Offre commerciale d'un distributeur pour un composant.

    Version « schéma » de la classe `Offre` (fichier Offre.py), qui est la
    représentation objet manipulée par le reste de l'application.

    Attributes
    ----------
    Distributeur : str
        Nom du distributeur (ex. Mouser).
    Conditionnement : str
        Conditionnement du composant.
    Stock : int
        Stock total disponible.
    MOQ : float
        Quantité minimale d'achat.
    Prix_Unitaire : str
        Grille tarifaire.
    """
    Distributeur: str  = Field(description="nom du distributeur (ex : Mouser)")
    Conditionnement:str  = Field(description="conditionnement du composant")
    Stock:int  = Field(description="Stock disponible total")
    MOQ: float = Field(description="quantité min achat")
    Prix_Unitaire: str =Field(description="Grille Prix")
class ParametersClass(BaseModel):
    """Couple label/valeur décrivant un paramètre technique.

    Attributes
    ----------
    Nom : str
        Label du paramètre.
    Value : str
        Valeur du paramètre.
    """
    Nom:str  = Field(description="Label du paramètre")
    Value:str  = Field(description="Valeur de se label")
class Tech(BaseModel):
    """Caractéristiques techniques et environnementales d'un composant.

    Attributes
    ----------
    Description : str
        Paramètres techniques du composant.
    Rohs, Reach : str
        Statuts de conformité RoHS et REACH.
    Temp_fonc, Temp_stock : str
        Températures de fonctionnement et de stockage.
    humidity : str
        Humidité.
    Floor_life : str
        Durée de vie après ouverture du conditionnement.
    boitier : str
        Type de boîtier (package).
    Dimensions : str
        Dimensions du produit.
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
    # `boitier` : type de boîtier (package) du composant.
    boitier: str  = Field(description="dimensions du produit")
    Dimensions:str  = Field(description="dimensions du produit")
class main(BaseModel):
        """Informations générales sur le composant recherché.

        Attributes
        ----------
        Fabricant : str
            Fabricant du composant.
        Fiche_Technique : str
            URL de la fiche technique.
        Equivalents_Suggeres : list[str]
            Références de composants équivalents.
        Statut_Global : StatutGlobal
            Statut consolidé du composant.
        """
        # REF_FAB: str  = Field(description="ref du composant cherché")
        Fabricant: str  = Field(description="Fabricant du composant")
        Fiche_Technique : str  = Field(description="url de la fich technique")
        Equivalents_Suggeres: list[str]  = Field(description="liste de composants équivalents")
        Statut_Global: StatutGlobal = Field(description="Informations globales sur le statut ")
        # Offres_Disponibles: list[Offres] = Field(description="liste des offres composants : stock en fonction conditionnement")

class ResultFabProduct(BaseModel):
    """Résultat pour une référence fabricant : caractéristiques techniques et offres.

    Attributes
    ----------
    techniques : list[Tech]
        Caractéristiques techniques.
    offres : list[Offres]
        Offres commerciales par distributeur.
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
    """Message d'erreur optionnel (None si aucune erreur n'est survenue).

    Attributes
    ----------
    erreur_message : str | None
        Texte de l'erreur, ou None.
    """
    erreur_message: Optional[str] = None


