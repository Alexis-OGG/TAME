---
name: validate-pptx-final-quality
description: Contrôle qualité final obligatoire d'une présentation PowerPoint générée à partir de PresentationData. Vérifie les images, la mise en forme des textes, les chevauchements, les placeholders, ainsi que la structure complète du Gantt avec années, mois, semaines ISO, lots et sous-tâches différenciés. À exécuter après la génération du PPTX et avant sa livraison au collaborateur.
---

# Validation finale d'une présentation PowerPoint

## Objectif

Contrôler le fichier `.pptx` final avant livraison afin de garantir que :

- les images attendues sont réellement intégrées et visibles ;
- les images ne masquent pas les textes, logos, titres ou pieds de page ;
- les textes sont lisibles, correctement hiérarchisés et contenus dans leurs zones ;
- aucun texte, tableau, pictogramme ou visuel ne se chevauche involontairement ;
- aucun texte d'exemple ou placeholder non alimenté ne reste visible ;
- le Gantt contient les années, les mois, les semaines ISO, les lots et les sous-tâches ;
- les lots et les sous-tâches sont visuellement différenciés ;
- le fichier reste ouvrable et entièrement éditable dans PowerPoint.

Ce contrôle est obligatoire. Ne pas livrer le PowerPoint si un contrôle critique échoue.

## Entrées requises

- `PPTX_PATH` : chemin du PowerPoint final à contrôler.
- `JSON_PATH` : chemin de l'instance JSON validée de `PresentationData` utilisée pour générer la présentation.
- `TEMPLATE_PATH` : chemin de `DEV_Template.pptx`.
- Les images attendues, lorsqu'elles sont référencées dans le JSON.
- Le dossier des scripts du skill `slides`, notamment :
  - `container_tools/render_slides.py` ;
  - `container_tools/slides_test.py` ;
  - `container_tools/create_montage.py`.

## Sorties attendues

Produire un rapport de contrôle structuré contenant :

- `PASS` : contrôle réussi ;
- `WARNING` : anomalie non bloquante nécessitant une revue humaine ;
- `FAIL` : anomalie bloquante interdisant la livraison ;
- le numéro de la diapositive concernée ;
- l'objet concerné ;
- la correction à appliquer.

Le résultat global doit être l'un des statuts suivants :

- `VALIDÉ POUR REVUE COLLABORATEUR` ;
- `NON LIVRABLE, CORRECTIONS REQUISES`.

La présentation reste soumise à une révision obligatoire par le collaborateur avant envoi au client.

# Procédure obligatoire

## 1. Contrôle d'intégrité du fichier

Exécuter :

```bash
artifact-validator "$PPTX_PATH"
```

Critères :

- le résultat doit être `valid` ou `repaired` ;
- aucune erreur de package ne doit subsister ;
- aucune relation vers une image, un layout, un master ou un thème ne doit être cassée ;
- le fichier réparé doit être celui utilisé pour tous les contrôles suivants.

Classer en `FAIL` si le résultat est `invalid`, `indeterminate` ou si une erreur reste présente.

## 2. Rendu visuel de toutes les diapositives

Exécuter :

```bash
python /home/oai/skills/slides/container_tools/render_slides.py "$PPTX_PATH"
python /home/oai/skills/slides/container_tools/create_montage.py \
  --input_dir "${PPTX_PATH%.pptx}" \
  --output_file montage_final.png \
  --label_mode filename
```

Inspecter chaque diapositive rendue, pas uniquement le montage général.

Vérifier :

- toutes les diapositives sont rendues ;
- aucun visuel n'est vide, blanc, noir, corrompu ou remplacé par une croix ;
- aucun élément n'a disparu à cause de l'ordre des calques ;
- les images sont nettes et correctement recadrées ;
- les logos, pieds de page et numéros de diapositive sont visibles ;
- les images verticales ou latérales prévues à droite sont présentes sur les diapositives concernées ;
- les visuels de transition sont présents et visibles ;
- les petites vignettes, pictogrammes et icônes ne sont pas confondus avec les visuels principaux.

## 3. Contrôle technique des images

Inspecter le package OOXML du fichier `.pptx`.

Pour chaque diapositive contenant une image attendue :

- vérifier la présence d'un élément image dans la diapositive ou son layout ;
- vérifier que la relation image cible un fichier existant dans `ppt/media` ;
- vérifier que le fichier média a une taille strictement supérieure à zéro ;
- vérifier que le format est supporté par PowerPoint ;
- vérifier que la position et les dimensions restent dans la surface de la diapositive ;
- vérifier que l'image n'est pas entièrement recouverte par une forme opaque ;
- vérifier que le placeholder image a été alimenté ou remplacé conformément au layout ;
- vérifier que le chemin de l'image n'est jamais affiché comme texte.

