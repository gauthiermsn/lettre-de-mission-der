"""Repérage du client : civilité, prénom, nom.

Principe : on relève toutes les personnes citées, on écarte le conseiller,
le cabinet, les notaires et les proches (épouse, père…), puis on garde la
personne la mieux placée (« Client : », « rendez-vous avec », première citée…).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .interface import A_VERIFIER, SUR, Champ
from .texte import cle, ligne_autour, phrase_a, Phrase


def _charger_prenoms() -> dict[str, str]:
    genres: dict[str, str] = {}
    genre = "x"
    for ligne in (Path(__file__).parent / "prenoms.txt").read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith("["):
            genre = ligne.strip("[]")
            continue
        genres[cle(ligne)] = genre
    return genres


PRENOMS = _charger_prenoms()  # chargé une seule fois, au démarrage

_LETTRE = "A-Za-zÀ-ÖØ-öø-ÿ"
RE_MOT = re.compile(rf"[{_LETTRE}][{_LETTRE}'-]*")
RE_TITRE = re.compile(r"\b(M\.|Mr\.?|Monsieur|Mme\.?|Madame|Mlle\.?|Mademoiselle)(?=\s)", re.IGNORECASE)
RE_TITRE_EXCLU = re.compile(r"\b(Me|Maître|Maitre|Dr\.?|Docteur)(?=\s+[A-ZÀ-Ý])")
RE_TITRE_APRES = re.compile(r"\s*\(\s*(M\.|Mr\.?|Monsieur|Mme\.?|Madame|Mlle\.?)\s*\)", re.IGNORECASE)
RE_ETIQUETTE = re.compile(
    r"\b(clients?|clientes?|participants?|présents?|avec|vu|vue|reçue?|rencontrée?)\s*:?[ \t]+", re.IGNORECASE)
RE_CHAMP_NOM = re.compile(r"^[ \t•\-*]*nom(?: de famille)?\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
RE_CHAMP_PRENOM = re.compile(r"^[ \t•\-*]*prénom\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
RE_CHAMP_CIVILITE = re.compile(r"^[ \t•\-*]*civilité\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)

PARTICULES = {"de", "du", "des", "d'", "le", "la", "van", "von", "da", "di", "del", "ben", "el"}
MOTS_VIDES = {
    "il", "elle", "ils", "elles", "le", "la", "les", "un", "une", "des", "et", "ou", "a", "à", "au", "aux",
    "pour", "avec", "dans", "sur", "son", "sa", "ses", "leur", "de", "du", "ce", "cet", "cette", "qui",
    "rdv", "der", "client", "cliente", "objectif", "objectifs", "date", "mail", "email", "e-mail", "tel",
    "né", "née", "ans", "est", "a", "en", "par", "pas", "souhaite", "veut", "madame", "monsieur", "mme", "m",
    "résumé", "notes", "points", "actions", "détails", "situation", "fiscalité", "retraite", "contact",
    "bonjour", "bonsoir", "salut", "merci", "cordialement", "cher", "chère", "objet", "coucou",
}
_VOIES = r"rue|av\.?|avenue|bd|boulevard|place|pl\.|allée|chemin|impasse|quai|square|cours|route|passage"
RE_APRES_VOIE = re.compile(rf"\b(?:{_VOIES})\s+(?:de\s+|du\s+|des\s+|de\s+la\s+|d')?$", re.IGNORECASE)

_PROCHES = (r"épouse|époux|mari|conjointe?|femme|compagne|compagnon|concubine?|père|mère|fils|fille|frère|"
            r"s(?:œ|oe)ur|notaire|expert-comptable|comptable|avocate?|banquier|banquière|associée?|"
            r"grand-mère|grand-père|beau-père|belle-mère|enfants?")
RE_PROCHE_AVANT = re.compile(rf"(?:\b(?:{_PROCHES})|mariée? (?:à|avec)|pacsée? avec)\s*(?:de|d'|du|:|,)?\s*$",
                             re.IGNORECASE)
RE_PROCHE_APRES = re.compile(
    rf"^\s*[,(]?\s*(?:(?:son|sa|leur)\s+(?:{_PROCHES})|pas client|conseill|notaire)", re.IGNORECASE)
RE_CLIENT_AVANT = re.compile(r"\bclientes?\s*:?\s*$|\bclients?\s*:?\s*$", re.IGNORECASE)
RE_CLIENT_APRES = re.compile(r"^\s*\(\s*clientes?\s*\)|^\s*\(\s*clients?\s*\)", re.IGNORECASE)
RE_RDV_AVANT = re.compile(r"\b(?:rdv|rendez-vous|réunion|entretien|vue?|reçue?|rencontrée?|avec|compte[ -]rendu)\b[^.]*$",
                          re.IGNORECASE)

CIVILITES = {"m.": "Monsieur", "mr": "Monsieur", "mr.": "Monsieur", "monsieur": "Monsieur",
             "mme": "Madame", "mme.": "Madame", "madame": "Madame", "mlle": "Madame", "mlle.": "Madame",
             "mademoiselle": "Madame"}


def est_prenom(mot: str) -> bool:
    c = cle(mot)
    return c in PRENOMS or ("-" in c and all(p in PRENOMS for p in c.split("-")))


def genre(prenom: str) -> str:
    c = cle(prenom)
    if c in PRENOMS:
        return PRENOMS[c]
    return PRENOMS.get(c.split("-")[0], "")


def _majuscule(mot: str) -> bool:
    return mot[:1].isupper()


@dataclass
class Mention:
    mots: list[str]
    debut: int
    fin: int
    civilite: str = ""
    exclue: bool = False
    prenom: str = ""
    nom: str = ""
    certain: bool = False  # ordre prénom / nom sans ambiguïté
    score: int = 0
    client: bool = False
    rdv: bool = False
    proche: bool = False


@dataclass
class Groupe:
    nom: str
    prenom: str
    mentions: list[Mention] = field(default_factory=list)

    @property
    def score(self) -> int:
        return sum(m.score for m in self.mentions) + min(len(self.mentions), 4)

    @property
    def premiere(self) -> int:
        return min(m.debut for m in self.mentions)


def _lire_nom(texte: str, pos: int, souple: bool) -> tuple[list[str], int]:
    """Lit jusqu'à 4 mots qui ressemblent à un nom de personne, à partir de pos."""
    mots: list[str] = []
    fin = pos
    i = pos
    while len(mots) < 5:
        j = i
        while j < len(texte) and texte[j] == " ":
            j += 1
        if mots and j == i:  # les mots doivent être séparés par une espace
            break
        m = RE_MOT.match(texte, j)
        if not m:
            break
        mot = m.group()
        suivant = RE_MOT.match(texte, m.end() + 1) if m.end() < len(texte) and texte[m.end()] == " " else None
        c = cle(mot)
        if mots and c in PARTICULES and _particules_puis_nom(texte, m.end()):
            mots.append(mot.lower())
        elif c in MOTS_VIDES:
            break
        elif _majuscule(mot):
            mots.append(mot)
        elif souple and (est_prenom(mot) or (mots and est_prenom(mots[-1]))
                         or (suivant and est_prenom(suivant.group()))):
            mots.append(mot)
        else:
            break
        i = fin = m.end()
    while mots and cle(mots[-1]) in PARTICULES:
        mots.pop()
    return mots, fin


