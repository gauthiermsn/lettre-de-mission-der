"""« Mon modèle » à partir de 2 DER déjà remplis pour 2 clients différents.

Principe : tout ce qui est identique dans les 2 DER est le texte du cabinet (jamais touché) ;
tout ce qui diffère est une case à remplir.

1. On lit les mots des 2 DER dans l'ordre de lecture (toutes les pages d'un bloc : si un DER
   déborde d'une page, la comparaison ne se décale pas). Dates, e-mails, adresses et noms de
   personne forment chacun un seul « morceau ».
2. Le tableau des objectifs est mis à part (un seul tableau, quel que soit son nombre de lignes).
3. On compare les 2 suites de morceaux. Chaque différence est reconnue (regex) : nom du client,
   date, adresse, e-mail, conseiller, lieu, phrase du support de remise ; sinon « Autre ».
   Une même valeur à plusieurs endroits = une seule case.
4. Le DER de base (celui qu'on remplira) est celui qui a le plus de lignes d'objectifs.
   Ses passages client seront effacés du PDF (pas seulement cachés) au remplissage.
Rien n'est modifié dans les PDF : on ne fait que les lire.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import pymupdf

from ..extraction.personnes import est_prenom
from .analyse import Car, ModeleIllisible, lignes_page, ouvrir, texte_ligne
from .champs import passages_depuis_zones
from .polices import polices_proches

MOIS = "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre"
RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
RE_DATE = re.compile(rf"\b(?:1er|\d{{1,2}})\s+(?:{MOIS})\s+\d{{4}}\b|\b\d{{1,2}}/\d{{1,2}}/\d{{4}}\b", re.IGNORECASE)
RE_ADRESSE = re.compile(
    r"\b\d{1,4}(?:\s?(?:bis|ter))?,?\s+(?:rue|avenue|av\.|boulevard|bd|place|chemin|all[ée]e|impasse|quai|route|"
    r"cours|square|cit[ée]|r[ée]sidence|lieu-dit|hameau)\b[^,\n]{1,60},?\s+\d{5}\s+[A-ZÀ-Ý][\w'\-]*"
    r"(?:[ \-][A-ZÀ-Ý][\w'\-]*)*(?:\s+Cedex(?:\s+\d+)?)?", re.IGNORECASE)
_MAJ = r"[A-ZÀ-ÖØ-Ý]"
_NOM = rf"{_MAJ}[A-ZÀ-ÖØ-Ý'\-]+(?:\s+(?:DE|DU|DES|LE|LA|D'|{_MAJ}[A-ZÀ-ÖØ-Ý'\-]+))*"
_PRENOM = rf"{_MAJ}[a-zà-öø-ÿ]+(?:-{_MAJ}[a-zà-öø-ÿ]+)?"
RE_CIVILITE = r"(?:Monsieur|Madame|Mademoiselle|M\.|Mme|Mlle)"
RE_PERSONNE = re.compile(
    rf"(?:(?P<civ>{RE_CIVILITE})\s+)?(?:(?P<prenom>{_PRENOM})\s+(?P<nom>{_NOM})\b|(?P<nom2>{_NOM})\s+(?P<prenom2>{_PRENOM})\b)")
RE_SUPPORT = re.compile(r"\bsupport\b|[ée]lectronique|\bpapier\b|courriel|par e-?mail", re.IGNORECASE)
RE_ENTETE_OBJ = re.compile(r"objectif", re.IGNORECASE)

TYPES = {
    "client": {"nom": "Nom du client", "gabarit": "{civilite} {prenom} {nom}", "source": "compte rendu"},
    "date_remise": {"nom": "Date de remise", "gabarit": "{date_remise}", "source": "compte rendu"},
    "date_rdv": {"nom": "Date du rendez-vous", "gabarit": "{date_rdv}", "source": "compte rendu"},
    "adresse": {"nom": "Adresse du client", "gabarit": "{adresse}", "source": "compte rendu"},
    "email": {"nom": "E-mail du client", "gabarit": "{email}", "source": "compte rendu"},
    "conseiller": {"nom": "Conseiller", "gabarit": "{conseiller}", "source": "réglages"},
    "lieu": {"nom": "Lieu", "gabarit": "{lieu}", "source": "réglages"},
    "support": {"nom": "Support de remise", "gabarit": "{support_phrase}", "source": "écran Préparer"},
    "autre": {"nom": "Autre", "gabarit": "", "source": "à la main"},
}


def sans_accents(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()


def normal(t: str) -> str:
    return " ".join(sans_accents(t).replace("’", "'").split())


# ---------------------------------------------------------------- lecture en morceaux

@dataclass
class Morceau:
    texte: str
    cars: list[Car]
    page: int
    ligne: int          # numéro de ligne dans la page
    genre: str = ""     # date, email, adresse, personne ou ""
    infos: dict = field(default_factory=dict)

    @property
    def rect(self) -> pymupdf.Rect:
        vis = [c for c in self.cars if c.c.strip()] or self.cars
        r = pymupdf.Rect(vis[0].x0, vis[0].y0, vis[0].x1, vis[0].y1)
        for c in vis[1:]:
            r |= pymupdf.Rect(c.x0, c.y0, c.x1, c.y1)
        return r


@dataclass
class Document:
    morceaux: list[Morceau]
    lignes: list[list[list[Car]]]     # par page
    marges: list[float]               # bord droit du texte, par page
    tableau: dict | None
    nb_pages: int


def _personne(m: re.Match) -> dict | None:
    prenom = m.group("prenom") or m.group("prenom2")
    nom = m.group("nom") or m.group("nom2")
    if not prenom or not nom or not est_prenom(prenom.split("-")[0]):
        return None
    if len(re.sub(r"[^A-Za-zÀ-ÿ]", "", nom)) < 2:
        return None
    ordre = "prenom_nom" if m.group("prenom") else "nom_prenom"
    return {"civ": m.group("civ") or "", "prenom": prenom, "nom": nom, "ordre": ordre}


def _decouper_ligne(ligne: list[Car], page: int, n: int) -> list[Morceau]:
    t = texte_ligne(ligne)
    pris: list[tuple[int, int, str, dict]] = []

    def libre(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y, *_ in pris)

    for genre, motif in (("email", RE_EMAIL), ("adresse", RE_ADRESSE), ("date", RE_DATE)):
        for m in motif.finditer(t):
            if libre(m.start(), m.end()):
                pris.append((m.start(), m.end(), genre, {}))
    for m in RE_PERSONNE.finditer(t):
        infos = _personne(m)
        if infos and libre(m.start(), m.end()):
            pris.append((m.start(), m.end(), "personne", infos))
    pris.sort()
    morceaux: list[Morceau] = []
    pos = 0

    def mots(a: int, b: int) -> None:
        for mm in re.finditer(r"\S+", t[a:b]):
            x, y = a + mm.start(), a + mm.end()
            morceaux.append(Morceau(t[x:y], ligne[x:y], page, n))

    for a, b, genre, infos in pris:
        mots(pos, a)
        morceaux.append(Morceau(t[a:b], ligne[a:b], page, n, genre, infos))
        pos = b
    mots(pos, len(t))
    return morceaux


def _tableau_objectifs(lignes: list[list[Car]], page: int) -> dict | None:
    """En-tête « Objectif … Horizon … Montant » puis les rangées alignées sur ses colonnes."""
    for i, ligne in enumerate(lignes):
        t = sans_accents(texte_ligne(ligne))
        if not ("objectif" in t and "horizon" in t and "montant" in t):
            continue
        xs = [ligne[t.index(mot)].x0 for mot in ("objectif", "horizon", "montant")]
        if not xs[0] < xs[1] < xs[2]:
            continue
        taille = max(c.taille for c in ligne)
        rangees: list[list[int]] = []
        bas_prec = max(c.y1 for c in ligne)
        for j in range(i + 1, len(lignes)):
            l2 = lignes[j]
            vis = [c for c in l2 if c.c.strip()]
            if not vis:
                continue
            haut = min(c.y0 for c in vis)
            if haut - bas_prec > taille * 4.5 or vis[0].x0 < xs[0] - 4:
                break
            # un paragraphe sous le tableau traverse les colonnes : fin du tableau
            mots_l = re.finditer(r"\S+", texte_ligne(l2))
            traverse = False
            for mm in mots_l:
                x0, x1 = l2[mm.start()].x0, l2[mm.end() - 1].x1
                if any(x0 < x - 3 < x1 for x in xs[1:]):
                    traverse = True
                    break
            if traverse:
                break
            if rangees and haut - bas_prec < taille * 1.0:
                rangees[-1].append(j)       # suite d'une cellule sur deux lignes
            else:
                rangees.append([j])
            bas_prec = max(c.y1 for c in vis)
        if not rangees:
            continue  # ex. un titre « Vos objectifs … horizon et montant » : l'en-tête est plus bas
        return {"page": page, "entete": i, "xs": xs, "rangees": rangees, "taille": taille}
    return None


def lire(octets: bytes) -> Document:
    doc = ouvrir(octets)
    morceaux: list[Morceau] = []
    toutes: list[list[list[Car]]] = []
    marges: list[float] = []
    tableau = None
    for page in doc:
        lignes = [l for l in lignes_page(page) if texte_ligne(l).strip()]
        toutes.append(lignes)
        marges.append(max((c.x1 for l in lignes for c in l), default=page.rect.width - 40))
        exclues: set[int] = set()
        if tableau is None:
            tableau = _tableau_objectifs(lignes, page.number)
            if tableau:
                exclues = {j for r in tableau["rangees"] for j in r}
        for n, ligne in enumerate(lignes):
            if n not in exclues:
                morceaux.extend(_decouper_ligne(ligne, page.number, n))
    if not morceaux:
        raise ModeleIllisible("Ce PDF ne contient pas de texte lisible (document scanné ?). Déposez le PDF d'origine.")
    nb = doc.page_count
    doc.close()
    return Document(morceaux, toutes, marges, tableau, nb)


# ---------------------------------------------------------------- reconnaissance

def _accord(a: str, b: str) -> str | None:
    """« soussigné » / « soussignée » -> « soussigné{e} » (accordé selon la civilité)."""
    court, long_ = sorted((a, b), key=len)
    if long_ == court + "e" and court[-1:].isalpha():
        return court + "{e}"
    return None


def _gabarit_personne(m: Morceau) -> str:
    i = m.infos
    corps = "{prenom} {nom}" if i.get("ordre") == "prenom_nom" else "{nom} {prenom}"
    return ("{civilite} " + corps) if i.get("civ") else corps


def _type_simple(a: Morceau | None, b: Morceau | None, avant: str) -> tuple[str, str] | None:
    """(type de case, gabarit de la zone) si les 2 côtés sont reconnus pareil."""
    cotes = [m for m in (a, b) if m is not None]
    genres = {m.genre for m in cotes}
    if len(genres) != 1 or "" in genres:
        return None
    genre = genres.pop()
    base = a or b
    avant_n = normal(avant)
    if genre == "email":
        return "email", "{email}"
    if genre == "adresse":
        return "adresse", "{adresse}"
    if genre == "date":
        if re.search(r"(rendez-vous|entretien|rdv)( du| le)?\s*:?$", avant_n):
            return "date_rdv", "{date_rdv}"
        return "date_remise", "{date_remise}"
    if genre == "personne":
        if re.search(r"(\bpar|conseill\w*|interlocut\w*)\s*:?$", avant_n):
            return "conseiller", "{conseiller}"
        return "client", _gabarit_personne(base)
    return None


def _ville(a: str, b: str, avant: str) -> bool:
    return bool(re.search(r"(fait|sign[ée]e?|etabli)\s+[aà]\s*$", normal(avant))) and all(
        re.fullmatch(r"[A-ZÀ-Ý][\w'\- ]{1,40}", x.strip(" ,.")) for x in (a, b) if x)


@dataclass
class Difference:
    a: list[Morceau]
    b: list[Morceau]
    type: str = "autre"
    cadre: str = "{X}"            # texte autour de la valeur (« soussigné{e} {X} »)
    gabarit: str = ""             # gabarit de la valeur (« {prenom} {nom} »)
    cle: str = ""                 # regroupement des différences en une case


def _texte(ms: list[Morceau]) -> str:
    return " ".join(m.texte for m in ms)


def _avant(doc: Document, ms: list[Morceau], tous: list[Morceau], i: int) -> str:
    """Le texte juste avant la différence, sur la même ligne (« Remis le », « par »)."""
    if not ms:
        return ""
    premier = ms[0]
    mots = []
    k = i - 1
    while k >= 0 and tous[k].page == premier.page and tous[k].ligne == premier.ligne and len(mots) < 6:
        mots.insert(0, tous[k].texte)
        k -= 1
    return " ".join(mots)


def _reconnaitre(d: Difference, avant: str) -> None:
    ta, tb = _texte(d.a), _texte(d.b)
    # 1. un seul morceau de chaque côté
    if len(d.a) <= 1 and len(d.b) <= 1:
        t = _type_simple(d.a[0] if d.a else None, d.b[0] if d.b else None, avant)
        if t:
            d.type, d.gabarit = t
            d.cle = _cle(d.type, d.a, d.b)
            return
        if d.a and d.b and _ville(ta, tb, avant):
            d.type, d.gabarit, d.cle = "lieu", "{lieu}", "lieu"
            return
    # 2. autant de morceaux de chaque côté : accords (« soussigné/e ») + une valeur reconnue
    if d.a and len(d.a) == len(d.b):
        morceaux_cadre, valeur = [], None
        for x, y in zip(d.a, d.b):
            acc = _accord(x.texte, y.texte)
            if acc:
                morceaux_cadre.append(acc)
                continue
            t = _type_simple(x, y, avant) if valeur is None else None
            if not t:
                valeur = None
                break
            valeur = (t, x, y)
            morceaux_cadre.append("{X}")
        else:
            if valeur:
                (typ, gab), x, y = valeur
                d.type, d.gabarit, d.cadre = typ, gab, " ".join(morceaux_cadre)
                d.cle = _cle(typ, [x], [y])
                return
    # 3. une phrase sur le support de remise
    if len(ta) > 15 and len(tb) > 15 and (RE_SUPPORT.search(ta) or RE_SUPPORT.search(tb)):
        d.type, d.gabarit, d.cle = "support", "{support_phrase}", "support"
        return
    d.type, d.cle = "autre", f"autre|{normal(ta)}|{normal(tb)}"


def _cle(type_: str, a: list[Morceau], b: list[Morceau]) -> str:
    if type_ == "client":
        def qui(ms):
            return normal(" ".join(f"{m.infos.get('prenom', '')} {m.infos.get('nom', '')}" for m in ms))
        return f"client|{qui(a)}|{qui(b)}"
    return f"{type_}|{normal(_texte(a))}|{normal(_texte(b))}"


def _regrouper_autres(diffs: list[Difference], seq_a: list[Morceau]) -> list[Difference]:
    """Les petits bouts non reconnus d'une même phrase, séparés par 1 à 3 mots communs, ne font qu'un."""
    resultat: list[Difference] = []
    for d in diffs:
        p = resultat[-1] if resultat else None
        if (p and p.type in ("autre", "support") and d.type in ("autre", "support") and p.a and d.a
                and getattr(p, "_fin", None) is not None and 0 < d._debut - p._fin <= 3
                and p.a[-1].page == d.a[0].page and abs(p.a[-1].ligne - d.a[0].ligne) <= 1
                and (not p.b or not d.b or abs(p.b[-1].ligne - d.b[0].ligne) <= 1)):
            communs = seq_a[p._fin:d._debut]
            p.a = p.a + communs + d.a
            p.b = p.b + communs + d.b   # les mots communs sont aussi dans l'autre DER
            p._fin = d._fin
            continue
        resultat.append(d)
    return resultat


# ---------------------------------------------------------------- zones à écrire dans le DER de base

def _zones(doc: Document, ms: list[Morceau]) -> list[dict]:
    """Un passage du DER de base, découpé par ligne : ce qu'on efface et où l'on écrit."""
    zones = []
    par_ligne: dict[tuple[int, int], list[Car]] = {}
    textes: dict[tuple[int, int], list[str]] = {}
    for m in ms:
        par_ligne.setdefault((m.page, m.ligne), []).extend(m.cars)
        textes.setdefault((m.page, m.ligne), []).append(m.texte)
    for (page, n), cars in par_ligne.items():
        vis = [c for c in cars if c.c.strip()]
        if not vis:
            continue
        r = pymupdf.Rect(vis[0].x0, vis[0].y0, vis[0].x1, vis[0].y1)
        for c in vis[1:]:
            r |= pymupdf.Rect(c.x0, c.y0, c.x1, c.y1)
        ligne = doc.lignes[page][n]
        apres = [c.x0 for c in ligne if c.c.strip() and c.x0 > r.x1 + 0.5]
        limite = (min(apres) - 3) if apres else doc.marges[page]
        p = vis[0]
        zones.append({
            "page": page, "rect": [round(v, 2) for v in r], "origine": [round(p.ox, 2), round(p.oy, 2)],
            "largeur_dispo": round(max(r.x1, limite) - r.x0, 2),
            "effacer": [round(r.x0 + 0.2, 2), round(r.y0 + 0.4, 2), round(r.x1 - 0.2, 2), round(r.y1 - 0.4, 2)],
            "police": p.police, "taille": p.taille, "couleur": p.couleur, "original": " ".join(textes[(page, n)])[:120],
        })
    return zones


def _modele_tableau(doc: Document) -> dict:
    tab = doc.tableau
    if not tab or not tab["rangees"]:
        return {"present": False}
    lignes = doc.lignes[tab["page"]]
    xs = tab["xs"]
    droite = max(doc.marges[tab["page"]], xs[2] + 60)
    bandes, bases, effacer, anciens = [], [], [], []
    police = None
    for rangee in tab["rangees"]:
        cars = [c for j in rangee for c in lignes[j] if c.c.strip()]
        y0, y1 = min(c.y0 for c in cars), max(c.y1 for c in cars)
        bandes.append([round(y0 - 2, 2), round(y1 + 2, 2)])
        bases.append(round(min(c.oy for c in cars), 2))
        effacer.append([round(xs[0] - 2, 2), round(y0 + 0.4, 2), round(droite + 2, 2), round(y1 - 0.4, 2)])
        police = police or cars[0]
        anciens.append(" ".join(texte_ligne([c for j in rangee for c in lignes[j] if c.x0 < xs[1] - 3]).split()))
    return {
        "present": True, "page": tab["page"], "lignes_tableau": len(bandes), "lignes": bandes, "bases": bases,
        "colonnes": {"objectif": [xs[0], xs[1] - 8], "horizon": [xs[1], xs[2] - 8], "montant": [xs[2], droite]},
        "effacer": effacer, "police": police.police, "taille": police.taille, "couleur": police.couleur,
        "estime": False, "_anciens": [a for a in anciens if a],
    }


def _anciens_tableau(doc: Document) -> list[str]:
    tab = doc.tableau
    if not tab:
        return []
    lignes = doc.lignes[tab["page"]]
    xs = tab["xs"]
    return [" ".join(texte_ligne([c for j in r for c in lignes[j] if c.x0 < xs[1] - 3]).split())
            for r in tab["rangees"]]


def _phrases_support(textes: list[str]) -> dict[str, str]:
    """Les phrases du support vues dans les 2 DER, rangées par choix ; celle qui manque est déduite."""
    phrases: dict[str, str] = {}
    for t in textes:
        t = " ".join(t.split())
        n = sans_accents(t)
        if "electronique" in n and "papier" not in n:
            phrases.setdefault("Électronique", t)
        elif "papier" in n and "electronique" not in n:
            phrases.setdefault("Papier", t)
        else:
            phrases.setdefault("Non précisé", t)
    if "Électronique" in phrases and "Papier" not in phrases:
        phrases["Papier"] = re.sub(r"(?:support durable )?[ée]lectronique", "papier", phrases["Électronique"], count=1)
    elif "Papier" in phrases and "Électronique" not in phrases:
        phrases["Électronique"] = re.sub(r"(?:sur )?(?:support )?papier", "sur support durable électronique",
                                         phrases["Papier"], count=1)
    return phrases


def comparer(octets_a: bytes, octets_b: bytes, nom_a: str = "DER 1.pdf", nom_b: str = "DER 2.pdf") -> dict:
    """Propose le modèle (JSON) à partir de 2 DER remplis. Le DER de base est indiqué par « base » (a ou b)."""
    doc_a, doc_b = lire(octets_a), lire(octets_b)
    rangs = lambda d: len(d.tableau["rangees"]) if d.tableau else 0  # noqa: E731
    base_est_a = rangs(doc_a) >= rangs(doc_b)
    base, autre = (doc_a, doc_b) if base_est_a else (doc_b, doc_a)
    seq_base, seq_autre = base.morceaux, autre.morceaux

    sm = SequenceMatcher(None, [m.texte for m in seq_base], [m.texte for m in seq_autre], autojunk=False)
    communs = sum(bl.size for bl in sm.get_matching_blocks())
    if communs < 0.5 * min(len(seq_base), len(seq_autre)):
        raise ModeleIllisible("Ces 2 DER ne semblent pas venir du même modèle : déposez 2 DER du même cabinet.")

    diffs: list[Difference] = []
    non_repris: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        d = Difference(seq_base[i1:i2], seq_autre[j1:j2])
        d._debut, d._fin = i1, i2
        _reconnaitre(d, _avant(base, d.a, seq_base, i1))
        if not d.a:  # seulement dans l'autre DER : rien à effacer ni à remplir dans la base
            if d.type in ("autre", "support"):
                non_repris.append(f"« {_texte(d.b)[:60]} » (page {d.b[0].page + 1} de l'autre DER)")
            continue
        diffs.append(d)
    diffs = _regrouper_autres(diffs, seq_base)
    for d in diffs:
        if d.type in ("autre", "support"):
            _reconnaitre(d, "")

    # Cases : une par valeur (même nom à 3 endroits = 1 case)
    cases: dict[str, dict] = {}
    zones: list[dict] = []
    anciens: dict[str, str] = {}
    textes_support: list[str] = []
    n_autres = 0
    for d in diffs:
        cle = d.cle if d.type != "client" else "client"   # tous les noms du client : une seule case
        if d.type == "client" and cases.get("client") and cases["client"]["_cle"] != d.cle:
            cle = d.cle   # 2 personnes différentes : 2 cases
        case = cases.get(cle)
        if not case:
            if d.type == "autre":
                n_autres += 1
            case = {"id": f"c{len(cases) + 1}", "type": d.type, "_cle": d.cle, "zones": [],
                    "nom": TYPES[d.type]["nom"], "champ": f"autre_{n_autres}" if d.type == "autre" else ""}
            cases[cle] = case
        premiere = None
        for z in _zones(base, d.a):
            z["id"] = f"z{len(zones) + 1}"
            if premiere:
                z["suite_de"] = premiere   # même passage, ligne suivante : le texte y continue
            premiere = premiere or z["id"]
            z["case"] = case["id"]
            z["cadre"] = d.cadre
            z["gabarit_origine"] = d.gabarit
            z["type_origine"] = d.type
            zones.append(z)
            case["zones"].append(z["id"])
        for z in _zones(autre, d.b):
            case.setdefault("reperes_autre", []).append({"page": z["page"], "rect": z["rect"]})
        for ms in (d.a, d.b):
            t = _texte(ms)
            if d.type == "support":
                textes_support.append(t)
            elif d.type not in ("conseiller", "lieu") and len(t.strip()) >= 3:
                anciens.setdefault(t, d.type)
            for m in ms:
                if m.genre == "personne" and d.type == "client":
                    anciens[m.infos["nom"]] = "client"
                    anciens[f"{m.infos['prenom']} {m.infos['nom']}"] = "client"
    for case in cases.values():
        pages = sorted({z["page"] + 1 for z in zones if z["case"] == case["id"]})
        case["pages"] = pages
        if case["type"] == "autre":
            case["nom"] = f"Passage page {' et '.join(map(str, pages))}"
        case.pop("_cle", None)

    tableau = _modele_tableau(base)
    for t in (tableau.pop("_anciens", []) if tableau.get("present") else []) + _anciens_tableau(autre):
        anciens.setdefault(t, "objectif")
    # Une valeur qui figure aussi dans le texte commun du cabinet ne prouve rien : on ne la cherche pas.
    commun = normal(" ".join(seq_base[bl.a + k].texte for bl in sm.get_matching_blocks() for k in range(bl.size)))
    anciens_retenus = [{"texte": a, "genre": g} for a, g in sorted(anciens.items())
                       if a.strip() and f" {normal(a)} " not in f" {commun} "]

    modele = {
        "version": 3,
        "mode": "comparaison",
        "fichier": nom_a if base_est_a else nom_b,
        "fichier_autre": nom_b if base_est_a else nom_a,
        "base": "a" if base_est_a else "b",
        "pages": base.nb_pages,
        "zones": zones,
        "cases": list(cases.values()),
        "libres": {c["champ"]: c["nom"] for c in cases.values() if c["type"] == "autre"},
        "objectifs": tableau,
        "informations_complementaires": {"present": False},
        "support_remise": ({"present": True, "phrases": _phrases_support(textes_support)} if textes_support
                           else {"present": False}),
        "anciennes_valeurs": anciens_retenus,
        "non_repris": non_repris,
        "polices_proches": {},
    }
    appliquer_types(modele)
    modele["polices_proches"] = polices_proches(base_octets(octets_a, octets_b, base_est_a),
                                                {z["police"] for z in zones} | ({tableau["police"]} if tableau.get("present") else set()))
    return modele


def base_octets(octets_a: bytes, octets_b: bytes, base_est_a: bool) -> bytes:
    return octets_a if base_est_a else octets_b


def appliquer_types(modele: dict) -> dict:
    """Recalcule le texte de chaque zone d'après le type de sa case (après un changement à l'écran)."""
    cases = {c["id"]: c for c in modele.get("cases", [])}
    n_autres = max([int(c["champ"].split("_")[1]) for c in cases.values() if c.get("champ", "").startswith("autre_")] or [0])
    for c in cases.values():
        if c["type"] == "autre" and not c.get("champ", "").startswith("autre_"):
            n_autres += 1
            c["champ"] = f"autre_{n_autres}"
        if c["type"] != "autre":
            c["champ"] = ""
    for z in modele.get("zones", []):
        c = cases.get(z.get("case"))
        if not c:
            continue
        if c["type"] == z.get("type_origine") and z.get("gabarit_origine"):
            valeur = z["gabarit_origine"]
        elif c["type"] == "autre":
            valeur = "{" + c["champ"] + "}"
        else:
            valeur = TYPES[c["type"]]["gabarit"]
        z["texte"] = (z.get("cadre") or "{X}").replace("{X}", valeur)
    modele["libres"] = {c["champ"]: c["nom"] for c in cases.values() if c["type"] == "autre"}
    for c in cases.values():
        c["source"] = TYPES[c["type"]]["source"]
    passages = passages_depuis_zones(modele.get("zones", []), modele["libres"])
    noms = {}
    for c in cases.values():
        g = TYPES[c["type"]]["gabarit"]
        champs = re.findall(r"\{(\w+)\}", g)
        if c["type"] not in ("client", "autre") and len(champs) == 1 and c.get("nom"):
            noms[champs[0]] = c["nom"]
    for p in passages:
        if p["id"] in noms:
            p["nom"] = noms[p["id"]]
    modele["passages"] = passages
    return modele


# ---------------------------------------------------------------- modèle à pointillés (DER vierge)

def _type_du_gabarit(gabarit: str) -> str:
    if "{prenom}" in gabarit or "{nom}" in gabarit or "{civilite}" in gabarit:
        return "client"
    for t in ("date_remise", "date_rdv", "adresse", "email", "conseiller", "lieu"):
        if "{" + t + "}" in gabarit:
            return t
    if "{support" in gabarit:
        return "support"
    return "autre"


def _nom_lisible(nom: str, pages: list[int]) -> str:
    if nom and re.search(r"[A-Za-zÀ-ÿ]{2}", nom):
        return nom[:60]
    return f"Passage page {' et '.join(map(str, pages))}" if pages else "Autre passage"


def preparer_modele(modele: dict) -> dict:
    """Donne des « cases » lisibles à tout modèle (y compris un ancien modèle à pointillés)."""
    if not modele or not isinstance(modele.get("zones"), list):
        return modele
    if not modele.get("cases"):
        cases: dict[str, dict] = {}
        libres = modele.get("libres") or {}
        for z in modele["zones"]:
            gab = z.get("texte", "")
            typ = _type_du_gabarit(gab)
            cle = gab if typ != "autre" else f"{gab}|{z.get('id')}"
            case = cases.get(cle)
            if not case:
                champ = (re.findall(r"\{(autre_\d+)\}", gab) or [""])[0]
                case = {"id": f"c{len(cases) + 1}", "type": typ, "zones": [], "champ": champ,
                        "nom": libres.get(champ, "") if typ == "autre" else TYPES[typ]["nom"]}
                cases[cle] = case
            case["zones"].append(z["id"])
            z["case"] = case["id"]
            z.setdefault("type_origine", typ)
            z.setdefault("gabarit_origine", gab)
            z.setdefault("cadre", "{X}")
        modele["cases"] = list(cases.values())
    pages_zone = {z["id"]: z.get("page", 0) + 1 for z in modele["zones"]}
    for c in modele["cases"]:
        c["pages"] = sorted({pages_zone[i] for i in c.get("zones", []) if i in pages_zone})
        if c["type"] == "autre":
            c["nom"] = _nom_lisible(c.get("nom", ""), c["pages"])
    return appliquer_types(modele)


def zone_depuis_rect(octets: bytes, page_n: int, rect: list[float], effacer: bool) -> dict | None:
    """« + Ajouter un passage » : les lettres entourées (ou le mot cliqué) dans l'aperçu."""
    doc = ouvrir(octets)
    if not 0 <= page_n < doc.page_count:
        return None
    page = doc[page_n]
    r = pymupdf.Rect(rect)
    lignes = [l for l in lignes_page(page) if texte_ligne(l).strip()]
    marge = max((c.x1 for l in lignes for c in l), default=page.rect.width - 40)
    if r.width < 3 and r.height < 3:   # un clic : le mot sous la souris
        for l in lignes:
            for mm in re.finditer(r"\S+", texte_ligne(l)):
                cars = l[mm.start():mm.end()]
                rr = pymupdf.Rect(cars[0].x0, min(c.y0 for c in cars), cars[-1].x1, max(c.y1 for c in cars))
                if rr.contains(r.tl):
                    r = rr
                    break
    choisies = []
    for l in lignes:
        cars = [c for c in l if c.c.strip() and r.contains(pymupdf.Point((c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2))]
        if cars:
            choisies.append((l, cars))
    if not choisies:
        return None
    l, cars = choisies[0]
    texte = " ".join(" ".join(texte_ligne([c for c in ligne if c in cs or c.c == " "]).split()) for ligne, cs in choisies)
    rr = pymupdf.Rect(cars[0].x0, cars[0].y0, cars[0].x1, cars[0].y1)
    for c in cars[1:]:
        rr |= pymupdf.Rect(c.x0, c.y0, c.x1, c.y1)
    apres = [c.x0 for c in l if c.c.strip() and c.x0 > rr.x1 + 0.5]
    limite = (min(apres) - 3) if apres else marge
    p = cars[0]
    zone = {"page": page_n, "rect": [round(v, 2) for v in rr], "origine": [round(p.ox, 2), round(p.oy, 2)],
            "largeur_dispo": round(max(rr.x1, limite) - rr.x0, 2), "police": p.police, "taille": p.taille,
            "couleur": p.couleur, "original": texte[:120], "libelle": "", "cadre": "{X}"}
    if effacer:
        zone["effacer"] = [round(rr.x0 + 0.2, 2), round(rr.y0 + 0.4, 2), round(rr.x1 - 0.2, 2), round(rr.y1 - 0.4, 2)]
        # les autres lignes entourées : la suite du même passage
        zone["_suites"] = []
        for ligne, cs in choisies[1:]:
            r2 = pymupdf.Rect(cs[0].x0, cs[0].y0, cs[0].x1, cs[0].y1)
            for c in cs[1:]:
                r2 |= pymupdf.Rect(c.x0, c.y0, c.x1, c.y1)
            zone["_suites"].append({"page": page_n, "rect": [round(v, 2) for v in r2],
                                    "origine": [round(cs[0].ox, 2), round(cs[0].oy, 2)],
                                    "largeur_dispo": round(marge - r2.x0, 2), "police": cs[0].police,
                                    "taille": cs[0].taille, "couleur": cs[0].couleur, "cadre": "{X}",
                                    "effacer": [round(r2.x0 + 0.2, 2), round(r2.y0 + 0.4, 2),
                                                round(r2.x1 - 0.2, 2), round(r2.y1 - 0.4, 2)]})
    doc.close()
    return zone


def mots_page(octets: bytes, page_n: int) -> list[dict]:
    with pymupdf.open(stream=octets, filetype="pdf") as doc:
        if not 0 <= page_n < doc.page_count:
            return []
        return [{"t": w[4], "r": [round(v, 1) for v in w[:4]]} for w in doc[page_n].get_text("words")]
