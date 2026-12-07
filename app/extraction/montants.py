"""Repérage des montants : 150 000 €, 150k, 150 K€, 1,2 M€, 300 €/mois,
500 EUR par mois, cent cinquante mille euros…"""

from __future__ import annotations

import re
from dataclasses import dataclass

_NOMBRE = r"(\d{1,3}(?:[ .]\d{3})+|\d+(?:,\d+)?)"
RE_MONTANT = re.compile(
    _NOMBRE + r"\s*(?:"
    r"(?P<k>[kK])(?![a-zA-Z])\s*(?:€|euros?\b|eur\b)?"
    r"|(?P<m>M\s*(?:€|d'euros|euros?\b)|millions?\s*(?:€|d'euros|euros?\b)?)"
    r"|(?P<e>€|euros?\b|eur\b)"
    r")",
    re.IGNORECASE,
)
_UNITES = {
    "zéro": 0, "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
    "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13,
    "quatorze": 14, "quinze": 15, "seize": 16, "vingt": 20, "vingts": 20, "trente": 30,
    "quarante": 40, "cinquante": 50, "soixante": 60,
}
_MOTS = "|".join(list(_UNITES) + ["cent", "cents", "mille", "million", "millions", "et"])
RE_LETTRES = re.compile(rf"\b((?:(?:{_MOTS})[\s-]+)+)(?:d'\s*)?(euros?|€)", re.IGNORECASE)
RE_PERIODE = re.compile(r"\s*(?:/|par|chaque)\s*(mois|an|année)\b|\s*(mensuels?|annuels?)\b", re.IGNORECASE)

# Montants qui ne sont pas des objectifs (impôt payé, prix de vente, patrimoine…).
_EXCLU_AVANT = re.compile(r"(paie|paye|payé|gagne|salaire|patrimoine|vendu\b.*\bpour|TMI)\W*(\w+\W+){0,3}$",
                          re.IGNORECASE)
_EXCLU_APRES = re.compile(r"\s*(d'imp[ôo]ts?|d'IR\b|d'IFI\b|de taxe|d'imposition|de salaire|de revenus? (annuels?|mensuels?)|de patrimoine)",
                          re.IGNORECASE)


@dataclass
class MontantTrouve:
    valeur: int
    periode: str  # "", "mois" ou "an"
    debut: int
    fin: int

    def texte(self) -> str:
        s = f"{self.valeur:,}".replace(",", " ") + " €"
        return s + (f"/{self.periode}" if self.periode else "")


def _lettres_en_nombre(mots: str) -> int | None:
    total, courant = 0, 0
    for mot in re.split(r"[\s-]+", mots.lower().strip()):
        if not mot or mot == "et":
            continue
        if mot in _UNITES:
            v = _UNITES[mot]
            if v == 20 and 1 <= courant % 100 <= 9:  # quatre-vingt
                courant = courant - courant % 100 + (courant % 100) * 20
            else:
                courant += v
        elif mot in ("cent", "cents"):
            courant = (courant or 1) * 100
        elif mot == "mille":
            total += (courant or 1) * 1000
            courant = 0
        elif mot in ("million", "millions"):
            total += (courant or 1) * 1_000_000
            courant = 0
        else:
            return None
    n = total + courant
    return n or None


def _periode(texte: str, fin: int) -> tuple[str, int]:
    m = RE_PERIODE.match(texte, fin)
    if not m:
        return "", fin
    mot = (m.group(1) or m.group(2)).lower()
    return ("mois" if mot.startswith(("mois", "mensuel")) else "an"), m.end()


def trouver_montants(texte: str) -> list[MontantTrouve]:
    trouves: list[MontantTrouve] = []
    for m in RE_MONTANT.finditer(texte):
        brut = m.group(1)
        if re.fullmatch(r"\d{1,3}(?:[ .]\d{3})+", brut):
            n = float(re.sub(r"[ .]", "", brut))
        else:
            n = float(brut.replace(",", "."))
        if m.group("k"):
            n *= 1_000
        elif m.group("m"):
            n *= 1_000_000
        periode, fin = _periode(texte, m.end())
        trouves.append(MontantTrouve(int(round(n)), periode, m.start(), fin))
    for m in RE_LETTRES.finditer(texte):
        n = _lettres_en_nombre(m.group(1))
        if n and n >= 100:
            periode, fin = _periode(texte, m.end())
            trouves.append(MontantTrouve(n, periode, m.start(), fin))
    return sorted(trouves, key=lambda t: t.debut)


def est_exclu(texte: str, montant: MontantTrouve) -> bool:
    avant = texte[max(0, montant.debut - 40) : montant.debut]
    avant = avant.split("\n")[-1]
    return bool(_EXCLU_AVANT.search(avant) or _EXCLU_APRES.match(texte, montant.fin))
