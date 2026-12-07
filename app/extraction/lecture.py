"""Lecture du compte rendu : .txt, .docx, .pdf ou texte collé.

Un fichier illisible ne fait jamais planter l'application : on lève
LectureImpossible avec un message clair, que l'écran affichera.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import docx  # python-docx
from docx.table import Table
from docx.text.paragraph import Paragraph
import pymupdf  # PyMuPDF

from .texte import normaliser

TAILLE_MAX = 20 * 1024 * 1024  # 20 Mo
FORMATS = ".pdf, .docx ou .txt"


class LectureImpossible(Exception):
    """Le compte rendu n'a pas pu être lu ; le message est destiné au CGP."""


def lire_fichier(chemin: str | Path) -> str:
    chemin = Path(chemin)
    try:
        donnees = chemin.read_bytes()
    except OSError:
        raise LectureImpossible(f"Le fichier « {chemin.name} » n'a pas pu être ouvert.")
    return lire_octets(donnees, chemin.name)


def lire_texte_colle(texte: str) -> str:
    texte = normaliser(texte or "")
    if not texte.strip():
        raise LectureImpossible("Le texte collé est vide.")
    return texte


def lire_octets(donnees: bytes, nom: str) -> str:
    extension = Path(nom).suffix.lower()
    if len(donnees) > TAILLE_MAX:
        raise LectureImpossible(f"Le fichier « {nom} » est trop lourd (plus de 20 Mo).")
    if not donnees:
        raise LectureImpossible(f"Le fichier « {nom} » est vide.")

    lecteurs = {".txt": _lire_txt, ".docx": _lire_docx, ".pdf": _lire_pdf}
    lecteur = lecteurs.get(extension)
    if lecteur is None:
        raise LectureImpossible(
            f"Le format « {extension or 'sans extension'} » n'est pas pris en charge. "
            f"Utilisez un fichier {FORMATS}, ou collez le texte."
        )
    try:
        texte = lecteur(donnees)
    except LectureImpossible:
        raise
    except Exception:
        raise LectureImpossible(
            f"Le fichier « {nom} » n'a pas pu être lu (fichier abîmé ou protégé ?). "
            "Vous pouvez coller le texte à la place."
        )
    texte = normaliser(texte)
    if len(texte.strip()) < 10:
        raise LectureImpossible(
            f"Le fichier « {nom} » ne contient pas de texte lisible "
            "(c'est peut-être un scan). Vous pouvez coller le texte à la place."
        )
    return texte


def _lire_txt(donnees: bytes) -> str:
    if b"\x00" in donnees[:4000]:
        raise LectureImpossible("Ce fichier .txt n'est pas un fichier texte.")
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            return donnees.decode(encodage)
        except UnicodeDecodeError:
            continue
    return donnees.decode("utf-8", errors="replace")


def _lire_docx(donnees: bytes) -> str:
    document = docx.Document(io.BytesIO(donnees))
    lignes: list[str] = []
    # Paragraphes et tableaux, dans l'ordre du document.
    for bloc in document.element.body.iterchildren():
        balise = bloc.tag.rsplit("}", 1)[-1]
        if balise == "p":
            paragraphe = Paragraph(bloc, document)
            texte = paragraphe.text
            style = (paragraphe.style.name if paragraphe.style is not None else "") or ""
            if texte.strip() and style.lower().startswith("list"):
                texte = "• " + texte
            lignes.append(texte)
        elif balise == "tbl":
            tableau = Table(bloc, document)
            for rangee in tableau.rows:
                cellules: list[str] = []
                for cellule in rangee.cells:  # les cellules fusionnées reviennent plusieurs fois
                    t = cellule.text.strip()
                    if t and (not cellules or cellules[-1] != t):
                        cellules.append(t)
                lignes.append(" : ".join(cellules))
    return "\n".join(lignes)


def _lire_pdf(donnees: bytes) -> str:
    with pymupdf.open(stream=donnees, filetype="pdf") as document:
        if document.needs_pass:
            raise LectureImpossible("Ce PDF est protégé par un mot de passe. Collez le texte à la place.")
        return _recoller_lignes("\n".join(page.get_text() for page in document))


def _recoller_lignes(texte: str) -> str:
    """Dans un PDF, une phrase est souvent coupée par un retour à la ligne : on la recolle
    quand la ligne ne finit pas par une ponctuation et que la suivante commence en minuscule."""
    lignes = texte.split("\n")
    resultat: list[str] = []
    for ligne in lignes:
        if (resultat and resultat[-1].strip() and ligne[:1].islower()
                and not re.search(r"[.:;!?]\s*$", resultat[-1])):
            resultat[-1] = resultat[-1].rstrip() + " " + ligne.lstrip()
        else:
            resultat.append(ligne)
    return "\n".join(resultat)
