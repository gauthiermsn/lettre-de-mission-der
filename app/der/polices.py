"""Trouver la police du modèle pour écrire les passages « avec la même police ».

1. Si le PDF contient la police complète : on la réutilise telle quelle.
2. Sinon (police embarquée « en partie », cas le plus courant) : on prend la même police
   installée sur l'ordinateur (Arial, Calibri, Times New Roman…).
3. Sinon (police Type3, ou police absente de l'ordinateur) : la police installée la plus proche,
   choisie en mesurant la largeur des lettres du modèle ; l'écran le signale.
4. En dernier recours : Helvetica (ou Times).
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
                # embarquée en partie (« ABCDEF+ ») : utilisable seulement si toutes les lettres y sont
                # (vérifié par l'appelant).
                try:
                    _n, ext2, _t, contenu = self.doc.extract_font(xref)
                except Exception:
                    return None
                if contenu and ext2 in ("ttf", "otf", "cff"):
                    return contenu, basefont
        return None

    def pour(self, page: pymupdf.Page, nom: str, texte: str, proche: dict | None = None) -> Police:
        cle = (page.number, nom)
        police = self._cache.get(cle)
        if police and all(police.font.has_glyph(ord(c)) for c in texte if not c.isspace()):
            return police
        police = self._trouver(page, nom, texte, proche)
        self._cache[cle] = police
        return police

    def _nouvelle(self, font: pymupdf.Font, **source) -> Police:
        self._compteur += 1
        return Police(f"FDER{self._compteur}", font, True, "", source)

    def _trouver(self, page: pymupdf.Page, nom: str, texte: str, proche: dict | None = None) -> Police:
        lettres = [c for c in texte if not c.isspace()]
        if not nom.startswith("Type3"):
            emb = self._embarquee(page, nom)
            if emb:
                try:
                    font = pymupdf.Font(fontbuffer=emb[0])
                except Exception:
                    font = None
                if font and lettres and all(font.has_glyph(ord(c)) for c in lettres):
                    return self._nouvelle(font, fontbuffer=emb[0])
        base = _famille(nom)
        fichier = None if nom.startswith("Type3") else fichier_systeme(nom)
        if fichier:
            font = pymupdf.Font(fontfile=str(fichier))
            if all(font.has_glyph(ord(c)) for c in lettres):
                return self._nouvelle(font, fontfile=str(fichier))
        if proche and proche.get("fichier"):
            chemin = _chemin_police(proche["fichier"])
            if chemin:
                font = pymupdf.Font(fontfile=str(chemin))
                if all(font.has_glyph(ord(c)) for c in lettres):
                    p = self._nouvelle(font, fontfile=str(chemin))
                    p.exacte = False
                    p.explication = f"Police du modèle remplacée par {proche['nom']} (la plus proche)."
                    return p
        # Polices standard des PDF (non embarquées) : utilisables sans les insérer.
        standard = "tiro" if "times" in base else ("cour" if "courier" in base else "helv")
        if _style(nom) & 1:
            standard = {"helv": "hebo", "tiro": "tibo", "cour": "cobo"}[standard]
        exacte = base in ("helvetica", "times", "courier") or _sans_prefixe(nom).lower().startswith(("helvetica", "times-", "courier"))
        font = pymupdf.Font(standard)
        explication = "" if exacte else "Police du modèle remplacée par Helvetica."
        return Police(standard, font, exacte, explication)


# Polices installées avec Windows, essayées pour remplacer une police introuvable (nom affiché, fichier).
CANDIDATES_SANS = [
    ("Arial", "arial"), ("Arial gras", "arialbd"), ("Segoe UI", "segoeui"), ("Segoe UI semi-gras", "seguisb"),
    ("Segoe UI gras", "segoeuib"), ("Calibri", "calibri"), ("Calibri gras", "calibrib"), ("Verdana", "verdana"),
    ("Tahoma", "tahoma"), ("Trebuchet MS", "trebuc"), ("Century Gothic", "gothic"), ("Aptos", "aptos"),
]
CANDIDATES_SERIF = [
    ("Georgia", "georgia"), ("Georgia gras", "georgiab"), ("Times New Roman", "times"),
    ("Times New Roman gras", "timesbd"), ("Cambria", "cambria"), ("Cambria gras", "cambriab"), ("Garamond", "gara"),
    ("Constantia", "constan"), ("Constantia gras", "constanb"),
]
CANDIDATES = CANDIDATES_SANS + CANDIDATES_SERIF
SERIF = re.compile(r"serif(?!.*sans)|playfair|garamond|times|georgia|merriweather|lora|baskerville|cormorant|crimson|"
                   r"cambria|didot|bodoni|minion|palatino|book ?antiqua|caslon|libre ?caslon|spectral|"
                   r"source ?serif|noto ?serif|pt ?serif|roboto ?slab|constantia|literata|fraunces|dm ?serif|"
                   r"instrument ?serif|tiempos|charter", re.IGNORECASE)
_FONTS: dict[str, pymupdf.Font | None] = {}


def _chemin_police(base: str) -> Path | None:
    for d in _dossiers_polices():
        for ext in (".ttf", ".otf", ".ttc"):
            p = d / f"{base}{ext}"
            if p.exists():
                return p
    return None


def _font(base: str) -> pymupdf.Font | None:
    if base not in _FONTS:
        chemin = _chemin_police(base)
        try:
            _FONTS[base] = pymupdf.Font(fontfile=str(chemin)) if chemin else None
        except Exception:
            _FONTS[base] = None
    return _FONTS[base]


def _encre(pix: pymupdf.Pixmap, couleur_texte: int) -> float:
    """Quantité d'encre d'une image de texte (0 = page blanche), rapportée à la couleur du texte."""
    gris_texte = (((couleur_texte >> 16) & 255) * 0.3 + ((couleur_texte >> 8) & 255) * 0.59 + (couleur_texte & 255) * 0.11)
    contraste = max(255 - gris_texte, 60)
    s = pix.samples
    n = pix.n
    total = 0
    for i in range(0, len(s), n):
        total += 255 - (s[i] * 0.3 + s[i + 1] * 0.59 + s[i + 2] * 0.11)
    return total / contraste


def _epaisseur_modele(page: pymupdf.Page, span: dict) -> float | None:
    """Encre par point de largeur et de taille, mesurée sur un morceau de texte du modèle."""
    r = pymupdf.Rect(span["bbox"])
    if r.width < 20:
        return None
    clip = pymupdf.Rect(r.x0, span["origin"][1] - span["size"] * 0.8, r.x1, span["origin"][1] + span["size"] * 0.25)
    fond = page.get_pixmap(dpi=144, clip=pymupdf.Rect(clip.x0, clip.y0 - span["size"] * 3, clip.x1, clip.y0 - span["size"] * 2.2),
                           alpha=False)
    pix = page.get_pixmap(dpi=144, clip=clip, alpha=False)
    encre_fond = _encre(fond, span["color"]) * (pix.width * pix.height) / max(fond.width * fond.height, 1)
    return max(_encre(pix, span["color"]) - encre_fond, 0) / (r.width * span["size"])


def _epaisseur_candidate(base: str, texte: str, taille: float) -> float | None:
    chemin = _chemin_police(base)
    if not chemin:
        return None
    f = _font(base)
    largeur = f.text_length(texte, fontsize=taille)
    with pymupdf.open() as doc:
        page = doc.new_page(width=largeur + 20, height=taille * 3)
        page.insert_font(fontname="F", fontfile=str(chemin))
        page.insert_text((10, taille * 1.5), texte, fontname="F", fontsize=taille, color=(0, 0, 0))
        clip = pymupdf.Rect(10, taille * 1.5 - taille * 0.8, 10 + largeur, taille * 1.5 + taille * 0.25)
        pix = page.get_pixmap(dpi=144, clip=clip, alpha=False)
    return _encre(pix, 0) / (largeur * taille) if largeur else None


def polices_proches(octets: bytes, noms: set[str]) -> dict[str, dict]:
    """Pour chaque police du modèle : la police installée la plus proche.

    Deux mesures : la largeur des lettres (le texte tient à la même place) et l'épaisseur du trait
    (une police grasse ne remplace pas une police normale).
    """
    if not noms:
        return {}
    echantillons: dict[str, list[tuple[str, float, float]]] = {n: [] for n in noms}
    modeles: dict[str, tuple[int, dict]] = {}   # le plus long morceau de texte de chaque police
    with pymupdf.open(stream=octets, filetype="pdf") as doc:
        for page in doc:
            for bloc in page.get_text("rawdict", flags=0)["blocks"]:
                for ligne in bloc.get("lines", []):
                    for span in ligne["spans"]:
                        liste = echantillons.get(span["font"])
                        if liste is None:
                            continue
                        texte = "".join(ch["c"] for ch in span["chars"])
                        if texte.strip() and (span["font"] not in modeles
                                              or len(texte) > len("".join(ch["c"] for ch in modeles[span["font"]][1]["chars"]))):
                            modeles[span["font"]] = (page.number, span)
                        if len(liste) >= 400:
                            continue
                        for ch in span["chars"]:
                            if ch["c"].strip():
                                liste.append((ch["c"], ch["bbox"][2] - ch["bbox"][0], span["size"]))
        resultat = {}
        for nom, liste in echantillons.items():
            total = sum(w for _c, w, _t in liste)
            if not liste or total <= 0:
                continue
            # Police nommée : même famille (avec ou sans empattements). Type3 (sans nom) : sans empattements,
            # le cas des DER produits par un logiciel web.
            candidates = CANDIDATES_SERIF if SERIF.search(nom) else CANDIDATES_SANS
            scores = []
            for libelle, base in candidates:
                f = _font(base)
                if f:
                    scores.append((sum(abs(f.text_length(c, fontsize=t) - w) for c, w, t in liste) / total, libelle, base))
            if not scores:
                continue
            scores.sort()
            choix = scores[0]
            if nom in modeles:
                n, span = modeles[nom]
                texte = "".join(ch["c"] for ch in span["chars"]).strip()[:60]
                epais = _epaisseur_modele(doc[n], span)
                if epais:
                    notes = []
                    for ecart, libelle, base in scores[:8]:
                        e2 = _epaisseur_candidate(base, texte, span["size"])
                        if e2:
                            notes.append((ecart + 1.5 * abs(e2 - epais) / epais, ecart, libelle, base))
                    if notes:
                        notes.sort()
                        choix = notes[0][1:]
            resultat[nom] = {"nom": choix[1], "fichier": choix[2], "ecart": round(choix[0], 3)}
    return resultat