def _particules_puis_nom(texte: str, pos: int) -> bool:
    """Après une particule (« de »), d'autres particules éventuelles puis un mot en majuscule (« la Tour »)."""
    for _ in range(3):
        m = re.match(rf" ([{_LETTRE}][{_LETTRE}'-]*)", texte[pos:pos + 40])
        if not m:
            return False
        if _majuscule(m.group(1)):
            return True
        if cle(m.group(1)) not in PARTICULES:
            return False
        pos += m.end()
    return False


def _decouper(m: Mention) -> None:
    """Sépare prénom et nom ; note si l'ordre est certain."""
    mots = m.mots
    if len(mots) == 1:
        m.nom, m.certain = mots[0], True
        return
    premier, dernier = est_prenom(mots[0]), est_prenom(mots[-1])
    if premier and not (dernier and len(mots) == 2):
        k = 1
        while k < len(mots) - 1 and est_prenom(mots[k]) and _majuscule(mots[k]) and cle(mots[k]) not in PARTICULES:
            k += 1
        m.prenom, m.nom, m.certain = " ".join(mots[:k]), " ".join(mots[k:]), True
    elif dernier and not premier:
        m.prenom, m.nom, m.certain = mots[-1], " ".join(mots[:-1]), True
    elif mots[0].isupper() and not mots[-1].isupper():
        m.prenom, m.nom, m.certain = mots[-1], " ".join(mots[:-1]), True
    elif mots[-1].isupper() and not mots[0].isupper():
        m.prenom, m.nom, m.certain = mots[0], " ".join(mots[1:]), True
    else:
        m.prenom, m.nom, m.certain = mots[0], " ".join(mots[1:]), False


def _chevauche(m: Mention, occupe: set[int]) -> bool:
    """Vrai si cette mention recouvre une mention déjà relevée (positions déjà occupées)."""
    return any(i in occupe for i in range(m.debut, m.fin))


