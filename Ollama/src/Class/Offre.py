"""Module Offre - une offre commerciale d'un distributeur pour un composant.
"""

class Offre:
    """Offre commerciale (un conditionnement chez un distributeur).

    Attributes
    ----------
    Distributeur : str
        Nom du distributeur (Mouser, DigiKey, Farnell, Future Electronics...).
    Conditionnement : str
        Type de conditionnement (bobine, tube, coupe...).
    Stock : int
        Quantité disponible.
    MOQ : float
        Quantité minimale de commande.
    Prix_Unitaire : str | list
        Grille tarifaire. Dans le code actuel (Component/Demande), c'est une chaîne
        déjà formatée du type "0.12 € (< 100) 0.10 € (< 1000)" ou "N/A".

    Notes
    -----
    `Prix_Unitaire:list=[]` est un défaut mutable et son annotation (list) ne
    correspond pas à l'usage réel (str).
    """
    def __init__(self,Distributeur:str="N/A",Conditionnement:str="N/A",Stock:int=0,MOQ:float=1,Prix_Unitaire:list=[]):
        self.Distributeur=Distributeur
        self.Conditionnement=Conditionnement
        self.Stock=Stock
        self.MOQ=MOQ
        self.Prix_Unitaire=Prix_Unitaire

    def __str__(self):
        return(f"""
            == Offres ==
            Distributeur : {self.Distributeur}
            Conditionnement : {self.Conditionnement}
            Stock : {self.Stock}
            MOQ : {self.MOQ}
            Prix_Unitaire : {self.Prix_Unitaire}
            """   )