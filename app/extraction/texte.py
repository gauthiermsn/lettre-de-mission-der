"""Outils de texte communs : nettoyage, découpage en phrases, comparaison sans accents."""

from __future__ import annotations

import bisect
import re
import unicodedata
from dataclasses import dataclass


def normaliser(texte: str) -> str:
    """Uniformise espaces, apostrophes, tirets invisibles et fins de ligne."""
    t = texte.replace("\r\n", "\n").replace("\r", "\n")
    t = t.replace("­", "-")  # tiret « invisible » produit par certains PDF
    t = t.replace(" ", " ").replace(" ", " ").replace(" ", " ")
    t = t.replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    t = re.sub(r"[ \t]+", " ", t)
    return t


def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def cle(s: str) -> str:
    """Forme simplifiée pour comparer : minuscules, sans accents."""
    return sans_accents(s).lower().strip()


# Abréviations suivies d'un point qui ne terminent pas une phrase.
_ABREVIATIONS = re.compile(
    r"(?:\b(?:M|Mme|Mlle|Mr|Me|Dr|St|av|bd|pl|env|janv|févr|fevr|sept|oct|nov|déc|dec|avr|juil|tél|tel|n°|cf)\.)$",
    re.IGNORECASE,
)


@dataclass
class Phrase:
    texte: str
    debut: int  # position dans le texte complet
    fin: int
    ligne: int  # numéro de ligne


class ListePhrases(list):
    """Liste de phrases qui garde les positions de début, pour retrouver vite une phrase."""

    @property
    def debuts(self) -> list[int]:
        if getattr(self, "_debuts", None) is None or len(self._debuts) != len(self):
            self._debuts = [p.debut for p in self]
        return self._debuts


def phrases(texte: str) -> ListePhrases:
    """Découpe en phrases : par ligne, puis après . ! ? ; (sauf abréviations)."""
    resultat = ListePhrases()
    position = 0
    for numero, ligne in enumerate(texte.split("\n")):
        debut_ligne = position
        position += len(ligne) + 1
        if not ligne.strip():
            continue
        morceau_debut = 0
        for m in re.finditer(r"[.!?;](?=\s+\S)", ligne):
            avant = ligne[morceau_debut : m.end()]
            if m.group() == "." and _ABREVIATIONS.search(avant):
                continue
            _ajouter(resultat, ligne, morceau_debut, m.end(), debut_ligne, numero)
            morceau_debut = m.end()
        _ajouter(resultat, ligne, morceau_debut, len(ligne), debut_ligne, numero)
    return resultat


def _ajouter(resultat, ligne, a, b, debut_ligne, numero):
    brut = ligne[a:b]
    gauche = len(brut) - len(brut.lstrip())
    t = brut.strip()
    if t:
        resultat.append(Phrase(t, debut_ligne + a + gauche, debut_ligne + a + gauche + len(t), numero))


def phrase_a(liste: list[Phrase], position: int) -> Phrase | None:
    """La phrase qui contient cette position (recherche par dichotomie)."""
    debuts = liste.debuts if isinstance(liste, ListePhrases) else [p.debut for p in liste]
    i = bisect.bisect_right(debuts, position) - 1 if liste else -1
    if i >= 0 and position < liste[i].fin + 1:
        return liste[i]
    return None


def ligne_autour(texte: str, debut: int, fin: int, rayon: int = 200) -> tuple[str, str]:
    """Ce qui précède et ce qui suit, sur la même ligne (au plus `rayon` caractères)."""
    gauche = texte.rfind("\n", max(0, debut - rayon), debut) + 1 or max(0, debut - rayon)
    gauche = max(gauche, debut - rayon)
    droite = texte.find("\n", fin, fin + rayon)
    if droite == -1:
        droite = min(len(texte), fin + rayon)
    return texte[gauche:debut], texte[fin:droite]
