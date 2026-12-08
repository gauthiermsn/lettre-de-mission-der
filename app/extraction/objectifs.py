"""Repérage des objectifs du client, avec horizon et montant.

Toutes les cases d'objectif sont « à vérifier » : relier un montant ou un
horizon au bon objectif reste une interprétation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .interface import A_VERIFIER, SUR, Champ
from .montants import MontantTrouve, _lettres_en_nombre, est_exclu, trouver_montants
from .texte import Phrase

# (libellé affiché, motif, « fort » = suffit seul ; sinon il faut une intention exprimée)
CATEGORIES = [
    ("Revenus complémentaires",
     r"revenus? compl[ée]mentaires?|compl[ée]ments? de revenus?|compl[ée]ter (?:ses|son|leurs?) revenus?", True),
    ("Épargne de précaution",
     r"pr[ée]caution|[ée]pargne de s[ée]curit[ée]|matelas de s[ée]curit[ée]|[ée]pargne de secours|impr[ée]vus|"
     r"[ée]pargne disponible|r[ée]serve de s[ée]curit[ée]", True),
    ("Études des enfants", r"\b[ée]tudes\b", True),
    ("Transmission", r"donation", False),  # « donation des parents évoquée » n'est pas un objectif du client
    ("Transmission",
     r"transmission|transmettre (?:(?:à|a|aux) (?:ses |leurs )?(?:enfants|petits|h[ée]ritiers)|"
     r"(?:son|sa|leur|le) (?:patrimoine|entreprise|capital|maison)|l'entreprise)|h[ée]ritiers|"
     r"(?:pr[ée]parer|organiser|anticiper) (?:sa|la|leur) succession|\bleur donner\b|"
     r"\bdonner\b[^.;\n]{0,40}(?:enfants|petits-enfants)", True),
    ("Protéger sa famille",
     r"pr[ée]voyance|prot[ée]ger (?:sa|son|ses|leur|leurs) (?:famille|conjoint|épouse|mari|proches|enfants)|"
     r"protection (?:du foyer|de (?:la|sa|leur) famille|des siens|de ses proches)|à l'abri|"
     r"s'il (?:lui )?arrivait quelque chose|s'il lui arrivait", True),
    ("Valoriser un capital",
     r"fructifier|valoriser|faire travailler|\bplacer\b|investir (?:en|dans|sur) (?:bourse|actions)|"
     r"placements? financiers?", True),
    ("Valoriser un capital", r"\bPEA\b", False),  # « PEA ~30k » dans un inventaire n'est pas un objectif
    ("Réduire les impôts",
     r"r[ée]duire (?:ses|son|les|leurs?) imp[ôo]ts?|\bimp[ôo]ts?\b|d[ée]fiscalis|(?:optimis|all[ée]g|r[ée]dui|baiss)\w*\s+(?:de\s+)?(?:sa|la|leur)\s+fiscalit[ée]|fiscale?\b|"
     r"optimisation fiscale|r[ée]duire (?:l')?IR\b|\bIR\b|\bIFI\b", False),
    ("Projet immobilier",
     r"(?:achat|acheter|acqu[ée]rir|acquisition)\b[^.;\n]{0,40}?(?:r[ée]sidence|appart|maison|immobili|logement"
     r"|terrain|studio|\bRP\b|\bRS\b)|investissement locatif|projet immobilier|r[ée]sidence (?:principale|secondaire)"
     r"|maison de vacances|[àa] louer\b", False),
    ("Préparer la retraite", r"\bretraite\b|\bPER\b", False),
]
_CATEGORIES = [(nom, re.compile(motif, re.IGNORECASE if nom != "Préparer la retraite" else 0), fort)
               for nom, motif, fort in CATEGORIES]
_RETRAITE_MINUSCULE = re.compile(r"\bretraite\b", re.IGNORECASE)
# Formulations de « revenus complémentaires » qui s'effacent devant « retraite » dans le même morceau
# (« partir à la retraite… compléter sa future pension » = préparer la retraite).
_REVENUS_FAIBLE = re.compile(
    r"compl[ée]ter (?:sa|son|leur) (?:future )?(?:pension|retraite)|revenus? (?:en plus|suppl[ée]mentaires?)|"
    r"percevoir [^.;\n]{0,30}revenus", re.IGNORECASE)
# « a déjà sa prévoyance », « pas de sujet prévoyance » : l'objectif est écarté.
RE_NEGATION_AVANT = re.compile(
    r"(?:pas de sujet|\bdéjà\b|pas besoin d[e']|ne (?:veut|souhaite) pas|aucun besoin d[e']|sans objet)"
    r"\W+(?:\w+\W+){0,2}$", re.IGNORECASE)
# « La cliente garde une épargne de précaution » : ce qu'elle a déjà, pas un objectif.
RE_DEJA_EN_PLACE = re.compile(
    r"\b(?:garde|gardent|conserve|conservent|poss[èe]de|poss[èe]dent|dispose d[e']|disposent d[e']|a d[ée]j[àa])\b"
    r"[^.;\n]{0,30}$", re.IGNORECASE)
RE_NEGATION_APRES = re.compile(
    r"\s*[=:]?\s*(?:pas (?:sa|son|une|leur) (?:préoccupation|priorité)|déjà (?:en place|couvert))", re.IGNORECASE)

RE_INTENTION = re.compile(
    r"souhait|\bveu[tx]\b|voudrai|envisag|objectif|projet|pr[ée]par|financ|constitu|\bpense\b|aimerai|d[ée]sir|"
    r"pr[ée]voi[tr]|\bvis[ée]|optimis|r[ée]dui|organis|\bplac|[ée]pargn|\bouvr|\bgard|achet|commenc|"
    r"mettre de c[ôo]t[ée]|g[ée]n[ée]r|investi|compte\b|\br[êe]v(?:e|es|ent|ait|aient)\b|priorit|all[ée]ger|"
    r"baisser|cherche", re.IGNORECASE)
# Objectif refusé, réglé ou repoussé : jamais proposé (mieux vaut vide que faux).
RE_REFUS = re.compile(
    r"[ée]cart[ée]|pas int[ée]ress|plus tard|[àa] l'occasion|ne souhaite pas|ne veut pas|ne pas vouloir|refus|"
    r"r[ée]gl[ée]e?s?\b|pas un objectif|rien [àa] pr[ée]voir|pas (?:de |d')?(?:besoin|sujet|priorit)|"
    r"pas pour (?:le moment|l'instant|maintenant)|repouss|report[ée]|aucun int[ée]r[êe]t|pas (?:sa|son|leur) "
    r"(?:pr[ée]occupation|priorit)", re.IGNORECASE)
RE_MOTS_CLES = re.compile(r"^\W*(?:mots[- ]cl[ée]s|tags|keywords)\b", re.IGNORECASE)
RE_LIGNE_OBJECTIFS = re.compile(r"^\W*(?:objectifs?|projets?|attentes|souhaits?)\b", re.IGNORECASE)
RE_TITRE_LISTE = re.compile(r"(objectifs?|souhaite|souhaits|veut|projets?|attentes|priorités)\s*:\s*$",
                            re.IGNORECASE)
RE_PUCE = re.compile(r"^\s*(?:[•\-*–]|\d+\s*[.)])\s*")
RE_SUITE_PRONOM = re.compile(
    r"^(?:Il|Elle|Ils|Elles)\s+(?:prévoi|souhait|veu|envisag|compt|pens|pourr|peu|aimer|voudr)", re.IGNORECASE)
RE_CETTE_SOMME = re.compile(r"\b(?:cette somme|ce capital|ce montant|cet argent)\b", re.IGNORECASE)

# Horizon
_HORIZON_MOTS = [
    (re.compile(r"(?i:court terme)|\bCT\b"), "Court terme"),
    (re.compile(r"(?i:moyen terme)|\bMT\b"), "Moyen terme"),
    (re.compile(r"(?i:long terme)|\bLT\b"), "Long terme"),
    (re.compile(r"(?i:dans l'année|d'ici (?:la fin de )?l'année|dans (?:les )?(?:\d+|quelques) (?:prochains )?mois"
                r"|sous \d+ mois)"), "Court terme"),
]
_NOMBRE = (r"(\d{1,2}|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix(?:[- ](?:sept|huit|neuf))?|onze|douze|"
           r"treize|quatorze|quinze|seize|vingt(?:[- ](?:et[- ])?(?:un|deux|trois|quatre|cinq))?|trente)")
RE_ANNEES = re.compile(
    r"(?:dans|d'ici|sous|sur|horizon(?: de)?|d'ici à|pas avant)\s+(?:les\s+)?(?:environ\s+|~\s*)?" + _NOMBRE +
    r"(?:\s*(?:à|-|ou)\s*" + _NOMBRE + r")?\s*(?:prochaines\s+)?(?:ans?|années?)\b(?:\s+environ)?", re.IGNORECASE)
RE_ANNEES_APPROX = re.compile(
    r"(?:dans|d'ici|sur|pendant|horizon d'|horizon de)\s*une\s+(dizaine|douzaine|quinzaine|vingtaine|trentaine)"
    r"\s+d'années", re.IGNORECASE)
_APPROX = {"dizaine": 10, "douzaine": 12, "quinzaine": 15, "vingtaine": 20, "trentaine": 30}
RE_ANNEE_CIBLE = re.compile(r"(?:d'ici|en|avant|pour)\s+(20\d\d)\b", re.IGNORECASE)
RE_AGE_CIBLE = re.compile(r"\b(?:à|vers)\s+(\d{2})\s+ans\b", re.IGNORECASE)
RE_AGE = re.compile(r"(?<!à )(?<!vers )\b(\d{2})\s*(?:ans|a)\b")


def _nombre(mot: str | None) -> float | None:
    if not mot:
        return None
    if mot.isdigit():
        return float(mot)
    n = _lettres_en_nombre(mot.replace("une", "un"))
    return float(n) if n else None


def horizon_en_annees(annees: float) -> str:
    if annees < 3:
        return "Court terme"
    if annees <= 8:
        return "Moyen terme"
    return "Long terme"


@dataclass
class Segment:
    texte: str
    debut: int  # position dans le texte complet
    phrase: Phrase


@dataclass
class _Trouve:
    categorie: str
    horizon: str
    montant: str
    source: str
    phrase_index: int


def _categories(segment_texte: str) -> list[tuple[str, int, int, bool]]:
    """Catégories présentes dans un morceau de texte : (nom, début, fin, fort)."""
    trouvees = []
    for nom, motif, fort in _CATEGORIES:
        if nom == "Préparer la retraite":
            for m in _RETRAITE_MINUSCULE.finditer(segment_texte):
                trouvees.append((nom, m.start(), m.end(), fort))
        for m in motif.finditer(segment_texte):
            trouvees.append((nom, m.start(), m.end(), fort))
    if not any(t[0] == "Préparer la retraite" for t in trouvees):
        for m in _REVENUS_FAIBLE.finditer(segment_texte):
            trouvees.append(("Revenus complémentaires", m.start(), m.end(), True))
    trouvees = [t for t in trouvees
                if not (RE_NEGATION_AVANT.search(segment_texte[max(0, t[1] - 40):t[1]])
                        or RE_DEJA_EN_PLACE.search(segment_texte[max(0, t[1] - 45):t[1]])
                        or RE_NEGATION_APRES.match(segment_texte, t[2]))]
    noms = {t[0] for t in trouvees}
    if "Revenus complémentaires" in noms:  # « revenus complémentaires pour la retraite »
        trouvees = [t for t in trouvees if t[0] != "Préparer la retraite"]
    return sorted(set(trouvees), key=lambda t: t[1])


def _decouper(phrase: Phrase) -> list[Segment]:
    """Coupe une phrase qui contient plusieurs objectifs (« … et … », « … + … »)."""
    cats = _categories(phrase.texte)
    coupures = [0]
    for (a_nom, _, a_fin, _f1), (b_nom, b_debut, _, _f2) in zip(cats, cats[1:]):
        if a_nom == b_nom:
            continue
        entre = phrase.texte[a_fin:b_debut]
        meilleure = None
        for m in re.finditer(r",\s*et\s|\s+et\s+|(?<!\d),(?!\d)\s*|\s\+\s|\s+puis\s+|\s+ainsi que\s+|\s+tout en\s+", entre):
            meilleure = m
        coupures.append(a_fin + meilleure.start() if meilleure else b_debut)
    coupures = sorted(set(coupures))
    morceaux = []
    for x, y in zip(coupures, coupures[1:] + [len(phrase.texte)]):
        morceaux.append(Segment(phrase.texte[x:y], phrase.debut + x, phrase))
    return morceaux


def _horizon(seg: str, age_client: int | None, categorie: str, depot: date) -> str:
    for motif, valeur in _HORIZON_MOTS:
        if motif.search(seg):
            return valeur
    m = RE_ANNEES.search(seg)
    if m and _nombre(m.group(1).lower()):
        a = _nombre(m.group(1).lower())
        b = _nombre((m.group(2) or "").lower()) or a
        return horizon_en_annees((a + b) / 2)
    m = RE_ANNEES_APPROX.search(seg)
    if m:
        return horizon_en_annees(_APPROX[m.group(1).lower()])
    m = RE_ANNEE_CIBLE.search(seg)
    if m:
        return horizon_en_annees(int(m.group(1)) - depot.year)
    if categorie == "Préparer la retraite":
        cible = RE_AGE_CIBLE.search(seg)
        if cible and age_client and int(cible.group(1)) > age_client:
            return horizon_en_annees(int(cible.group(1)) - age_client)
    return ""


def _montant_proche(texte: str, seg: Segment, position_cat: int) -> MontantTrouve | None:
    candidats = [m for m in trouver_montants(seg.texte) if not est_exclu(seg.texte, m)]
    if not candidats:
        return None
    return min(candidats, key=lambda m: abs(m.debut - position_cat))


RE_CELLULE_HORIZON = re.compile(r"terme|\bans?\b|ann[ée]es?|mois|\b20\d\d\b", re.IGNORECASE)
RE_CELLULE_MONTANT = re.compile(r"\d[\d\s.,]*\s*(?:k\s*)?(?:€|euros?|k\b|M€)|non (?:chiffr|d[ée]fini)|[àa] d[ée]finir|^[—-]$",
                                re.IGNORECASE)
RE_SEPARATEUR = re.compile(r"\s*\|\s*|\t+|\s{3,}")


def _entete(cellules: list[str]) -> list[str] | None:
    """« Objectif · Horizon · Montant envisagé » (dans n'importe quel ordre) -> ordre des colonnes."""
    ordre = []
    for c in cellules:
        c2 = c.strip().lower()
        if re.match(r"^objectifs?\b", c2):
            ordre.append("objectif")
        elif re.match(r"^horizons?\b", c2):
            ordre.append("horizon")
        elif re.match(r"^montants?\b", c2):
            ordre.append("montant")
        else:
            return None
    return ordre if sorted(ordre) == ["horizon", "montant", "objectif"] else None


def _rangee_valide(cases: dict[str, str]) -> bool:
    return (bool(cases["objectif"].strip()) and len(cases["objectif"]) <= 80
            and bool(RE_CELLULE_HORIZON.search(cases["horizon"])) and bool(RE_CELLULE_MONTANT.search(cases["montant"].strip())))


def objectifs_du_tableau(texte: str) -> list[dict[str, Champ]] | None:
    """Un tableau Objectif / Horizon / Montant, lu tel quel.

    Il arrive de deux façons : une cellule par ligne (PDF lu cellule par cellule), ou une ligne par
    rangée avec des séparateurs (« | », tabulation). None : pas de tableau.
    """
    lignes = [l.strip() for l in texte.split("\n")]
    for i in range(len(lignes)):
        # a) une cellule par ligne
        ordre = _entete(lignes[i:i + 3]) if i + 3 <= len(lignes) else None
        if ordre:
            rangees = []
            j = i + 3
            while j + 3 <= len(lignes):
                cases = dict(zip(ordre, lignes[j:j + 3]))
                if not _rangee_valide(cases):
                    break
                rangees.append(cases)
                j += 3
            if rangees:
                return _champs_tableau(rangees, lignes[i:j])
        # b) une ligne par rangée
        cellules = [c for c in RE_SEPARATEUR.split(lignes[i].strip("| ")) if c.strip()]
        ordre = _entete(cellules) if len(cellules) == 3 else None
        if ordre:
            rangees = []
            for l in lignes[i + 1:]:
                if l and re.fullmatch(r"[|\-:\s+]*", l):
                    continue  # ligne de séparation « |---|---| »
                cellules = [c for c in RE_SEPARATEUR.split(l.strip("| ")) if c.strip()]
                if len(cellules) != 3:
                    break
                cases = dict(zip(ordre, cellules))
                if not _rangee_valide(cases):
                    break
                rangees.append(cases)
            if rangees:
                return _champs_tableau(rangees, lignes[i:i + 1 + len(rangees)])
    return None


def _champs_tableau(rangees: list[dict[str, str]], source: list[str]) -> list[dict[str, Champ]]:
    """Un tableau dressé par le CGP : chaque case est reprise telle quelle (sûre)."""
    phrase = " · ".join(source)[:300]
    return [{k: Champ.trouve(" ".join(r[k].split()), SUR, phrase) for k in ("objectif", "horizon", "montant")}
            for r in rangees]


def trouver_objectifs(texte: str, liste: list[Phrase], depot: date) -> list[dict[str, Champ]]:
    tableau = objectifs_du_tableau(texte)
    if tableau is not None:
        return tableau  # le CGP a dressé la liste : on ne cherche pas d'autres objectifs dans le texte
    lignes = texte.split("\n")
    # Lignes rattachées à un titre « Objectifs : » / « Elle souhaite : »
    sous_titre: set[int] = set()
    for i, ligne in enumerate(lignes):
        if RE_TITRE_LISTE.search(ligne):
            retrait = len(ligne) - len(ligne.lstrip())
            est_puce = bool(RE_PUCE.match(ligne))
            for j in range(i + 1, len(lignes)):
                l2 = lignes[j]
                if not l2.strip():
                    break
                r2 = len(l2) - len(l2.lstrip())
                if r2 > retrait or (not est_puce and RE_PUCE.match(l2)):
                    sous_titre.add(j)
                else:
                    break

    age = RE_AGE.search(texte)  # âge du client (première mention « 48 ans »), cherché une seule fois
    age_client = int(age.group(1)) if age else None
    par_phrase: dict[int, list[_Trouve]] = {}
    trouves: list[_Trouve] = []
    dernier_montant_phrase: dict[int, MontantTrouve] = {}
    for idx, phrase in enumerate(liste):
        # Une intention (« souhaite », « veut »…) dans la phrase, ou une liste d'objectifs.
        intention = (bool(RE_INTENTION.search(phrase.texte)) or phrase.ligne in sous_titre
                     or bool(RE_LIGNE_OBJECTIFS.match(lignes[phrase.ligne])))
        montants_phrase = [m for m in trouver_montants(phrase.texte) if not est_exclu(phrase.texte, m)]
        if montants_phrase:
            dernier_montant_phrase[idx] = montants_phrase[-1]
        segments = _decouper(phrase)
        objectifs_phrase = []
        for seg in segments:
            cats = _categories(seg.texte)
            if not cats:
                continue
            retenues = [c for c in cats if c[3] or intention]
            if not retenues or RE_REFUS.search(seg.texte) or RE_MOTS_CLES.match(lignes[phrase.ligne]):
                continue
            nom, pos = retenues[0][0], retenues[0][1]
            montant = _montant_proche(texte, seg, pos)
            texte_montant = montant.texte() if montant else ""
            if not texte_montant and RE_CETTE_SOMME.search(seg.texte) and (idx - 1) in dernier_montant_phrase:
                texte_montant = dernier_montant_phrase[idx - 1].texte()
            t = _Trouve(nom, _horizon(seg.texte, age_client, nom, depot), texte_montant, phrase.texte, idx)
            trouves.append(t)
            objectifs_phrase.append(t)
        par_phrase[idx] = objectifs_phrase

        # « Il prévoit de verser 500 € par mois. » juste après un seul objectif sans montant
        sans_puce = RE_PUCE.sub("", phrase.texte, count=1)
        if not objectifs_phrase and montants_phrase and RE_SUITE_PRONOM.match(sans_puce):
            precedents = par_phrase.get(idx - 1, [])
            if len(precedents) == 1 and not precedents[0].montant:
                precedents[0].montant = montants_phrase[0].texte()

    # Regroupe les mentions d'un même objectif
    fusion: dict[str, _Trouve] = {}
    for t in trouves:
        if t.categorie not in fusion:
            fusion[t.categorie] = _Trouve(t.categorie, t.horizon, t.montant, t.source, t.phrase_index)
        else:
            f = fusion[t.categorie]
            f.horizon = f.horizon or t.horizon
            f.montant = f.montant or t.montant
    return [
        {
            "objectif": Champ.trouve(f.categorie, A_VERIFIER, f.source),
            "horizon": Champ.trouve(f.horizon, A_VERIFIER, f.source),
            "montant": Champ.trouve(f.montant, A_VERIFIER, f.source),
        }
        for f in fusion.values()
    ]
