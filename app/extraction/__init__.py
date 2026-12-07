"""Extraction des champs du compte rendu.

Utilisation :
    from app.extraction import lire_fichier, extracteur_par_defaut, Contexte
    texte = lire_fichier("compte_rendu.pdf")
    resultat = extracteur_par_defaut().extraire(texte, modele, Contexte(date_depot=date.today()))
"""

from .interface import A_COMPLETER, A_VERIFIER, SUR, Champ, Contexte, Extracteur, Resultat
from .lecture import LectureImpossible, lire_fichier, lire_octets, lire_texte_colle
from .regles import CATALOGUE, ExtracteurRegles


def extracteur_par_defaut() -> Extracteur:
    """Aujourd'hui l'extracteur par règles ; demain, éventuellement, une IA."""
    return ExtracteurRegles()


__all__ = [
    "A_COMPLETER", "A_VERIFIER", "SUR", "CATALOGUE", "Champ", "Contexte", "Extracteur", "ExtracteurRegles",
    "LectureImpossible", "Resultat", "extracteur_par_defaut", "lire_fichier", "lire_octets", "lire_texte_colle",
]