### Comparaison avec les données attendues

Comparer les images du PowerPoint avec :

- `logo_client` ;
- les visuels explicitement prévus par les layouts ;
- les visuels latéraux ajoutés au contenu métier.

Ne pas considérer les icônes des données d'entrée ou des livrables comme des images principales de lot.

Classer en `FAIL` si :

- une image principale attendue est absente ;
- une image est cassée ou invisible ;
- une image masque une information métier ;
- une image dépasse de la diapositive ;
- une image principale a été remplacée uniquement par une petite icône.

## 4. Contrôle des textes et de la mise en forme

Exécuter :

```bash
python /home/oai/skills/slides/container_tools/slides_test.py "$PPTX_PATH"
```

Le contrôle doit réussir sans débordement.

Pour chaque zone de texte, vérifier :

- aucun texte ne dépasse de sa forme ;
- aucun texte n'est tronqué ;
- aucun texte ne sort de la diapositive ;
- aucun texte ne chevauche une image, un tableau, une autre zone de texte, un logo ou le pied de page ;
- les marges internes restent suffisantes ;
- le texte est lisible dans le rendu final ;
- les tailles de police sont cohérentes entre éléments de même niveau ;
- les titres, sous-titres, intertitres et listes sont visuellement différenciés ;
- les listes conservent une indentation et un espacement cohérents ;
- les montants, durées, semaines et unités utilisent un format homogène ;
- les champs à compléter restent rouges et en gras ;
- les libellés métier du template sont remplacés dans leurs objets d'origine.

Rechercher notamment les textes résiduels suivants :

```text
Votre besoin
Votre avancement
Votre projet
Cliquez pour modifier
Modifiez le style
[COMPLETER]
[À COMPLETER]
```

Une balise volontairement conservée pour la révision humaine est autorisée uniquement si elle est rouge, en gras et clairement identifiable.

Classer en `FAIL` si :

- un texte est illisible, tronqué ou masqué ;
- deux contenus métier se chevauchent ;
- un texte d'exemple non volontaire reste visible ;
- une zone de texte a été ajoutée par-dessus un placeholder prévu pour la même donnée.

## 5. Contrôle des données d'entrée et des livrables

Pour chaque lot du JSON :

- vérifier la présence du titre `DONNÉES D'ENTRÉE` ;
- vérifier que toutes les données d'entrée du JSON sont affichées une seule fois ;
- vérifier la présence du titre `LIVRABLES` ;
- vérifier que tous les livrables du JSON sont affichés une seule fois ;
- vérifier que chaque donnée d'entrée dispose du composant ou pictogramme prévu ;
- vérifier que chaque livrable dispose du composant ou pictogramme prévu ;
- vérifier que les icônes utilisent un style cohérent sans remplacer le visuel principal de la diapositive ;
- vérifier que le texte associé à une icône reste aligné et lisible.

Classer en `FAIL` si une donnée d'entrée ou un livrable est absent, dupliqué ou associé au mauvais lot.

## 6. Contrôle du Gantt

Le Gantt doit être contrôlé par comparaison directe avec le JSON validé.

### 6.1 Échelle temporelle

Vérifier la présence et la lisibilité des trois niveaux suivants :

1. année ;
2. mois ;
3. semaine ISO.

Vérifier que :

- chaque année couverte par le planning est affichée ;
- les mois sont affichés dans l'ordre chronologique ;
- les semaines respectent la numérotation ISO ;
- le passage de décembre à janvier met à jour l'année et le numéro de semaine ;
- les colonnes temporelles sont alignées avec les barres d'activité ;
- les en-têtes année, mois et semaine sont visuellement différenciés ;
- aucun mois ou numéro de semaine n'est tronqué.

### 6.2 Lots

Pour chaque élément de `lots_list.lots`, vérifier :

- le nom du lot ;
- la présence d'une ligne de lot ou d'un regroupement de lot ;
- le début selon `debut` ;
- la durée selon `duree` ;
- la présence des jalons définis dans `jalon` ;
- la cohérence de la couleur ou du style de la barre ;
- l'ordre des lots conformément au JSON.

### 6.3 Sous-tâches

Pour chaque élément de `sous_tache`, vérifier :

- le nom de la sous-tâche ;
- le rattachement visuel au bon lot ;
- le début selon `sous_tache.debut` ;
- la durée selon `sous_tache.duree` ;
- la couleur selon `sous_tache.couleur` ;
- la présence des jalons selon `sous_tache.jalon` ;
- l'absence de sous-tâche orpheline ;
- l'absence de duplication.

### 6.4 Différenciation visuelle obligatoire

Les lots et les sous-tâches doivent être différenciés par au moins deux des moyens suivants :

