"""Module Offre : offre commerciale d'un distributeur pour un composant."""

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
        Grille tarifaire. Les classes `Component` et `Demande` y stockent une
        chaîne formatée du type "0.12 € (< 100) 0.10 € (< 1000)", ou "N/A".
    """
    def __init__(self,Distributeur:str="N/A",Conditionnement:str="N/A",Stock:int=0,status="Unknown",MOQ:float=1,Prix_Unitaire:list=[]):
        """Initialise une offre commerciale.

        Parameters
        ----------
        Distributeur : str, optional
            Nom du distributeur ("N/A" par défaut).
        Conditionnement : str, optional
            Type de conditionnement ("N/A" par défaut).
        Stock : int, optional
            Quantité disponible (0 par défaut).
        MOQ : float, optional
            Quantité minimale de commande (1 par défaut).
        Prix_Unitaire : str | list, optional
            Grille tarifaire (liste vide par défaut).
        """
        self.Distributeur=Distributeur
        self.Conditionnement=Conditionnement
        self.Stock=Stock
        self.MOQ=MOQ
        self.Prix_Unitaire=Prix_Unitaire
        self.status = status
    def __str__(self):
        """Représentation textuelle multiligne de l'offre.

        Returns
        -------
        str
            Distributeur, conditionnement, stock, MOQ et prix unitaire.
        """
        return(f"""
            == Offres ==
            status : {self.status}
            Distributeur : {self.Distributeur}
            Conditionnement : {self.Conditionnement}
            Stock : {self.Stock}
            MOQ : {self.MOQ}
            Prix_Unitaire : {self.Prix_Unitaire}
            """   )