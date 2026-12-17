---
name: tame-care-devis-pptx
description: Génère une proposition technique et financière TAME-CARE en PowerPoint à partir d'un JSON de devis et d'un PowerPoint de référence. Reproduit rigoureusement la charte du modèle, adapte le contenu au nouveau client et au nouveau projet, crée des visuels cohérents, garantit un lot par diapositive, reprend les annexes contractuelles en identifiant en rouge les champs à modifier, et contrôle la lisibilité ainsi que les proportions des images.
---

# Génération d'une proposition technique et financière TAME-CARE

## 1. Objectif du skill

Utiliser ce skill lorsqu'un utilisateur fournit :

- un JSON contenant les données d'un devis ou d'une proposition technique et financière ;
- un PowerPoint de référence servant de modèle graphique ;
- éventuellement le JSON ayant servi à générer le PowerPoint de référence.

Le résultat attendu est un nouveau fichier `.pptx` :

- fidèle à la charte et à la structure du modèle ;
- entièrement adapté au client et au projet du nouveau JSON ;
- visuellement propre, professionnel et directement exploitable ;
- sans information, logo, image, nom ou contenu technique provenant par erreur du projet de référence ;
- avec un lot complet par diapositive ;
- avec les annexes du modèle conservées et les champs à adapter clairement signalés en rouge.

## 2. Entrées attendues

### Entrées obligatoires

1. **JSON du nouveau devis**
   - Exemple : `devis_rack_balayage_v2.json`
   - Le JSON constitue la source de vérité pour le contenu du projet.

2. **PowerPoint de référence**
   - Exemple : `DEV-26-000970_01 - Iconeus.pptx`
   - Le PowerPoint constitue la source de vérité pour la charte, la structure, les styles, les espacements et les annexes.

### Entrée recommandée

3. **JSON de référence**
   - Exemple : `DEV-26-000970_01_Iconeus_PresentationData.json`
   - Utiliser ce fichier pour comprendre la correspondance entre les propriétés JSON et les diapositives du modèle.

### Priorité des sources

En cas de contradiction :

1. le nouveau JSON prévaut pour les informations projet, client, lots, coûts et délais ;
2. le PowerPoint de référence prévaut pour la charte et l'organisation visuelle ;
3. le JSON de référence aide uniquement à comprendre le mapping.

Ne jamais inventer une information manquante. Utiliser un marqueur rouge explicite tel que `À COMPLÉTER`, `À VALIDER` ou `À ADAPTER`.

## 3. Outils et méthode d'implémentation

- Utiliser **PptxGenJS** pour générer le PowerPoint.
- Utiliser les helpers du skill `slides`, notamment :
  - `imageSizingCrop` ;
  - `imageSizingContain` ;
  - `autoFontSize` ;
  - `warnIfSlideHasOverlaps` ;
  - `warnIfSlideElementsOutOfBounds`.
- Utiliser le modèle fourni comme référence visuelle, mais recréer les diapositives éditables avec PptxGenJS autant que possible.
- Ne pas utiliser une capture complète d'une diapositive comme fond pour les diapositives projet, sauf pour les annexes contractuelles qui doivent être reprises à l'identique.
- Pour les annexes, il est acceptable d'utiliser le rendu raster de la diapositive originale comme fond si la structure juridique doit rester strictement identique.

## 4. Analyse obligatoire avant génération

### 4.1 Analyser le PowerPoint de référence

Avant de coder :

1. rendre toutes les diapositives du modèle en PNG ;
2. créer une vue en mosaïque ;
3. identifier les familles de diapositives :
   - couverture ;
   - présentation de TAME-CARE ;
   - séparateurs de sections ;
   - besoin client ;
   - hypothèses ;
   - vue globale de la proposition ;
   - fiches lots ;
   - synthèse financière ;
   - séparateur des annexes ;
   - annexes contractuelles ;
4. relever :
   - format de page ;
   - couleurs principales ;
   - polices ;
   - tailles de titres ;
   - marges ;
   - styles de tableaux ;
   - emplacement du numéro de page ;
   - pied de page et confidentialité ;
   - forme des bandeaux, cartes et séparateurs ;
   - utilisation des images.

### 4.2 Analyser les JSON

Comparer le JSON de référence et le nouveau JSON pour déterminer :

- le mapping des champs ;
- les sections répétées ;
- le nombre de lots ;
- les données d'entrée ;
- les livrables ;
- les coûts ;
- les facturations ;
- les dates ou semaines ;
- les hypothèses ;
- le besoin et le rôle de TAME-CARE.

### 4.3 Vérifier les données chiffrées

Calculer et contrôler :

- somme des coûts des lots ;
- somme des facturations ;
- durée globale du projet ;
- cohérence entre les fiches lots et la synthèse financière.

Ne pas modifier les valeurs du JSON. Si une incohérence existe, conserver les valeurs sources et ajouter une alerte rouge discrète `À VALIDER`.

## 5. Règles de construction du deck

## 5.1 Couverture

La couverture doit contenir :