- indentation du libellé ;
- taille ou graisse de police ;
- couleur de fond de ligne ;
- hauteur de ligne ;
- couleur, épaisseur ou style de barre ;
- préfixe de lot, par exemple `L1`, `L2` ;
- groupe ou séparateur visuel.

Une simple succession de lignes identiques n'est pas suffisante.

### 6.5 Cohérence calculée

Pour chaque lot et sous-tâche :

```text
fin = debut + duree
```

Vérifier que :

- la barre commence dans la colonne correspondant au début ;
- la longueur de la barre correspond à la durée ;
- la barre ne dépasse pas la plage temporelle affichée ;
- les jalons sont placés à la bonne date ;
- les sous-tâches sont placées dans la période pertinente du lot parent ou sont signalées pour revue si le JSON prévoit volontairement un dépassement.

Classer en `FAIL` si :

- une année, un mois ou les semaines ISO sont absents ;
- un lot du JSON est absent ;
- une sous-tâche du JSON est absente ;
- les lots et sous-tâches ne sont pas différenciés ;
- une barre est positionnée sur une mauvaise période ;
- un jalon est manquant ou mal positionné.

## 7. Contrôle des layouts et placeholders

Pour chaque diapositive :

- vérifier qu'elle reste liée à un layout de `DEV_Template.pptx` ;
- vérifier que le master et le thème du template sont conservés ;
- vérifier que les placeholders utiles n'ont pas été supprimés ;
- vérifier que les images ont remplacé les placeholders image lorsque cela est requis ;
- vérifier qu'aucun objet équivalent n'a été ajouté par-dessus un placeholder existant ;
- vérifier que les titres, logos, pieds de page et numéros de diapositive restent cohérents.

Classer en `FAIL` si une diapositive utilise un layout générique de remplacement ou si un placeholder métier est masqué par un objet ajouté.

## 8. Contrôle final des chevauchements

Détecter et examiner :

- les formes dont les rectangles englobants se croisent ;
- les textes placés sur une image sans contraste suffisant ;
- les titres dupliqués ;
- les images superposées ;
- les tableaux recouverts ;
- les éléments du Gantt recouvrant les en-têtes ou le pied de page ;
- les éléments entièrement ou partiellement hors de la diapositive.

Les superpositions prévues par le design, par exemple un texte sur un bandeau ou une barre dans une cellule du Gantt, sont autorisées. Toute autre superposition doit être corrigée.

## 9. Nouvelle validation après correction

Après chaque correction matérielle :

1. enregistrer un nouveau fichier `.pptx` ;
2. relancer le contrôle d'intégrité ;
3. relancer le rendu de toutes les diapositives ;
4. relancer le contrôle des débordements ;
5. réexaminer les diapositives modifiées ;
6. vérifier que la correction n'a pas créé une régression sur une autre diapositive.

Ne jamais livrer une version qui n'a pas passé la séquence complète après la dernière modification.

# Format du rapport

Utiliser le format suivant :

```markdown
# Rapport de validation PPTX

## Résultat global
VALIDÉ POUR REVUE COLLABORATEUR

## Intégrité
- PASS : package PowerPoint valide.

## Images
- PASS : images principales présentes et visibles.
- PASS : visuels latéraux présents sur les diapositives attendues.
- WARNING : diapositive 8, recadrage à revoir manuellement.

## Textes
- PASS : aucun débordement détecté.
- PASS : aucun texte d'exemple résiduel.

## Gantt
- PASS : années présentes.
- PASS : mois présents et ordonnés.
- PASS : semaines ISO présentes.
- PASS : tous les lots du JSON sont présents.
- PASS : toutes les sous-tâches du JSON sont présentes.
- PASS : lots et sous-tâches visuellement différenciés.

## Points à faire réviser par le collaborateur
- Champs commerciaux marqués À COMPLÉTER.
```

# Règle de décision finale

Attribuer `NON LIVRABLE, CORRECTIONS REQUISES` si au moins un des éléments suivants est constaté :

- erreur d'intégrité PowerPoint ;
- image principale absente ou invisible ;
- texte tronqué, illisible ou hors de sa zone ;
- chevauchement involontaire ;
- placeholder ou texte d'exemple visible ;
- année, mois ou semaines ISO absents du Gantt ;
- lot ou sous-tâche absent du Gantt ;
- lots et sous-tâches non différenciés ;
- barre ou jalon positionné de manière incohérente avec le JSON ;
- objet hors de la surface de la diapositive.

Attribuer `VALIDÉ POUR REVUE COLLABORATEUR` uniquement lorsque :

- aucune erreur bloquante ne subsiste ;
- les avertissements restants sont explicitement listés ;
- le PowerPoint final contrôlé est exactement le fichier livré ;
- la révision obligatoire par le collaborateur est rappelée.
