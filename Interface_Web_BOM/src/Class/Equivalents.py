"""Recherche d'équivalents extensible : générer -> dédoublonner -> vérifier -> classer.

Principe : séparer TROUVER des candidats (autant de "sources" que nécessaire,
branchées sans modifier le reste) de DÉCIDER s'ils sont équivalents (règles
déterministes sur les champs critiques). Les petites IA locales servent à
proposer des requêtes ou à extraire des champs ; la décision finale (comparaison
de valeurs, cycle de vie) est prise en Python.

    sources (distributeurs, DigiKey, série, paramétrique, LLM...)  -> candidats bruts
    dedupe()   : même pièce vue par plusieurs sources -> une seule entrée
    verify()   : compare chaque candidat à la pièce d'origine, champ par champ
    find_equivalents() : orchestre le tout et ne garde que les `n` meilleurs

Exemple d'intégration dans `Demande.find_and_analyse_equiv` : voir la fin du fichier.
"""
import logging
import re
from dataclasses import dataclass, field
from typing import Callable
from src.core.manufacturers import are_same_manufacturer


log = logging.getLogger(__name__)


# =====================================================================
# Données
# =====================================================================
@dataclass
class Candidate:
    """Équivalent possible, avec sa provenance et le résultat de la vérification.

    Attributes
    ----------
    mpn : str
        Référence fabricant du candidat.
    manufacturer : str | None
        Fabricant du candidat, s'il est connu.
    origin : str
        Source ayant proposé le candidat (ex. "Alternative Distributeur", "Série", "LLM").
    confidence : float
        Confiance a priori de la source (0 à 1).
    evidence : str
        Raison de la proposition (lien, champ série...).
    fields : dict
        Champs récupérés après analyse du candidat.
    level : str | None
        Résultat de la vérification : "compatible", "à valider" ou "rejeté".
    score : float | None
        Part des champs comparés qui concordent.
    diffs : list[str]
        Différences constatées par rapport à la pièce d'origine.
    """
    mpn: str
    manufacturer: str | None = None
    origin: str = ""                 # ex. "Alternative Distributeur", "Série", "LLM"
    confidence: float = 0.5          # confiance a priori de la source (0 à 1)
    evidence: str = ""               # pourquoi on le propose (lien, champ série...)
    fields: dict = field(default_factory=dict)   # champs récupérés après analyse
    level: str | None = None         # "compatible" | "à valider" | "rejeté"
    score: float | None = None       # part des champs comparés qui concordent
    diffs: list[str] = field(default_factory=list)


@dataclass
class SourceContext:
    """Contexte transmis à une source : la pièce d'origine et les paramètres d'appel.

    Attributes
    ----------
    mpn : str
        Référence fabricant de la pièce d'origine.
    manufacturer : str | None
        Fabricant de la pièce d'origine.
    spec : dict
        Champs de la pièce d'origine {champ: valeur}.
    extra : dict
        Paramètres complémentaires (token_digikey, Actif, Rohs, type_AI, ...).
    """
    mpn: str
    manufacturer: str | None = None
    spec: dict = field(default_factory=dict)    # champs de la pièce d'origine {champ: valeur}
    extra: dict = field(default_factory=dict)   # token_digikey, Actif, Rohs, type_AI, ...


# Une source reçoit un SourceContext et retourne une liste de candidats.
Source = Callable[[SourceContext], list[Candidate]]


def base_mpn(mpn: str) -> str:
    """Retourne le MPN sans suffixe de conditionnement, en majuscules.

    Le MPN est coupé au premier séparateur parmi ",", "#" et "/".

    Parameters
    ----------
    mpn : str
        Référence fabricant, éventuellement suivie d'un suffixe.

    Returns
    -------
    str
        MPN de base ; par exemple 'BAS116T,115' -> 'BAS116T'.
    """
    return re.split(r"[,#/]", mpn.strip())[0].upper()


