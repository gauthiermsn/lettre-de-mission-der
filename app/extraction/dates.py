"""Repérage des dates en français, par regex (rapide, sans bibliothèque).

Formats reconnus : 12/11/2026, 12/11/26, 12/11, 12.11.2026, 12-11-2026,
12 novembre 2026, 12 nov., mardi 12 novembre, 1er décembre,
aujourd'hui, ce jour, ce matin, hier, avant-hier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

MOIS = {
    "janvier": 1, "janv": 1, "jan": 1,
    "février": 2, "fevrier": 2, "févr": 2, "fevr": 2, "fév": 2, "fev": 2,
    "mars": 3, "avril": 4, "avr": 4, "mai": 5, "juin": 6,
    "juillet": 7, "juil": 7, "août": 8, "aout": 8,
    "septembre": 9, "sept": 9, "sep": 9, "octobre": 10, "oct": 10,
    "novembre": 11, "nov": 11, "décembre": 12, "decembre": 12, "déc": 12, "dec": 12,
}
NOMS_MOIS = ["", "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
             "août", "septembre", "octobre", "novembre", "décembre"]
_JOURS = r"lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche"
_MOIS_RE = "|".join(sorted(MOIS, key=len, reverse=True))

RE_NUMERIQUE = re.compile(r"(?<![\d/.-])(\d{1,2})([/.-])(\d{1,2})(?:\2(\d{4}|\d{2}))?(?![\d/])")
RE_TEXTE = re.compile(
    rf"\b(?:(?:{_JOURS})\s+)?(1er|premier|\d{{1,2}})\s+({_MOIS_RE})\b\.?(?:\s+(\d{{4}}))?",
    re.IGNORECASE,
)
RE_RELATIF = re.compile(r"\b(avant-hier|hier|aujourd'hui|ce jour|ce matin|cet après-midi|ce midi|ce soir)\b",
                        re.IGNORECASE)
_DECALAGE = {"avant-hier": 2, "hier": 1}


@dataclass
class DateTrouvee:
    valeur: date
    debut: int
    fin: int
    annee_ecrite: bool   # l'année figure dans le texte
    relative: bool       # « hier », « ce matin »…
    texte: str


def _annee_probable(jour: int, mois: int, depot: date) -> date | None:
    try:
        d = date(depot.year, mois, jour)
    except ValueError:
        return None
    if d > depot + timedelta(days=60):  # une date sans année est presque toujours passée ou proche
        d = date(depot.year - 1, mois, jour) if not (mois == 2 and jour == 29) else d
    return d


def trouver_dates(texte: str, depot: date) -> list[DateTrouvee]:
    trouvees: list[DateTrouvee] = []

    for m in RE_NUMERIQUE.finditer(texte):
        j, sep, mo, an = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)
        if not (1 <= j <= 31 and 1 <= mo <= 12):
            continue
        if an is None:
            # Sans année : « 12/11 », ou « 20.11 » (deux chiffres de chaque côté) ; jamais « 2-3 ans ».
            point_ok = sep == "." and len(m.group(1)) == 2 and len(m.group(3)) == 2
            if not (sep == "/" or point_ok) or re.match(r"\s*ans?\b", texte[m.end():m.end() + 6]):
                continue
            d = _annee_probable(j, mo, depot)
        else:
            annee = int(an) + (2000 if len(an) == 2 else 0)
            try:
                d = date(annee, mo, j)
            except ValueError:
                d = None
        if d:
            trouvees.append(DateTrouvee(d, m.start(), m.end(), an is not None, False, m.group()))

    for m in RE_TEXTE.finditer(texte):
        jour = 1 if m.group(1).lower() in ("1er", "premier") else int(m.group(1))
        mois = MOIS[m.group(2).lower()]
        if m.group(3):
            try:
                d = date(int(m.group(3)), mois, jour)
            except ValueError:
                continue
        else:
            d = _annee_probable(jour, mois, depot)
        if d:
            trouvees.append(DateTrouvee(d, m.start(), m.end(), bool(m.group(3)), False, m.group()))

    for m in RE_RELATIF.finditer(texte):
        mot = m.group(1).lower()
        d = depot - timedelta(days=_DECALAGE.get(mot, 0))
        trouvees.append(DateTrouvee(d, m.start(), m.end(), False, True, m.group()))

    trouvees.sort(key=lambda t: t.debut)
    return trouvees


def formater(d: date) -> str:
    jour = "1er" if d.day == 1 else str(d.day)
    return f"{jour} {NOMS_MOIS[d.month]} {d.year}"
