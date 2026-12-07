"""Trouver la police du modèle pour écrire les passages « avec la même police ».

1. Si le PDF contient la police complète : on la réutilise telle quelle.
2. Sinon (police embarquée « en partie », cas le plus courant) : on prend la même police
   installée sur l'ordinateur (Arial, Calibri, Times New Roman…).
3. Sinon : Helvetica (ou Times), et l'écran le signale.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

# famille -> fichiers (normal, gras, italique, gras italique) dans C:\Windows\Fonts
FAMILLES = {
    "arial": ("arial", "arialbd", "ariali", "arialbi"),
    "helvetica": ("arial", "arialbd", "ariali", "arialbi"),
    "liberationsans": ("arial", "arialbd", "ariali", "arialbi"),
    "timesnewroman": ("times", "timesbd", "timesi", "timesbi"),
    "times": ("times", "timesbd", "timesi", "timesbi"),
    "calibri": ("calibri", "calibrib", "calibrii", "calibriz"),
    "cambria": ("cambria", "cambriab", "cambriai", "cambriaz"),
    "verdana": ("verdana", "verdanab", "verdanai", "verdanaz"),
    "tahoma": ("tahoma", "tahomabd", "tahoma", "tahomabd"),
    "georgia": ("georgia", "georgiab", "georgiai", "georgiaz"),
    "garamond": ("gara", "garabd", "garait", "garabd"),
    "segoeui": ("segoeui", "segoeuib", "segoeuii", "segoeuiz"),
    "trebuchetms": ("trebuc", "trebucbd", "trebucit", "trebucbi"),
    "centurygothic": ("gothic", "gothicb", "gothici", "gothicbi"),
    "aptos": ("aptos", "aptos-bold", "aptos-italic", "aptos-bolditalic"),
    "montserrat": ("montserrat-regular", "montserrat-bold", "montserrat-italic", "montserrat-bolditalic"),
    "roboto": ("roboto-regular", "roboto-bold", "roboto-italic", "roboto-bolditalic"),
    "opensans": ("opensans-regular", "opensans-bold", "opensans-italic", "opensans-bolditalic"),
    "lato": ("lato-regular", "lato-bold", "lato-italic", "lato-bolditalic"),
}


@dataclass
class Police:
    nom_interne: str      # nom donné à la police dans la page
    font: pymupdf.Font
    exacte: bool          # True : même police que le modèle
    explication: str = ""
    source: dict | None = None  # fontfile=… ou fontbuffer=… ; None pour les polices standard des PDF


def _sans_prefixe(nom: str) -> str:
    return re.sub(r"^[A-Z]{6}\+", "", nom or "")


def _dossiers_polices() -> list[Path]:
    dossiers = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dossiers.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    return [d for d in dossiers if d.is_dir()]


def _style(nom: str) -> int:
    n = nom.lower()
    gras = bool(re.search(r"bold|gras|black|heavy|semibold|demi", n))
    italique = bool(re.search(r"italic|oblique|italique", n))
    return (1 if gras else 0) + (2 if italique else 0)


def _famille(nom: str) -> str:
    n = _sans_prefixe(nom).lower()
    n = re.sub(r"[,\-](?:bold|italic|oblique|regular|black|light|semibold|bolditalic).*$", "", n)
    n = re.sub(r"(?:ps)?mt$|(?:bold|italic|regular|oblique)+$", "", n.replace(" ", ""))
    return re.sub(r"[^a-z]", "", n)


def fichier_systeme(nom: str) -> Path | None:
    famille = _famille(nom)
    fichiers = None
    for cle, valeurs in FAMILLES.items():
        if famille == cle or famille.startswith(cle):
            fichiers = valeurs
            break
    candidats = [fichiers[_style(nom)], fichiers[0]] if fichiers else [famille]
    for d in _dossiers_polices():
        for base in candidats:
            for ext in (".ttf", ".otf", ".ttc"):
                p = d / f"{base}{ext}"
                if p.exists():
                    return p
    return None


class Polices:
    """Une instance par document : les polices ne sont chargées qu'une fois."""

    def __init__(self, doc: pymupdf.Document):
        self.doc = doc
        self._cache: dict[tuple[int, str], Police] = {}
        self._compteur = 0
        self._inscrites: set[tuple[int, str]] = set()

    def inscrire(self, page: pymupdf.Page, police: Police) -> str:
        """Ajoute la police à la page juste avant d'écrire (après l'effacement des pointillés)."""
        if police.source and (page.number, police.nom_interne) not in self._inscrites:
            page.insert_font(fontname=police.nom_interne, **police.source)
            self._inscrites.add((page.number, police.nom_interne))
        return police.nom_interne

    def _embarquee(self, page: pymupdf.Page, nom: str) -> tuple[bytes, str] | None:
        for xref, ext, _type, basefont, *_ in page.get_fonts():
            if _sans_prefixe(basefont) == _sans_prefixe(nom):
                if re.match(r"^[A-Z]{6}\+", basefont):
                    return None  # embarquée en partie : il manquerait des lettres
                try:
                    _n, ext2, _t, contenu = self.doc.extract_font(xref)
                except Exception:
                    return None
                if contenu and ext2 in ("ttf", "otf", "cff"):
                    return contenu, basefont
        return None

    def pour(self, page: pymupdf.Page, nom: str, texte: str) -> Police:
        cle = (page.number, nom)
        police = self._cache.get(cle)
        if police and all(police.font.has_glyph(ord(c)) for c in texte if not c.isspace()):
            return police
        police = self._trouver(page, nom, texte)
        self._cache[cle] = police
        return police

    def _nouvelle(self, font: pymupdf.Font, **source) -> Police:
        self._compteur += 1
        return Police(f"FDER{self._compteur}", font, True, "", source)

    def _trouver(self, page: pymupdf.Page, nom: str, texte: str) -> Police:
        lettres = [c for c in texte if not c.isspace()]
        emb = self._embarquee(page, nom)
        if emb:
            font = pymupdf.Font(fontbuffer=emb[0])
            if all(font.has_glyph(ord(c)) for c in lettres):
                return self._nouvelle(font, fontbuffer=emb[0])
        base = _famille(nom)
        fichier = fichier_systeme(nom)
        if fichier:
            font = pymupdf.Font(fontfile=str(fichier))
            if all(font.has_glyph(ord(c)) for c in lettres):
                return self._nouvelle(font, fontfile=str(fichier))
        # Polices standard des PDF (non embarquées) : utilisables sans les insérer.
        standard = "tiro" if "times" in base else ("cour" if "courier" in base else "helv")
        if _style(nom) & 1:
            standard = {"helv": "hebo", "tiro": "tibo", "cour": "cobo"}[standard]
        exacte = base in ("helvetica", "times", "courier") or _sans_prefixe(nom).lower().startswith(("helvetica", "times-", "courier"))
        font = pymupdf.Font(standard)
        explication = "" if exacte else f"Police « {_sans_prefixe(nom)} » introuvable sur cet ordinateur : remplacée."
        return Police(standard, font, exacte, explication)
