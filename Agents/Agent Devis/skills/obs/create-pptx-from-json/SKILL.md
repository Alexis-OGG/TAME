---
name: create-pptx-from-json
description: >
  Génère une présentation PowerPoint à partir d'une instance JSON validée de
  PresentationData. Utilise obligatoirement DEV_Template.pptx comme fichier de
  départ et conserve ses slide masters, slide layouts, thèmes, placeholders et
  relations OOXML. Le contenu doit être injecté directement dans les
  placeholders ou formes métier existants, sans recréer d'éléments par-dessus.
  À utiliser uniquement après validation explicite du JSON par le collaborateur.
---

# Objectif

Créer une présentation PowerPoint à partir d'une instance JSON validée de
`PresentationData`.

La présentation doit respecter :

- l'ordre des diapositives défini dans ce skill ;
- les layouts de `DEV_Template.pptx` ;
- les placeholders et formes métier du template ;
- le contenu du JSON validé ;
- la charte graphique du template ;
- les règles spécifiques du planning et des annexes.

Le résultat doit utiliser réellement les layouts et placeholders du template.
Une simple ressemblance visuelle n'est pas suffisante.

# Conditions préalables

Avant toute génération, vérifier la présence de :

- l'instance JSON validée de `PresentationData` ;
- `DEV_Template.pptx` ;

La génération ne doit commencer qu'après validation explicite du JSON par le
collaborateur.

# Utilisation obligatoire du template

`DEV_Template.pptx` doit être utilisé comme fichier de départ.

Il est interdit de :

- créer une présentation vierge ;
- recréer uniquement l'apparence du template ;
- créer un master ou un layout de remplacement ;
- remplacer un layout métier par un layout générique ;
- convertir le template ou ses layouts en images de fond ;
- supprimer les relations entre slides, layouts et masters ;
- remplacer un placeholder par une forme ordinaire ;
- redessiner les éléments permanents du template ;
- ajouter un objet par-dessus un placeholder prévu pour la même donnée ;
- masquer un texte d'exemple avec une nouvelle forme.

Chaque slide doit rester réellement liée au layout obligatoire provenant de
`DEV_Template.pptx`.

# Règle absolue sur les placeholders

Le contenu doit être injecté directement dans la zone existante.

Ordre de recherche de la zone cible :

1. nom exact de la forme ;
2. nom normalisé ;
3. index `idx` ;
4. type de placeholder ;
5. texte d'exemple ;
6. position et dimensions ;
7. fonction métier déduite du layout.

Un élément existant dans le layout peut être :

- un placeholder PowerPoint natif ;
- une forme métier nommée ;
- une forme contenant un texte d'exemple ;
- un groupe de formes constituant un composant métier.

Ces éléments doivent être modifiés ou dupliqués selon les règles du présent
skill. Ils ne doivent pas être recouverts.

# Création exceptionnelle d'objets

Un nouvel objet peut être créé uniquement si :

1. aucun placeholder ou composant métier ne peut recevoir la donnée ;
2. la donnée est dynamique, par exemple une ligne de tableau ou une cellule de
   Gantt ;
3. le layout contient une zone prévue pour ce contenu dynamique.

Tout nouvel objet doit :

- rester dans la zone dynamique ;
- reprendre le style du template ;
- ne recouvrir aucun placeholder ou élément permanent ;
- respecter les marges de la slide ;
- rester entièrement éditable.

En l'absence de zone dynamique identifiable, arrêter la génération avec une
erreur explicite plutôt que placer arbitrairement l'objet.

# Interdiction des superpositions

Avant d'ajouter un objet, vérifier son intersection avec :

- les placeholders ;
- les formes héritées du layout ;
- les formes métier ;
- les titres ;
- les images ;
- les logos ;
- les pieds de page ;
- les numéros de slide ;
- les objets déjà ajoutés.

Une superposition n'est autorisée que si elle est prévue par le layout, par
exemple à l'intérieur d'une zone dynamique de tableau ou de Gantt.

Il est interdit de :

- créer deux titres au même emplacement ;
- placer une zone de texte sur un placeholder ;
- placer une image sur un placeholder image sans remplacer son contenu ;
- créer un tableau par-dessus un placeholder de tableau ;
- laisser un texte d'exemple derrière le contenu définitif.