# =====================================================================
# 1. Génération et dédoublonnage
# =====================================================================
def _meme_fabricant(a: str | None, b: str | None) -> bool:
    """Indique si deux fabricants peuvent être considérés comme identiques.

    Un fabricant inconnu d'un côté ne permet pas de les distinguer : ils sont alors
    considérés comme identiques.

    Parameters
    ----------
    a, b : str | None
        Noms de fabricants à comparer.

    Returns
    -------
    bool
        True si l'un des noms est absent ou si `are_same_manufacturer` les associe.
    """
    return not a or not b or are_same_manufacturer(a, b)


def dedupe(cands: list[Candidate], ctx: SourceContext) -> list[Candidate]:
    """Retire la pièce d'origine et fusionne les doublons (même MPN de base, même fabricant).

    Lorsqu'un candidat a déjà été vu, la confiance la plus élevée est conservée et
    les origines sont cumulées ("origine1 + origine2").

    Parameters
    ----------
    cands : list[Candidate]
        Candidats bruts, issus d'une ou plusieurs sources.
    ctx : SourceContext
        Contexte contenant la pièce d'origine à exclure.

    Returns
    -------
    list[Candidate]
        Candidats uniques, hors pièce d'origine.
    """
    uniques: list[Candidate] = []
    for c in cands:
        if not c.mpn:
            continue
        b = base_mpn(c.mpn)
        if b == base_mpn(ctx.mpn) and _meme_fabricant(c.manufacturer, ctx.manufacturer):
            continue                                   # c'est la pièce qu'on remplace
        twin = next((u for u in uniques
                     if base_mpn(u.mpn) == b and _meme_fabricant(u.manufacturer, c.manufacturer)), None)
        if twin:                                       # déjà vu : on cumule les preuves
            twin.confidence = max(twin.confidence, c.confidence)
            if c.origin and c.origin not in twin.origin:
                twin.origin = f"{twin.origin} + {c.origin}" if twin.origin else c.origin
        else:
            uniques.append(c)
    return uniques


def collect(sources: list[Source], ctx: SourceContext, wanted: int, oversample: int = 3,
            cancelled: Callable[[], bool] | None = None) -> list[Candidate]:
    """Interroge les sources dans l'ordre jusqu'à obtenir `wanted * oversample` candidats.

    Plus de candidats que demandé sont récupérés, une partie étant rejetée à la
    vérification. Une source en échec est ignorée afin de ne pas bloquer les autres.

    Parameters
    ----------
    sources : list[Source]
        Sources de candidats, interrogées dans l'ordre.
    ctx : SourceContext
        Contexte transmis à chaque source.
    wanted : int
        Nombre d'équivalents souhaités.
    oversample : int, optional
        Facteur de sur-échantillonnage (3 par défaut).
    cancelled : Callable[[], bool] | None, optional
        Callback d'annulation ; la collecte s'arrête si elle renvoie True.

    Returns
    -------
    list[Candidate]
        Candidats dédoublonnés.
    """
    found: list[Candidate] = []
    target = wanted * oversample
    for source in sources:
        if cancelled and cancelled():
            break
        try:
            new = source(ctx)
        except Exception as e:
            log.warning("Source %s en échec : %s", getattr(source, "__name__", source), e)
            continue
        found = dedupe(found + new, ctx)
        if len(found) >= target:
            break
    return found


# =====================================================================
# 2. Vérification par règles (déterministe, sans LLM)
# =====================================================================
@dataclass
class FieldRule:
    """Règle de comparaison d'un champ entre la pièce d'origine (a) et le candidat (b).

    Attributes
    ----------
    name : str
        Nom du champ comparé.
    kind : str
        Type de comparaison :
          "eq"   valeurs égales (numériques : à `tol` près, 0.05 = 5 %)
          "gte"  candidat >= origine (ex. tension max, courant max)
          "lte"  candidat <= origine (ex. résistance série, courant de fuite)
          "text" texte identique ou contenu dans l'autre (ex. boîtier, diélectrique)
    critical : bool
        Un champ critique non respecté fait rejeter le candidat ; un champ critique
        inconnu le laisse "à valider".
    tol : float
        Tolérance relative appliquée aux comparaisons numériques.
    """
    name: str
    kind: str = "eq"
    critical: bool = True
    tol: float = 0.0


_SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9}


