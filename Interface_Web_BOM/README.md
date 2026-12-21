# Interface Analyse BOM / Nomenclature / Composants

Application web interactive développée avec **Streamlit** permettant aux équipes achats, ingénieurs et chefs de projet d'auditer et d'analyser une nomenclature (**BOM**, <Expansion term="Bill of Materials">Liste complète des composants et quantités nécessaires pour fabriquer un produit.</Expansion>) de bout en bout.

L'interface centralise les données techniques et d'approvisionnement de chaque référence, signale les risques d'obsolescence ou de fin de vie, aide à identifier des alternatives et facilite le suivi ainsi que l'export des résultats.

## Description

L'analyse d'une nomenclature couvre à la fois les aspects **techniques** et **achats** pour chaque composant :

* **Informations techniques :** référence fabricant (<Expansion term="MPN">Référence exacte attribuée par le fabricant du composant.</Expansion>), fabricant, description, boîtier, dimensions, plage de température de fonctionnement, conformité réglementaire (ex. RoHS) et accès aux fiches techniques (*datasheets*).
* **Informations achats et disponibilité :** statut de cycle de vie (actif, <Expansion term="NRND">Composant non recommandé pour de nouvelles conceptions, encore disponible mais en fin de cycle.</Expansion>, obsolète), stocks disponibles, conditionnements (*packages*), quantités minimales de commande (<Expansion term="MOQ">Quantité minimale qu'un fournisseur accepte de vendre en une commande.</Expansion>) et grilles tarifaires par palier.
* **Recherche d'équivalents pour composants NRND et/ou obsolètes :** un module intégré permet de rechercher des alternatives sur les références à risque selon deux approches :
  * **Recherche paramétrique :** filtrage selon les caractéristiques techniques et les critères de conformité/disponibilité.
  * **Conseils et substitutions distributeurs :** récupération des équivalents ou substituts proposés par les distributeurs.
* **Archivage et export :** chaque analyse peut être conservée/archivée pour suivi et exportée au format **Excel** afin d'être partagée ou exploitée hors de l'interface.
* **Sources distributeurs :** les données sont consolidées à partir de **DigiKey**, **Mouser**, **Farnell**, **Element14**, **Newark**, et **Future Electronics** selon les connecteurs/sources activés dans l'application.

## Configuration des clés API

Les clés API permettent de **communiquer** avec les distributeurs en direct pour accéder à leurs **bases de données**. Chaque Entité qui utilise cette interface doit renseigner ses propres clés API. Pour une question de **Sécurité**, aucune clé n'est fournie ni stockée dans le dépôt.

<!-- ### Option A : Directement dans l'interface Streamlit
1. Lancez l'application.
2. Ouvrez la section **Paramètres / Clés API** (ex. dans la barre latérale ou l'onglet dédié).
3. Saisissez vos clés (ex. DigiKey, Mouser, Farnell) puis validez. *(Selon le comportement de l'app, précisez si elles restent en session mémoire ou sont enregistrées localement.)* -->

### Via un fichier local (`.env`)
Créez un fichier à la racine du projet (non suivi par Git) :

```toml
# .env
#API Distributeurs
DIGIKEY_CLIENT_ID = "votre_client_id"
DIGIKEY_CLIENT_SECRET = "votre_client_secret"
MOUSER_API_KEY = "votre_cle_mouser"
ELEMENT14_API_KEY = "votre_cle_element 14" # Farnell, Newark, Element14
FUTURE_ELECTRONICS_KEY = "votre_cle_future_electronics"

#API IA Cloud
GEMINI_API_KEY="votre_cle_gemini"
GROQ_API_KEY= "votre_cle_groq"
OPENAI_API_KEY="votre_cle_openai"
ANTHROPIC_API_KEY="votre_cle_claude"
GITHUB_COPILOT_ENABLED = "true" # Si vous utilisez Github Copilot
```
Si vous utilisez Github Copilot, vous devez vous identifier (une seule fois) avant le lancement de l'interface avec la commande suivante : 
```bash
.\.venv\Scripts\python.exe -c "from litellm.llms.github_copilot.authenticator import Authenticator; auth = Authenticator(); tok = auth.get_access_token(); print('TOKEN OK:', bool(tok))"
```
## Getting Started

### Prérequis

* Si installation via un conteneur **Docker**, Installer **Docker Desktop** (ou Docker Engine sous Linux) -> lien de téléchargement : https://docs.docker.com/engine/install/ | Vérifier que le démon Docker est démarré avec la commande :
    ```bash
    docker --version
    ```
* **Ollama** : Permet de lancer des IA localement  -> Lien de téléchargement : https://ollama.com/download OU commande de téléchargement :
    
    Windows : 
    ```bash
    irm https://ollama.com/install.ps1 | iex
    ```
    macOS/Linux
    ```bash
    curl -fsSL https://ollama.com/install.sh | sh
    ```
    Vérifier que Ollama est bien installé :
     ```bash
    ollama -v
    ```
    Installation du model IA local (4GB) :
    ```bash
    ollama run qwen3.5:4b
    ```
### Installation et Lancement de l'Interface dans un environnement via "uv"

#### a) Installer **uv** 
* macOS et Linux 
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```
* Windows (PowerShell)
```bash
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
* Alternative via pip :
```bash
pip install uv
```
Redémarrage de l'invité de commandes nécessaire pour continuer les prochaines étapes
#### b) Création de l'environnement
```bash
uv venv
.venv\Scripts\activate
```

#### c) Installer les dépendances
```bash
uv pip install -r requirements.txt
```

#### d) Lancement 
```bash
uv run python -m streamlit run src/__init__.py --server.headless true
```
#### e) Désinstallation

Supprimer l'environnement virtuel du projet (et optionnellement le cache uv) :
- macOS et Linux :
```bash
rm -rf .venv
uv cache clean
```
* Windows (PowerShell) :

```bash
Remove-Item -Recurse -Force .venv
uv cache clean
```

Désinstaller uv (si vous n'en avez plus besoin) :

* Si installé via pip :
```bash
pip uninstall uv
```
* Si installé via le script (curl / PowerShell) : supprimez les exécutables uv et uvx ainsi que les dossiers de données/cache associés (par exemple ~/.local/bin/uv et ~/.local/bin/uvx sous macOS/Linux, ou %LocalAppData%\uv sous Windows), et retirez la ligne d'ajout au PATH de votre profil shell (.bashrc, .zshrc, etc.) si nécessaire. Sur Windows, cela donne :
```bash
Remove-Item "$HOME\.local\bin\uv.exe", "$HOME\.local\bin\uvx.exe", "$HOME\.local\bin\uvw.exe"
```

Si la commande suivante vous affiche une erreur, alors uv est désinstallé :
```bash
Get-Command uv
```
### Installation et Lancement de l'Interface dans un environnement via Docker

#### a) Construire l'image
* Depuis la racine du projet (où se trouvent le Dockerfile et requirements.txt) :
```bash
docker build -t interface-bom .
```
#### b) Lancement
```bash
docker run -d --name interface-bom -p 8501:8501 --env-file .env interface-bom
```
* L'interface est accessible sur http://localhost:8501. Libre à vous d'utiliser un autre port, mais nil faudra modifier la commande (voir "Aides").

#### c) Désinstallation (nettoyage conteneur, image et volumes)
* Arrêter et supprimer le conteneur, puis supprimer l'image :

```bash
docker stop interface-bom
docker rm interface-bom
docker rmi interface-bom
```

## Aides

Problèmes fréquents et solutions rapides :

* **Le port `8501` est déjà utilisé :** lancez Streamlit sur un autre port :
    ```bash
    uv run python -m streamlit run src/__init__.py --server.port 8502
    ```
    (Ou sous Docker : -p **8502**:8501)

* La commande `uv` n'est pas reconnue après installation : fermez et rouvrez votre terminal pour recharger la variable d'environnement PATH, ou exécutez `source ~/.bashrc` / `source ~/.zshrc` sous macOS/Linux.
## Auteurs

AUGER Alexis : alexis.auger@tame-care.com | [@Github](https://github.com/Alexis-OGG)

## Version History

Version : 1.0 (date : 21/12/26) 