def relever_mentions(texte: str, conseiller: str, cabinet: str) -> list[Mention]:
    mentions: list[Mention] = []

    # 1. Après un titre : M., Mme, Monsieur…
    for t in RE_TITRE.finditer(texte):
        mots, fin = _lire_nom(texte, t.end(), souple=True)
        if mots:
            civ = CIVILITES.get(t.group(1).lower(), "")
            mentions.append(Mention(mots, t.start(), fin, civilite=civ))
    for t in RE_TITRE_EXCLU.finditer(texte):  # notaire, médecin…
        mots, fin = _lire_nom(texte, t.end(), souple=False)
        if mots:
            mentions.append(Mention(mots, t.start(), fin, exclue=True))
    occupe = {i for m in mentions for i in range(m.debut, m.fin)}

    # 2. Après une étiquette : « Client : », « rendez-vous avec », « Participants : »…
    for e in RE_ETIQUETTE.finditer(texte):
        pos = e.end()
        while True:
            if RE_TITRE.match(texte, pos) or RE_TITRE_EXCLU.match(texte, pos):
                break
            mots, fin = _lire_nom(texte, pos, souple=True)
            if len(mots) < 2 or not (any(est_prenom(x) for x in mots) or all(_majuscule(x) for x in mots
                                                                               if cle(x) not in PARTICULES)):
                break
            m = Mention(mots, pos, fin)
            if not _chevauche(m, occupe):
                mentions.append(m)
                occupe.update(range(m.debut, m.fin))
            suite = re.match(r"\s*(?:\([^)]*\))?\s*,\s*", texte[fin:])  # liste « A, B, C »
            if not suite or e.group(1).lower() not in ("participants", "participant", "présents", "présent"):
                break
            pos = fin + suite.end()

    # 3. Suites de mots en majuscule contenant un prénom connu (« Camille Nguyen a expliqué »)
    # (on part du premier mot de la suite : « GIRAUD Bernard » comme « Bernard Giraud »)
    for m0 in re.finditer(rf"(?<![{_LETTRE}'@.-])[A-ZÀ-Ý][{_LETTRE}'-]*(?: (?:[a-z']+ ){{0,2}}[A-ZÀ-Ý][{_LETTRE}'-]*)+",
                          texte):
        if not any(est_prenom(x) for x in m0.group().split()):
            continue
        avant, _ = ligne_autour(texte, m0.start(), m0.start())
        if RE_APRES_VOIE.search(avant):
            continue
        mots, fin = _lire_nom(texte, m0.start(), souple=False)
        if len(mots) >= 2 and any(est_prenom(x) for x in mots):
            m = Mention(mots, m0.start(), fin)
            if not _chevauche(m, occupe):
                mentions.append(m)
                occupe.update(range(m.debut, m.fin))

    # Analyse de chaque mention
    exclus = {cle(x) for x in re.findall(rf"[{_LETTRE}'-]+", conseiller + " " + cabinet)}
    nom_conseiller = {cle(x) for x in re.findall(rf"[{_LETTRE}'-]+", conseiller)}
    for m in mentions:
        _decouper(m)
        apres_titre = RE_TITRE_APRES.match(texte, m.fin)
        if apres_titre and not m.civilite:
            m.civilite = CIVILITES.get(apres_titre.group(1).lower(), "")
        cles = {cle(x) for x in m.mots if cle(x) not in PARTICULES}
        if cles <= exclus or (cle(m.nom) in nom_conseiller and m.nom):
            m.exclue = True
        avant, apres = ligne_autour(texte, m.debut, m.fin)
        avant = avant[-60:]
        if RE_PROCHE_AVANT.search(avant) or RE_PROCHE_APRES.match(apres):
            m.proche = True
            m.score -= 6
        if RE_CLIENT_AVANT.search(avant) or RE_CLIENT_APRES.match(apres):
            m.client = True
            m.score += 3
        if RE_RDV_AVANT.search(avant):
            m.rdv = True
            m.score += 2
        if m.civilite:
            m.score += 1
    return [m for m in mentions if not m.exclue]


def grouper(mentions: list[Mention]) -> list[Groupe]:
    groupes: list[Groupe] = []
    completes = sorted([m for m in mentions if m.prenom], key=lambda m: m.debut)
    seules = [m for m in mentions if not m.prenom]
    for m in completes:
        g = next((g for g in groupes if cle(g.nom) == cle(m.nom) and cle(g.prenom) == cle(m.prenom)), None)
        if g is None:
            groupes.append(Groupe(m.nom, m.prenom, [m]))
        else:
            g.mentions.append(m)
    for m in seules:  # « M. Dupont » : on rattache au bon membre de la famille
        candidats = [g for g in groupes if cle(g.nom) == cle(m.nom)]
        if m.civilite and len(candidats) > 1:
            voulu = "m" if m.civilite == "Monsieur" else "f"
            filtres = [g for g in candidats if genre(g.prenom) == voulu]
            candidats = filtres or candidats
        if candidats:
            min(candidats, key=lambda g: g.premiere).mentions.append(m)
        else:
            groupes.append(Groupe(m.nom, "", [m]))
    return groupes