def parse_value(v) -> float | None:
    """Convertit une valeur avec préfixe SI en nombre flottant.

    Exemples : '10 µF' -> 1e-5 ; '16 V' -> 16.0 ; 'X7R' -> None.
    Le préfixe SI suit le nombre (p, n, u, µ, m, k, M, G) ; la virgule décimale
    est acceptée. Les valeurs comparées étant celles d'un même champ, le même
    décodage s'applique des deux côtés.

    Parameters
    ----------
    v : Any
        Valeur à convertir (nombre, texte ou None).

    Returns
    -------
    float | None
        Valeur numérique, ou None si elle n'est pas décodable.
    """
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.match(r"^\s*[±+]?\s*(-?\d+(?:[.,]\d+)?)\s*([pnuµmkMG])?", str(v))
    if not m:
        return None
    return float(m.group(1).replace(",", ".")) * _SI.get(m.group(2), 1.0)


def _norm(s) -> str:
    """Normalise un texte pour comparaison : minuscules, caractères alphanumériques seuls.

    Parameters
    ----------
    s : Any
        Valeur à normaliser.

    Returns
    -------
    str
        Texte normalisé.
    """
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _compare(a, b, r: FieldRule) -> bool:
    """Compare deux valeurs selon une règle de champ.

    Les valeurs numériques sont comparées selon `r.kind` ("eq", "gte", "lte") et
    `r.tol` ; sinon la comparaison porte sur les textes normalisés (égalité ou
    inclusion).

    Parameters
    ----------
    a : Any
        Valeur de la pièce d'origine.
    b : Any
        Valeur du candidat.
    r : FieldRule
        Règle de comparaison.

    Returns
    -------
    bool
        True si le candidat respecte la règle.
    """
    fa, fb = parse_value(a), parse_value(b)
    if r.kind != "text" and fa is not None and fb is not None:
        if r.kind == "gte":
            return fb >= fa * (1 - r.tol)
        if r.kind == "lte":
            return fb <= fa * (1 + r.tol)
        return abs(fa - fb) <= abs(fa) * r.tol
    na, nb = _norm(a), _norm(b)
    return na in nb or nb in na


def verify(spec: dict, cand: dict, rules: list[FieldRule]) -> tuple[str, float, list[str]]:
    """Compare le candidat à la pièce d'origine champ par champ.

    Les champs absents de la pièce d'origine ne sont pas comparés. Un champ critique
    non respecté donne le niveau "rejeté" ; un champ critique inconnu chez le
    candidat, ou l'absence de champ comparable, donne "à valider".

    Parameters
    ----------
    spec : dict
        Champs de la pièce d'origine {champ: valeur}.
    cand : dict
        Champs du candidat {champ: valeur}.
    rules : list[FieldRule]
        Règles de comparaison.

    Returns
    -------
    tuple[str, float, list[str]]
        (niveau, score, différences) ; le niveau vaut "compatible", "à valider" ou
        "rejeté", et le score est la part des champs comparés qui concordent.
    """
    ok = total = 0
    diffs: list[str] = []
    rejete = a_valider = False
    for r in rules:
        a, b = spec.get(r.name), cand.get(r.name)
        if a in (None, ""):
            continue                                    # rien à comparer pour ce champ
        total += 1
        if b in (None, ""):
            diffs.append(f"{r.name} : inconnu chez le candidat (origine : {a})")
            a_valider = a_valider or r.critical
        elif _compare(a, b, r):
            ok += 1
        else:
            diffs.append(f"{r.name} : {b} au lieu de {a} ({r.kind})")
            rejete = rejete or r.critical
    score = ok / total if total else 0.0
    if rejete:
        return "rejeté", score, diffs
    if a_valider or total == 0:
        return "à valider", score, diffs
    return "compatible", score, diffs


# =====================================================================
# 3. Orchestration
# =====================================================================
_ORDRE = {"compatible": 0, "à valider": 1, "rejeté": 2}