- TAME-CARE ;
- `PROPOSITION TECHNIQUE & FINANCIÈRE` ;
- identifiant projet ;
- date ;
- nom du client ;
- nom du projet.

Le visuel doit concerner le nouveau projet. Ne jamais reprendre un produit identifiable, un logo ou un marquage du client du modèle.

## 5.2 Présentation de TAME-CARE

Les diapositives corporate génériques peuvent être conservées seulement si elles ne contiennent aucune information propre au client ou au projet de référence.

Si une diapositive corporate contient un visuel marqué ou un élément spécifique au projet de référence, recréer la diapositive ou remplacer l'élément concerné.

## 5.3 Besoin client

Créer une diapositive structurée avec :

- `Votre avancement` ;
- `Votre besoin` ;
- `Rôle TAME-CARE`.

Le texte doit provenir exclusivement du nouveau JSON.

## 5.4 Hypothèses

Créer une diapositive par catégorie d'hypothèses.

Règles :

- titre de catégorie clairement visible ;
- sous-sections en bleu ;
- texte courant d'au moins 9 pt ;
- largeur de colonne suffisante ;
- espacement vertical régulier ;
- aucune liste coupée ;
- aucune information omise silencieusement.

Si le contenu ne tient pas, réduire modérément les espacements puis la police, sans descendre sous 9 pt. En dernier recours seulement, créer une seconde diapositive d'hypothèses.

## 5.5 Vue globale de la proposition

Afficher :

- phase ou prototype ;
- liste ordonnée de tous les lots ;
- numéro de lot ;
- responsabilités documentaires si présentes dans le modèle ;
- périmètre chiffré.

Toute la liste doit tenir sur une seule diapositive avec une hiérarchie claire.

## 5.6 Fiches lots : règle impérative

**Un lot doit toujours tenir sur une seule diapositive.**

Chaque diapositive lot doit inclure :

- numéro du lot ;
- nom complet du lot ;
- durée ;
- montant ;
- objectif ;
- activités principales ;
- hors périmètre ;
- données d'entrée ;
- livrables.

### Mise en page recommandée

- bandeau supérieur pleine largeur avec le numéro et le nom du lot ;
- durée et montant alignés à droite dans le bandeau ;
- colonne gauche d'environ 48 % : objectif, activités, hors périmètre ;
- colonne droite d'environ 48 % : données d'entrée et livrables ;
- séparateur vertical léger entre les colonnes ;
- objectif dans une carte bleu très clair ;
- hors périmètre dans une carte orange très clair ;
- données d'entrée dans des cartes avec bord bleu ;
- livrables dans des cartes avec bord orange.

### Seuils visuels

- titre du lot : 15 à 18 pt ;
- intertitres : 12 à 14 pt ;
- texte principal : 10 à 12 pt ;
- hors périmètre : minimum 8,5 pt ;
- ne pas laisser de grande zone vide si le contenu est court ;
- ne jamais réduire tout le contenu à une taille illisible pour le faire tenir.

### Gestion d'un lot dense

Dans cet ordre :

1. raccourcir uniquement les formulations redondantes sans supprimer le sens ;
2. réduire les espacements ;
3. augmenter légèrement la largeur de la colonne la plus dense ;
4. utiliser `autoFontSize` avec une taille minimale explicite ;
5. ne jamais fractionner le lot sur deux diapositives.

## 5.7 Synthèse financière

Si le tableau complet est trop dense, le répartir sur deux diapositives :

- lots 1 à 4 ;
- lots 5 à 7 avec le total général.

Une synthèse peut occuper une seule diapositive uniquement si le texte reste lisible.

Afficher au minimum :

- lot ;
- données d'entrée ;
- activités ;
- livrables ;
- délai ;
- prix ;
- total général.

Ne pas dupliquer deux colonnes financières identiques sans nécessité explicite.

## 5.8 Annexes

### Principe

Reprendre les annexes importantes du PowerPoint de référence :

- propriété intellectuelle ;
- conditions générales de l'étude ;
- conditions générales de vente ;
- autres annexes contractuelles présentes dans le modèle.

Les annexes doivent rester visuellement fidèles au modèle.

### Champs à modifier

Ne pas remplacer automatiquement les éléments juridiquement sensibles en supposant leur valeur.

Identifier clairement en rouge :

- nom du client ;
- nom de la société ou du fournisseur ;
- domaine de l'offre ;
- références projet ou commande ;
- conditions de licence ;
- transfert des résultats ;
- durée de non-sollicitation ;
- indemnité de non-sollicitation ;
- durée de validité ;
- dates ;
- conditions de règlement ;
- modalités de garantie ;
- conditions commerciales spécifiques ;
- juridiction, droit applicable ou coordonnées contractuelles ;
- toute donnée héritée du projet de référence.

Utiliser :

- texte rouge `À MODIFIER`, `À ADAPTER` ou `À VALIDER` ;
- encadré rouge transparent autour de la zone correspondante ;
- aucune correction juridique non explicitement fournie par l'utilisateur.

Ne jamais présenter une annexe adaptée automatiquement comme juridiquement finalisée.

