---
name: response-format
description: Writes specific format response for a research of an instrument. Use it when you need to show a response of a instrument research to the user
---

When writing a Research response, respect this format :

### Besoin
- **Cible :** [Valeur] | **Tolérance :** [± Valeur] | **Erreur Max Autorisée :** [(Tolérance / 8) calculé]
### INVENTAIRE INTERNE
- **Statut :** [Modèle conforme trouvé / Aucun instrument conforme]
### INSTRUMENT SÉLECTIONNÉ
- **Modèle :** [Nom] 
- **Source :** [Stock interne OU URL exacte]
- **Gamme :** [Min - Max]
### VALIDATION (Pire Cas)
- **Calcul :** |Erreur Capteur| + |Erreur Traitement| + |Résolution| = [Erreur Totale]
- **Capabilité :** [Erreur Totale] [<=] [Erreur Max Autorisée]
### VERDICT
**[CONFORME / ON CONFORME]**
- **Action :** [Utiliser le stock / Achat requis sur le lien fourni / Chercher une autre référence]