# Gestion des textes d'exemple

Les textes d'exemple doivent être remplacés dans leur objet d'origine.

Exemples à contrôler :

- `Votre besoin` ;
- `Votre avancement` ;
- `Votre projet` ;
- `[COMPLETER]` ;
- tout intitulé générique du template.

Il est interdit de les masquer, les recouvrir ou les déplacer hors de la slide.

Après génération, aucun texte d'exemple involontaire ne doit rester visible.

# Logique de construction

Pour chaque slide :

1. sélectionner le layout obligatoire ;
2. créer une slide réellement liée à ce layout ;
3. inventorier ses placeholders et formes métier ;
4. associer chaque donnée JSON à une zone existante ;
5. remplacer le contenu d'exemple dans cette zone ;
6. ajuster le texte à l'intérieur de la zone ;
7. créer uniquement les objets dynamiques nécessaires ;
8. contrôler les superpositions et débordements ;
9. vérifier que la slide reste liée au bon layout.

Ne pas changer l'ordre des sections sans instruction explicite du
collaborateur.

# Mapping obligatoire des layouts

- Page de garde : `1_Introduction`
- Introduction TAME 1 : `2_Introduction`
- Introduction TAME 2 : `3_Introduction`
- Introduction TAME 3 : `4_Introduction`
- Transition de section : `Transition`
- Besoin client : `Besoin`
- Données d'entrée : `Entrees`
- Hypothèses : `1_Hypotheses`
- Sommaire des lots : `Sommaire_lots`
- Détail d'un lot : `Lot`
- Synthèse financière : `Synthese_finance`
- Planning : `Planning`
- Proposition commerciale : `Prop_int`
- Conditions de vente : `Cond_vente`
- CGV page 1 : `1_CGDV`
- CGV page 2 : `2_CGDV`

Aucun de ces layouts ne doit être remplacé par un layout vide, générique ou
nouvellement créé.

# Introduction

## Page de garde

Layout : `1_Introduction`

Injecter dans les zones existantes :

- `titre_presentation` dans le titre ;
- `nom_projet` dans le nom de projet ;
- `DEV-{id_projet}-{Annee}` dans l'identification ;

## Présentation TAME

Ajouter systématiquement les layouts :

- `2_Introduction` ;
- `3_Introduction` ;
- `4_Introduction`.

Conserver leur contenu permanent sans ajouter d'éléments métier.

# Besoin client

## Transition

Layout : `Transition`

Remplacer le placholder existant par :

`BESOIN CLIENT`

Ne pas ajouter une nouvelle zone de texte par-dessus.

## Besoin

Layout : `Besoin`

Injecter dans les zones existantes :

- `Besoin.Avancement` dans la zone d'avancement ;
- `Besoin.Besoin` dans la zone du besoin ;
- `Besoin.Role_TAME` dans la zone du rôle de TAME-Care ;
- le titre et le nom du projet uniquement dans leurs zones dédiées.

Pour ajuster le texte :

1. conserver la taille du template ;
2. réduire progressivement la taille de police ;
3. réduire légèrement les espacements ;
4. utiliser l'ajustement automatique ;
5. signaler une erreur si le contenu ne tient pas.

## Données d'entrée

Layout : `Entrees`

Injecter `donnees_entree` dans la zone existante.

Si plusieurs données sont présentes, les afficher dans une liste au sein du
même placeholder.

Ne pas ajouter de commentaire absent du JSON. Supprimer les tirets de listes inutiles.

# Hypothèses

Layout : `1_Hypotheses`

Créer une slide par élément de `hypotheses`.

Injecter :

- `Type_Hypothese` dans le titre ;
- `List_Hypotheses` dans la zone de contenu.

Conserver les retours à la ligne et la hiérarchie des paragraphes.

Ne pas créer une nouvelle carte blanche si une zone de contenu existe.

# Lots et travaux

## Transition

Layout : `Transition`

Remplacer le texte existant par :

`LOTS ET TRAVAUX`

## Sommaire des lots

Layout : `Sommaire_lots`

Afficher :

- le nom de l'entreprise ;
- le nom de chaque lot ;
- Regrouper les lots par phase