def find_equivalents(sources: list[Source], ctx: SourceContext, rules: list[FieldRule],
                     fetch_fields: Callable[[Candidate], dict | None], n: int,
                     cancelled: Callable[[], bool] | None = None) -> dict:
    """Génère des candidats, les vérifie et retourne les `n` meilleurs.

    L'analyse d'un candidat (`fetch_fields`) est l'étape coûteuse : elle est
    effectuée d'abord pour les candidats les plus fiables et s'arrête dès que `n`
    candidats "compatible" sont trouvés. Les retenus sont triés par niveau, puis par
    score décroissant, puis par confiance décroissante.

    Parameters
    ----------
    sources : list[Source]
        Sources de candidats.
    ctx : SourceContext
        Pièce d'origine et paramètres d'appel.
    rules : list[FieldRule]
        Règles de comparaison des champs.
    fetch_fields : Callable[[Candidate], dict | None]
        Analyse un candidat (distributeurs + extraction par IA) et retourne ses champs
        {nom: valeur}, ou None si l'analyse échoue.
    n : int
        Nombre d'équivalents à retourner.
    cancelled : Callable[[], bool] | None, optional
        Callback d'annulation.

    Returns
    -------
    dict
        {"retenus": [Candidate], "rejetes": [Candidate]} ; les rejetés sont conservés
        pour l'audit.
    """
    cands = collect(sources, ctx, n, cancelled=cancelled)
    cands.sort(key=lambda c: -c.confidence)             # sources les plus fiables d'abord
    retenus: list[Candidate] = []
    rejetes: list[Candidate] = []
    for c in cands:
        if cancelled and cancelled():
            break
        fields = fetch_fields(c)
        if fields is None:
            c.level, c.score, c.diffs = "rejeté", 0.0, ["analyse impossible"]
            rejetes.append(c)
            continue
        c.fields = fields
        c.level, c.score, c.diffs = verify(ctx.spec, fields, rules)
        (rejetes if c.level == "rejeté" else retenus).append(c)
        if sum(1 for x in retenus if x.level == "compatible") >= n:
            break
    retenus.sort(key=lambda c: (_ORDRE[c.level], -(c.score or 0), -c.confidence))
    return {"retenus": retenus[:n], "rejetes": rejetes}


def make_llm_keyword_source(ask_llm: Callable[[str], list[str]],
                            search: Callable[[str], list[Candidate]],
                            max_queries: int = 3) -> Source:
    """Construit une source « petite IA locale » : le LLM propose des requêtes, Python fait le reste.

    Le LLM ne décide jamais de l'équivalence : il formule la recherche à partir des
    champs structurés de la pièce d'origine.

    Parameters
    ----------
    ask_llm : Callable[[str], list[str]]
        Prend un prompt et retourne une liste de requêtes courtes (sortie JSON
        contrainte par schéma).
    search : Callable[[str], list[Candidate]]
        Prend une requête et retourne des candidats (appel d'un distributeur, ex.
        `query_digikey` en mode mot-clé).
    max_queries : int, optional
        Nombre maximal de requêtes (3 par défaut).

    Returns
    -------
    Source
        Fonction source utilisable dans `collect` et `find_equivalents`.
    """
    def llm_keywords(ctx: SourceContext) -> list[Candidate]:
        """Source : demande au LLM des requêtes de recherche puis collecte les candidats.

        Les candidats reçoivent l'origine "LLM" (si aucune n'est définie) et une
        confiance plafonnée à 0.3 : cette source est vérifiée en dernier.

        Parameters
        ----------
        ctx : SourceContext
            Pièce d'origine (référence, fabricant et champs).

        Returns
        -------
        list[Candidate]
            Candidats issus des requêtes proposées par le LLM.
        """
        specs = "; ".join(f"{k}={v}" for k, v in ctx.spec.items() if v)
        prompt = (f"Component {ctx.mpn} ({ctx.manufacturer or 'unknown manufacturer'}). "
                  f"Key specs: {specs}. Write {max_queries} short distributor search queries "
                  f"to find a functionally equivalent part. One query per line, no explanation.")
        out: list[Candidate] = []
        for q in ask_llm(prompt)[:max_queries]:
            for c in search(q):
                c.origin = c.origin or "LLM"
                c.confidence = min(c.confidence, 0.3)   # source peu fiable : vérifiée en dernier
                out.append(c)
        return out
    return llm_keywords


