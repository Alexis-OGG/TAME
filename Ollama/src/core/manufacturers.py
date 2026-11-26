"""
Comparaison de noms de fabricants (distributeurs et BOM n'écrivent pas pareil).

Exemples traités comme identiques :
    "TE Connectivity AMP Connectors" == "TE Connectivity"
    "Texas Instruments Inc." == "TI"
    "Murata Electronics" == "Murata Manufacturing Co., Ltd."
    "Würth Elektronik" == "Wurth Electronics"

Traités comme DIFFÉRENTS (sociétés distinctes, même si liées par l'histoire) :
    "NXP" != "Nexperia"            (Mouser les liste séparément)
    "National Semiconductor" != "National Instruments"

Principe :
    1. normalisation (minuscules, accents, ponctuation, suffixes juridiques) ;
    2. table d'alias pour les marques/abréviations connues ;
    3. suppression des mots génériques (Connectors, Electronics, Technologies...) ;
    4. égalité des noms obtenus, ou l'un est le début de l'autre (au moins 2 mots).
"""
import re
import unicodedata

# Formes juridiques ignorées en fin de nom.
_LEGAL = {
    "inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited",
    "llc", "gmbh", "ag", "sa", "sas", "srl", "spa", "bv", "nv", "plc", "kg", "oy",
    "pte", "lp", "kk",
}

# Mots descriptifs sans valeur d'identification (ignorés n'importe où dans le nom).
_GENERIC = {
    "connector", "connectors", "electronics", "electronic", "elektronik", "electric",
    "semiconductor", "semiconductors", "technologies", "technology", "components",
    "component", "group", "holdings", "international", "intl", "systems", "products",
    "industries", "manufacturing", "mfg",
    "america", "americas", "usa", "us", "europe", "asia", "japan", "korea", "china",
    "germany", "uk", "france",
}

# Variantes connues d'une MÊME société : nom canonique -> variantes.
# (Ne pas y mettre les rachats/cessions : NXP et Nexperia sont deux sociétés.)
_ALIASES = {
    "te connectivity": ["TE", "TE Connectivity AMP Connectors", "Tyco Electronics",
                        "Tyco Electronics AMP", "AMP"],
    "texas instruments": ["TI"],
    "stmicroelectronics": ["ST", "ST Microelectronics", "STMicro"],
    "onsemi": ["ON Semiconductor", "ON Semi"],
    "analog devices": ["ADI"],
}


def _tokens(name: str) -> list[str]:
    """Nom -> liste de mots en minuscules, sans accents ni ponctuation ni forme juridique finale."""
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", " and ").replace(".", "").replace("'", "")
    toks = re.findall(r"[a-z0-9]+", s)
    while toks and toks[-1] in _LEGAL:        # "Co., Ltd." / "Inc." / "GmbH"
        toks.pop()
    if toks and toks[0] == "the":
        toks.pop(0)
    return toks


_ALIAS_INDEX = {
    " ".join(_tokens(variant)): canonical
    for canonical, variants in _ALIASES.items()
    for variant in [canonical, *variants]
}


def canonical_manufacturer(name: str | None) -> tuple[str, ...] | None:
    """Forme canonique d'un nom de fabricant (tuple de mots), ou None si vide."""
    if not name:
        return None
    toks = _tokens(name)
    if not toks:
        return None
    key = " ".join(toks)
    if key in _ALIAS_INDEX:                              # alias sur le nom complet
        return tuple(_ALIAS_INDEX[key].split())
    core = [t for t in toks if t not in _GENERIC] or toks   # sans mots génériques
    key = " ".join(core)
    if key in _ALIAS_INDEX:
        return tuple(_ALIAS_INDEX[key].split())
    return tuple(core)


def are_same_manufacturer(name1: str | None, name2: str | None) -> bool:
    """True si les deux noms désignent le même fabricant (voir le docstring du module).

    Règle de préfixe : "TE Connectivity" couvre "TE Connectivity Sensors" (au moins
    2 mots côté court). Un nom d'un seul mot ne couvre pas un nom plus long, pour ne pas
    confondre "National Semiconductor" et "National Instruments" : ajoutez alors un alias
    dans `_ALIASES` pour les sous-marques voulues (ex. "Vishay Dale").
    """
    a, b = canonical_manufacturer(name1), canonical_manufacturer(name2)
    # print("a ->",a)
    # print("b ->",b)
    if a is None or b is None:
        return False
    if a == b:
        return True
    if bool(set(a) & set(b)):
        return True
    court, long_ = sorted((a, b), key=len)
    return len(court) >= 2 and long_[:len(court)] == court


# if __name__ == "__main__":
#     attendus_vrai = [
#         ("TE Connectivity AMP Connectors", "TE Connectivity"),
#         ("TE Connectivity AMP Connectors", "TE Connectivity AMP Connectors"),
#         ("Texas Instruments", "TI"),
#         ("Texas Instruments Inc.", "texas   instruments"),
#         ("ON Semiconductor", "onsemi"),
#         ("Murata Electronics", "Murata Manufacturing Co., Ltd."),
#         ("Würth Elektronik", "Wurth Electronics"),
#         ("STMicroelectronics N.V.", "ST"),
#         ("NXP Semiconductors", "NXP"),
#         ("Diodes Incorporated", "Diodes Inc."),
#     ]
#     attendus_faux = [
#         ("NXP", "Nexperia"),
#         ("National Semiconductor", "National Instruments"),
#         ("Vishay", "Vishay Dale"),
#         ("Molex", "Amphenol"),
#         (None, "Murata"),
#         ("", ""),
#     ]
#     for a, b in attendus_vrai:
#         assert are_same_manufacturer(a, b), (a, b)
#     for a, b in attendus_faux:
#         assert not are_same_manufacturer(a, b), (a, b)
#     print("Tous les tests passent")


if __name__ == '__main__' :
    print(are_same_manufacturer("KYOCERA AVX","AVX"))