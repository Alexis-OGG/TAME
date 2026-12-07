import logging
import re
import streamlit as st

RESET = "\033[0m"

COLORS = {
    "DEBUG": "\033[90m",      # gris
    "INFO": "\033[36m",       # cyan
    "WARNING": "\033[33m",    # jaune
    "ERROR": "\033[31m",      # rouge
    "CRITICAL": "\033[1;41m", # fond rouge
}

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

MAX_LEN = 160
TAG_RE = re.compile(
    r"\[(" + "|".join(INLINE_COLORS.keys()) + r")\](.*?)\[/\1\]",
    re.DOTALL,
)


def colorize_inline(text: str) -> str:
    return TAG_RE.sub(
        lambda m: f"{INLINE_COLORS[m.group(1)]}{m.group(2)}{RESET}",
        text,
    )


class CleanFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        msg = " ".join(msg.split())  # une seule ligne
        if len(msg) > MAX_LEN:
            # Évite de couper au milieu d'une balise fermante partielle
            msg = msg[:MAX_LEN].rstrip() + " …"
        record.msg = msg
        record.args = ()
        return True


class ColorFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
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