@dataclass
class Identite:
    civilite: Champ
    prenom: Champ
    nom: Champ


def _joli_prenom(p: str) -> str:
    return " ".join("-".join(x[:1].upper() + x[1:].lower() for x in mot.split("-")) for mot in p.split())


def _source(liste: list[Phrase], m: Mention) -> str:
    p = phrase_a(liste, m.debut)
    return p.texte if p else ""


def identifier_client(texte: str, liste: list[Phrase], conseiller: str, cabinet: str) -> Identite:
    # Champs étiquetés « Nom : », « Prénom : », « Civilité : » (fiches, tableaux)
    champ_nom, champ_prenom = RE_CHAMP_NOM.search(texte), RE_CHAMP_PRENOM.search(texte)
    champ_civ = RE_CHAMP_CIVILITE.search(texte)
    if champ_nom and champ_prenom:
        nom = _lire_nom(champ_nom.group(1), 0, souple=True)[0]
        prenom = _lire_nom(champ_prenom.group(1), 0, souple=True)[0]
        if nom and prenom:
            p, n = " ".join(prenom), " ".join(nom)
            civ = (_civilite_champ(champ_civ, liste, texte) if champ_civ
                   else _civilite_devinee(p, texte, liste, champ_prenom.start()))
            return Identite(civ,
                            Champ.trouve(_joli_prenom(p), SUR, champ_prenom.group(0)),
                            Champ.trouve(n.upper(), SUR, champ_nom.group(0)))

    groupes = [g for g in grouper(relever_mentions(texte, conseiller, cabinet)) if g.prenom]
    if not groupes:
        return Identite(Champ(), Champ(), Champ())
    premiers = sorted(groupes, key=lambda g: g.premiere)
    bonus = {id(g): 0 for g in groupes}
    for g in premiers:
        if not any(m.proche for m in g.mentions):
            bonus[id(g)] = 2  # la première personne citée (hors proches) est souvent le client
            break
    classes = sorted(groupes, key=lambda g: (g.score + bonus[id(g)], -g.premiere), reverse=True)
    meilleur = classes[0]
    ecart = (meilleur.score + bonus[id(meilleur)]) - (
        classes[1].score + bonus[id(classes[1])] if len(classes) > 1 else -99)
    etiquette_client = any(m.client for m in meilleur.mentions)
    etiquette_rdv = any(m.rdv for m in meilleur.mentions)
    sur = (etiquette_client or len(groupes) == 1 or (etiquette_rdv and ecart >= 4)) and ecart > 0
    complete = next(m for m in meilleur.mentions if m.prenom)
    certain = all(m.certain for m in meilleur.mentions if m.prenom)
    confiance = SUR if (sur and certain) else A_VERIFIER
    source = _source(liste, complete)

    # Civilité : titre écrit devant le nom complet du client, sinon déduite (à vérifier).
    civilites = {m.civilite for m in meilleur.mentions if m.civilite and m.prenom}
    if champ_civ:
        civ = _civilite_champ(champ_civ, liste, texte)
    elif len(civilites) == 1:
        m_civ = next(m for m in meilleur.mentions if m.civilite and m.prenom)
        civ = Champ.trouve(civilites.pop(), SUR if sur else A_VERIFIER, _source(liste, m_civ))
    else:
        civ = _civilite_devinee(meilleur.prenom, texte, liste, complete.debut)

    return Identite(civ,
                    Champ.trouve(_joli_prenom(meilleur.prenom), confiance, source),
                    Champ.trouve(meilleur.nom.upper(), confiance, source))


def _civilite_champ(m: re.Match | None, liste, texte) -> Champ:
    if not m:
        return Champ()
    v = CIVILITES.get(cle(m.group(1)).split()[0] if m.group(1).split() else "", "")
    return Champ.trouve(v, SUR, m.group(0)) if v else Champ()


def _civilite_devinee(prenom: str, texte: str, liste, position: int) -> Champ:
    g = genre(prenom)
    source = (phrase_a(liste, position).texte if phrase_a(liste, position) else "")
    if g in ("m", "f"):
        return Champ.trouve("Monsieur" if g == "m" else "Madame", A_VERIFIER, source)
    elle = len(re.findall(r"\b[Ee]lle\b", texte))
    il = len(re.findall(r"\b[Ii]l\b", texte))
    if elle != il:
        return Champ.trouve("Madame" if elle > il else "Monsieur", A_VERIFIER, source)
    return Champ()