Réutiliser en priorité les cartes existantes du layout.

## Détail d'un lot

Layout : `Lot`

Créer une slide pour chaque élément de `lots_list.lots`.

Injecter :

- `nom` dans le titre ;
- `phase` dans la zone de phase ;
- `details_lot` dans la zone de détails ;
- `documents.Donnees_entree` dans la zone des entrées ;
- `documents.Livrables` dans la zone des livrables ;
- `duree` dans la zone de durée ;
- `cout` ou `facturation` dans la zone financière.

Pour les documents :

- remplacer leur texte ;
- dupliquer un composant existant si nécessaire ;
- conserver l'alignement et l'espacement du template.

Ne pas recréer les zones de titre, détails, documents, durée ou montant si
elles existent dans le layout.

# Synthèse financière

## Transition

Layout : `Transition`

Remplacer le texte existant par :

`SYNTHÈSE`

## Tableau

Layout : `Synthese_finance`

Utiliser le placeholder de tableau ou la zone de tableau existante.

Colonnes :

- `LOTS`
- `Durée (Semaines)`
- `Facturation` ou `Coût`

Pour chaque lot, afficher :

- `nom` ;
- `duree` ;
- la valeur financière sélectionnée.

Ajouter une ligne finale contenant les totaux calculés depuis le JSON.

Style :

- en-têtes en bleu principal ;
- totaux en orange ;
- bordures conformes au template ;
- texte aligné selon la zone existante.

Ne pas créer un second tableau sur le placeholder existant.

Ne pas ajouter de commentaire financier absent du JSON ou du template.

# Planning Gantt

Layout : `Planning`

Regrouper les lots par `phase` et créer une slide par phase.

Utiliser :

- `id_semaine_debut` pour la semaine initiale ;
- `debut` pour le décalage ;
- `duree` pour la durée ;
- `jalon` pour les jalons ;
- `sous_tache` pour les sous-tâches ;
- `couleur` pour les barres.

Afficher :

- les années ;
- les mois ;
- les semaines ISO ;
- les lots et sous-tâches ;
- les barres d'activité ;
- les jalons en losange.

Les éléments du Gantt peuvent être créés dynamiquement, mais uniquement dans la
zone prévue par le layout.

Les coordonnées doivent être calculées à partir des dimensions de cette zone,
et non à partir de positions arbitraires.

Aucun élément ne doit recouvrir le titre, les logos ou le pied de page.

# Annexes et juridique

## Transition

Layout : `Transition`

Remplacer le texte existant par :

`ANNEXES`

## Proposition commerciale

Layout : `Prop_int`

Injecter :

- le titre dans `Type_annexe` ou la forme équivalente ;
- le texte juridique dans `Detail_annexe` ou la forme équivalente.

La slide ne doit pas rester vide si du contenu standard est attendu.

## Conditions de vente

Layout : `Cond_vente`

Injecter le titre et le texte dans les zones existantes.

Ne pas ajouter de zones de texte par-dessus les placeholders.

## Éléments à compléter

Détecter les expressions telles que :

- `[COMPLETER]`
- `[À COMPLETER]`
- toute balise entre crochets signalant une action manuelle.

Appliquer dans la forme d'origine :

- couleur rouge `RGB(255, 0, 0)` ;
- texte en gras.

Ne pas créer une nouvelle zone rouge par-dessus.

## Conditions générales de vente

Ajouter systématiquement à la fin :

- `1_CGDV`
- `2_CGDV`

Conserver intégralement le contenu permanent de ces layouts.

# Design et palette

Police principale :

- `Poppins Light`

Couleurs :

- Bleu principal : `RGB(48, 84, 150)`
- Bleu Gantt : `#29529E`
- Bleu foncé : `#173B74`
- Bleu moyen : `#5377B9`
- Orange : `#F39A23`
- Orange alternatif : `RGB(244, 118, 55)`
- Texte standard : `#263447`
- Texte secondaire : `#697386`
- Gris : `#D9DEE7`
- Rouge d'alerte : `RGB(255, 0, 0)`

Pour les zones existantes, conserver en priorité le style défini dans le
template.

Ces valeurs servent principalement aux objets dynamiques.