# =====================================================================
# Test avec de fausses sources (sans réseau)
# =====================================================================
if __name__ == "__main__":
    spec = {"capacite": "10 µF", "tension": "16 V", "boitier": "0603", "dielectrique": "X7R"}
    ctx = SourceContext(mpn="ORIG-01", manufacturer="Murata", spec=spec)
    rules = [FieldRule("capacite", "eq", tol=0.05), FieldRule("tension", "gte"),
             FieldRule("boitier", "text"), FieldRule("dielectrique", "text")]

    def src_distrib(ctx):
        """Fausse source de test : candidat distributeur et pièce d'origine."""
        return [Candidate("C1", "Murata Electronics", "Alternative Distributeur", 0.9),
                Candidate("ORIG-01", "Murata", "Alternative Distributeur", 0.9)]   # = origine

    def src_serie(ctx):
        """Fausse source de test : doublon de C1 et deux candidats de la même série."""
        return [Candidate("C1,115", "murata", "Série", 0.7),                       # doublon de C1
                Candidate("C2", "Murata", "Série", 0.7), Candidate("C3", "TDK", "Série", 0.7)]

    def src_plante(ctx):
        """Fausse source de test : lève une exception (API indisponible)."""
        raise RuntimeError("API indisponible")

    llm = make_llm_keyword_source(lambda p: ["10uF 16V 0603 X7R"],
                                  lambda q: [Candidate("C4", "Samsung")])

    donnees = {
        "C1": {"capacite": "10 µF", "tension": "25 V", "boitier": "0603 (1608)", "dielectrique": "X7R"},
        "C2": {"capacite": "4.7 µF", "tension": "16 V", "boitier": "0603", "dielectrique": "X7R"},
        "C3": {"capacite": "10 µF", "tension": "16 V", "boitier": "0603"},          # diélectrique inconnu
        "C4": {"capacite": "10 µF", "tension": "10 V", "boitier": "0603", "dielectrique": "X5R"},
    }
    res = find_equivalents([src_distrib, src_plante, src_serie, llm], ctx, rules,
                           fetch_fields=lambda c: donnees.get(base_mpn(c.mpn)), n=3)

    for c in res["retenus"] + res["rejetes"]:
        print(f"{c.mpn:8} {c.level:10} score={c.score:.2f} origine={c.origin!r} diffs={c.diffs}")

    niveaux = {c.mpn: c.level for c in res["retenus"] + res["rejetes"]}
    assert niveaux == {"C1": "compatible", "C3": "à valider", "C2": "rejeté", "C4": "rejeté"}
    assert "ORIG-01" not in niveaux                                  # origine exclue
    assert [c.mpn for c in res["retenus"]][0] == "C1"                # meilleur en tête
    c1 = next(c for c in res["retenus"] if c.mpn == "C1")
    assert "Série" in c1.origin and "Distributeur" in c1.origin      # doublons fusionnés
    print("OK")


# =====================================================================
# Intégration dans Demande.find_and_analyse_equiv (exemple)
# =====================================================================
#   def src_distributeurs(ctx):             # équivalents déjà trouvés par analyse_mpn
#       return [Candidate(d.mpn_demande, None, origin, 0.9) for d, origin in self.equivalent]
#
#   def src_digikey_sub(ctx):               # substitutions DigiKey
#       r = query_digikey_sub(self.productNumber or self.mpn_demande, ctx.extra["token"])
#       return [Candidate(m, None, "Alternative Digikey", 0.8) for m in r.get("content", [])] \
#              if r["Status"] == "Success" else []
#
#   def src_description(ctx):               # branche « Recherche Paramétrique »
#       ...
#
#   def fetch_fields(c):                    # analyse + extraction (Component.fill_champs_category)
#       d = Demande(c.mpn); r = d.analyse_mpn(token, Actif, Rohs)
#       return None if r["Status"] != "Success" else champs_depuis(d.list_mpn_response[0])
#
#   res = find_equivalents([src_distributeurs, src_digikey_sub, src_description],
#                          SourceContext(self.mpn_demande, fabricant, spec_origine,
#                                        {"token": token_digykey}),
#                          rules_de_la_categorie, fetch_fields, n=nb_max_equiv,
#                          cancelled=fonction_annulation)
