"""Configuration de la journalisation avec couleurs ANSI.

Contenu :
    * `colorize_inline`  : convertit les balises [couleur]texte[/couleur] en codes ANSI ;
    * `CleanFilter`      : filtre mettant le message sur une seule ligne et tronqué à `MAX_LEN` caractères ;
    * `ColorFormatter`   : formatteur colorant le niveau, le nom du logger et les balises du message ;
    * `setup_logging`    : configure une seule fois le logger racine pour l'application.

Balises disponibles : gris, rouge, vert, jaune, bleu, magenta, cyan, gras.
"""

import logging
import re
import streamlit as st

RESET = "\033[0m"

# Codes ANSI par niveau de journalisation.
COLORS = {
    "DEBUG": "\033[90m",      # gris
    "INFO": "\033[36m",       # cyan
    "WARNING": "\033[33m",    # jaune
    "ERROR": "\033[31m",      # rouge
    "CRITICAL": "\033[1;41m", # fond rouge
}

# Balises inline [couleur]texte[/couleur] utilisables dans les messages.
INLINE_COLORS = {
    "gris": "\033[90m",
    "rouge": "\033[31m",
    "vert": "\033[32m",
    "jaune": "\033[33m",
    "bleu": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
    "gras": "\033[1m",
}

# Longueur maximale d'un message (CleanFilter) et motif d'une balise inline.
MAX_LEN = 160
TAG_RE = re.compile(
    r"\[(" + "|".join(INLINE_COLORS.keys()) + r")\](.*?)\[/\1\]",
    re.DOTALL,
)


def colorize_inline(text: str) -> str:
    """Remplace les balises [couleur]texte[/couleur] par les codes ANSI correspondants.

    Parameters
    ----------
    text : str
        Texte pouvant contenir des balises (ex. "[vert]OK[/vert]").

    Returns
    -------
    str
        Texte avec codes de couleur ANSI (chaque zone colorée est refermée par RESET).
    """
    return TAG_RE.sub(
        lambda m: f"{INLINE_COLORS[m.group(1)]}{m.group(2)}{RESET}",
        text,
    )


class CleanFilter(logging.Filter):
    """Filtre de journalisation : message sur une seule ligne, tronqué à `MAX_LEN` caractères."""
    def filter(self, record: logging.LogRecord) -> bool:
        """Normalise le message de l'enregistrement.

        Les espaces et retours à la ligne sont condensés ; un message plus long que
        `MAX_LEN` est tronqué et terminé par " …". Le message final est stocké dans
        `record.msg` (`record.args` est vidé).

        Parameters
        ----------
        record : logging.LogRecord
            Enregistrement à normaliser.

        Returns
        -------
        bool
            Toujours True (l'enregistrement est conservé).
        """
        msg = record.getMessage()
        msg = " ".join(msg.split())  # une seule ligne
        if len(msg) > MAX_LEN:
            # Troncature du message à MAX_LEN caractères
            msg = msg[:MAX_LEN].rstrip() + " …"
        record.msg = msg
        record.args = ()
        return True


class ColorFormatter(logging.Formatter):
    """Formatteur ajoutant les champs `lvl` et `src` colorés et interprétant les balises inline.

    Champs disponibles dans le format : `lvl` (niveau sur 4 caractères, coloré) et
    `src` (nom du logger, en gris).
    """
    def format(self, record: logging.LogRecord) -> str:
        """Formate un enregistrement avec couleurs.

        Ajoute les champs `lvl` et `src`, convertit les balises inline du message, referme
        une couleur restée ouverte, puis restaure l'enregistrement d'origine après le
        formatage afin de ne pas affecter les autres handlers.

        Parameters
        ----------
        record : logging.LogRecord
            Enregistrement à formater.

        Returns
        -------
        str
            Ligne de log formatée.
        """
        level_color = COLORS.get(record.levelname, "")
        original_lvl = getattr(record, "lvl", None)
        original_src = getattr(record, "src", None)
        original_msg = record.msg

        record.lvl = f"{level_color}{record.levelname[:4]:<4}{RESET}"
        record.src = f"\033[90m{record.name}{RESET}"

        if isinstance(record.msg, str):
            record.msg = colorize_inline(record.msg)
            # Si une troncature a laissé une couleur ouverte sans RESET, on referme proprement
            if RESET not in record.msg and any(code in record.msg for code in INLINE_COLORS.values()):
                record.msg += RESET

        try:
            return super().format(record)
        finally:
            record.msg = original_msg
            if original_lvl is not None:
                record.lvl = original_lvl
            else:
                delattr(record, "lvl")
            if original_src is not None:
                record.src = original_src
            else:
                delattr(record, "src")


@st.cache_resource
def setup_logging(level=logging.INFO):
    """Configure le logger racine (une seule fois par processus Streamlit).

    Installe un `StreamHandler` avec `ColorFormatter` (format
    "HH:MM:SS NIVE logger │ message"), aligne le niveau des loggers LiteLLM
    ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy") sur celui du logger racine avec
    propagation vers celui-ci, puis journalise "Nouvelle session". Si le logger racine
    possède déjà un handler, la fonction ne fait rien. Le décorateur
    `st.cache_resource` garantit une seule exécution.

    Parameters
    ----------
    level : int, optional
        Niveau de journalisation du logger racine (`logging.INFO` par défaut).
    """
    handler = logging.StreamHandler()
    # handler.addFilter(CleanFilter())
    handler.setFormatter(
        ColorFormatter("%(asctime)s %(lvl)s %(src)s │ %(message)s", datefmt="%H:%M:%S")
    )
    
    root = logging.getLogger()
    if root.handlers:
        return
    root.handlers.clear()
    root.setLevel(level)
    root.addHandler(handler)

    for nom in ["LiteLLM", "LiteLLM Router", "LiteLLM Proxy"]:
        lg = logging.getLogger(nom)
        lg.handlers.clear()
        lg.setLevel(level)
        lg.propagate = True

    logging.getLogger(__name__).info(
        "========== [gras]Nouvelle session[/gras] =========="
    )