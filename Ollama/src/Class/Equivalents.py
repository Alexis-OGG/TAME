"""
Recherche d'équivalents extensible : générer -> dédoublonner -> vérifier -> classer.

Idée : séparer TROUVER des candidats (autant de "sources" qu'on veut, plugées sans toucher
au reste) de DÉCIDER s'ils sont équivalents (règles déterministes sur les champs critiques).
Les petites IA locales servent à ce qu'elles font bien : proposer des requêtes ou extraire
des champs ; la décision finale (comparaison de valeurs, cycle de vie) reste en Python.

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
    """Un équivalent possible, avec sa provenance et le résultat de la vérification."""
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
    """Ce que reçoit une source : la pièce d'origine et les paramètres d'appel."""
    mpn: str
    manufacturer: str | None = None
    spec: dict = field(default_factory=dict)    # champs de la pièce d'origine {champ: valeur}
    extra: dict = field(default_factory=dict)   # token_digikey, Actif, Rohs, type_AI, ...


Source = Callable[[SourceContext], list[Candidate]]


def base_mpn(mpn: str) -> str:
    """MPN sans suffixe de conditionnement : 'BAS116T,115' -> 'BAS116T'."""
    return re.split(r"[,#/]", mpn.strip())[0].upper()


# =====================================================================
# 1. Génération et dédoublonnage
# =====================================================================
def _meme_fabricant(a: str | None, b: str | None) -> bool:
    """Fabricant inconnu d'un côté = on ne peut pas les distinguer (donc considérés pareils)."""
    return not a or not b or are_same_manufacturer(a, b)


def dedupe(cands: list[Candidate], ctx: SourceContext) -> list[Candidate]:
    """Retire la pièce d'origine et fusionne les doublons (même MPN de base, même fabricant)."""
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
    """Interroge les sources dans l'ordre jusqu'à avoir `wanted * oversample` candidats.

    On en récupère plus que demandé car beaucoup seront rejetés à la vérification.
    Une source qui plante est ignorée : elle ne doit pas bloquer les autres.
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

    kind : "eq"   valeurs égales (numériques : à `tol` près, 0.05 = 5 %)
           "gte"  candidat >= origine (ex. tension max, courant max)
           "lte"  candidat <= origine (ex. résistance série, courant de fuite)
           "text" texte identique ou contenu dans l'autre (ex. boîtier, diélectrique)
    critical : un champ critique non respecté fait rejeter le candidat ;
               un champ critique inconnu le laisse "à valider".
    """
    name: str
    kind: str = "eq"
    critical: bool = True
    tol: float = 0.0


_SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9}


def parse_value(v) -> float | None:
    """'10 µF' -> 1e-5 ; '16 V' -> 16.0 ; 'X7R' -> None.

    Limite : une unité commençant par un préfixe SI ('mm') est lue comme ce préfixe. Sans
    conséquence tant qu'on compare des valeurs du MÊME champ (même parsing des deux côtés).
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
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _compare(a, b, r: FieldRule) -> bool:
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
    """Compare le candidat à la pièce d'origine. Retourne (niveau, score, différences)."""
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

    fetch_fields(candidat) : analyse le candidat (distributeurs + extraction par IA) et
        retourne ses champs {nom: valeur}, ou None si l'analyse échoue. C'est l'étape
        coûteuse : elle n'est faite que pour les candidats les plus fiables d'abord, et
        s'arrête dès que `n` candidats "compatible" sont trouvés.

    Returns
    -------
    dict : {"retenus": [Candidate], "rejetes": [Candidate]} (rejetés conservés pour l'audit).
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
    """Source "petite IA locale" : le LLM propose des requêtes, Python fait le reste.

    ask_llm(prompt) -> liste de requêtes courtes (sortie JSON contrainte par schéma).
    search(requête) -> candidats (appel d'un distributeur, ex. query_digikey en mode mot-clé).
    Le LLM ne décide jamais de l'équivalence : il ne sert qu'à bien formuler la recherche,
    ce qu'un modèle de 4B fait correctement quand on lui donne les champs structurés.
    """
    def llm_keywords(ctx: SourceContext) -> list[Candidate]:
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
        return [Candidate("C1", "Murata Electronics", "Alternative Distributeur", 0.9),
                Candidate("ORIG-01", "Murata", "Alternative Distributeur", 0.9)]   # = origine

    def src_serie(ctx):
        return [Candidate("C1,115", "murata", "Série", 0.7),                       # doublon de C1
                Candidate("C2", "Murata", "Série", 0.7), Candidate("C3", "TDK", "Série", 0.7)]

    def src_plante(ctx):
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
#   def src_description(ctx):               # votre branche "Recherche Paramétrique" actuelle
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