## 6. Règles relatives aux images

## 6.1 Pertinence

Toutes les images doivent correspondre au nouveau projet.

Interdictions :

- logo ou nom du client du modèle ;
- produit identifiable du projet de référence ;
- texte incrusté correspondant à un autre projet ;
- visuel médical sans rapport avec le nouveau besoin ;
- image décorative générique qui contredit le contexte technique.

## 6.2 Images latérales verticales

Les images placées dans une colonne verticale à droite ne doivent jamais être étirées.

Méthode obligatoire :

1. déterminer le ratio exact de la zone cible ;
2. recadrer l'image au ratio cible ;
3. conserver ses proportions ;
4. utiliser `imageSizingCrop`, ou générer au préalable une version portrait déjà recadrée ;
5. ne jamais utiliser directement `w` et `h` avec un ratio différent de l'image source ;
6. contrôler visuellement le rendu final.

Pour une colonne de `2,88 × 7,5 pouces`, le ratio cible est environ `0,384`.

Si l'image source est en paysage :

- effectuer un recadrage central ou orienté vers le sujet ;
- exporter une version portrait ;
- utiliser ensuite la version portrait sans déformation.

## 6.3 Images de section et couverture

- utiliser un recadrage avec conservation du ratio ;
- garder le sujet visible ;
- appliquer les voiles bleu/orange du modèle ;
- éviter que les titres recouvrent le sujet principal ;
- ne pas réutiliser la même image majeure sur toutes les sections si plusieurs visuels sont disponibles.

## 6.4 Images générées

Pour les visuels générés par IA :

- demander explicitement : aucun logo, aucun texte, aucun nombre, aucune marque ;
- décrire un rack électronique modulaire, des cartes, de la connectique ou un environnement d'essai cohérent avec le projet ;
- demander une composition adaptée à la destination : paysage pour les séparateurs, portrait ou recadrable verticalement pour les colonnes latérales ;
- ajouter dans les notes :

```text
[Sources]
- Visual on this slide was generated with Microsoft Copilot.
```

## 7. Contrôles anti-contamination du modèle

Avant livraison, rechercher dans le fichier final :

- le nom du client de référence ;
- le nom du projet de référence ;
- l'identifiant du projet de référence ;
- les marques visibles dans les images ;
- les chemins ou noms de fichiers du modèle ;
- les anciens montants, délais et lots.

Toute occurrence doit être supprimée, sauf dans une annexe contractuelle volontairement conservée et entourée en rouge avec un marqueur `À MODIFIER`.

Faire également une inspection visuelle des images, car une marque peut être présente dans une image sans apparaître dans le texte XML du PowerPoint.

## 8. Validation obligatoire

Avant de livrer :

1. générer le `.pptx` ;
2. exécuter `artifact-validator` ;
3. rendre toutes les diapositives en PNG ;
4. créer une mosaïque ;
5. examiner chaque diapositive ;
6. exécuter `slides_test.py` ;
7. corriger tous les dépassements et chevauchements involontaires ;
8. régénérer et répéter les contrôles après toute correction importante.

### Checklist visuelle

Vérifier systématiquement :

- [ ] aucune image déformée ;
- [ ] aucune image latérale écrasée ;
- [ ] aucun texte trop petit ;
- [ ] un seul lot par diapositive ;
- [ ] tous les lots présents ;
- [ ] toutes les données d'entrée présentes ;
- [ ] tous les livrables présents ;
- [ ] montants et délais cohérents ;
- [ ] synthèse lisible ;
- [ ] annexes présentes ;
- [ ] champs contractuels à modifier visibles en rouge ;
- [ ] aucune référence visuelle ou textuelle résiduelle au projet modèle ;
- [ ] numéros de page et confidentialité cohérents ;
- [ ] notes de sources présentes pour les visuels générés.

## 9. Nommage du fichier final

Utiliser un nom explicite :

```text
DEV-<Projet>_Proposition_Technique_Financiere.pptx
```

Si plusieurs itérations sont produites, utiliser temporairement `_V2`, `_V3`, etc., mais ne livrer que la version finale demandée.

## 10. Comportement attendu de l'agent

- Ne pas demander de confirmation entre les étapes.
- Réaliser directement le PowerPoint à partir des fichiers disponibles.
- Ne pas livrer une simple ébauche si les annexes et la synthèse sont attendues.
- Ne pas indiquer que le document est juridiquement validé.
- Mentionner brièvement les champs restant à compléter ou à faire valider.
- Livrer uniquement le fichier final, accompagné d'un résumé concis des éléments créés.

## 11. Critères de réussite

Le travail est réussi si :

1. le deck semble appartenir à la même famille graphique que le modèle ;
2. toutes les informations projet proviennent du nouveau JSON ;
3. aucune contamination du projet de référence n'est visible ;
4. chaque lot tient sur une diapositive et reste lisible ;
5. les images respectent leur ratio ;
6. les annexes sont conservées et les champs à modifier sont marqués en rouge ;
7. le PowerPoint est exploitable directement dans Microsoft PowerPoint.
