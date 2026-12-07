"""Remplissage du DER : seuls les passages choisis changent.

Pour chaque passage rempli :
1. on cache les pointillés sous un rectangle de la couleur du fond ;
2. on écrit la valeur au même endroit, même police, même taille, même couleur.
Le contenu du modèle n'est jamais retouché : on ajoute seulement par-dessus. (L'effacement
« par caviardage » de MuPDF décale parfois le mot suivant d'une lettre : refusé.)
Un passage vide reste tel quel dans le PDF (ses pointillés restent).
Le PDF du modèle n'est jamais modifié : on travaille sur une copie en mémoire.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pymupdf

from .champs import remplir_gabarit
from .polices import Polices

TAILLE_MIN = 6.0


@dataclass
class Rapport:
    zones_modifiees: list[tuple[int, list[float]]] = field(default_factory=list)  # (page, rect) écrits ou effacés
    avertissements: list[str] = field(default_factory=list)
    polices_exactes: bool = True

    def ajouter(self, page: int, rect: pymupdf.Rect) -> None:
        self.zones_modifiees.append((page, [round(v, 2) for v in rect]))

    def avertir(self, texte: str) -> None:
        if texte not in self.avertissements:
            self.avertissements.append(texte)


def _couleur(entier: int) -> tuple[float, float, float]:
    return ((entier >> 16) & 255) / 255, ((entier >> 8) & 255) / 255, (entier & 255) / 255


def _bande(rect: list[float], origine: tuple[float, float], taille: float) -> pymupdf.Rect:
    """La bande qui contient les pointillés, sans déborder sur les lignes voisines."""
    r = pymupdf.Rect(rect)
    return pymupdf.Rect(r.x0 - 0.3, max(r.y0, origine[1] - taille * 0.8), r.x1 + 0.3,
                        min(r.y1, origine[1] + taille * 0.25))


def _couleur_fond(rendu: pymupdf.Pixmap, bande: pymupdf.Rect) -> tuple[float, float, float]:
    """La couleur la plus fréquente sur le bord haut de la bande (le fond de la page)."""
    y = min(max(int(bande.y0) + 1, 0), rendu.height - 1)
    compte: dict[tuple, int] = {}
    for k in range(9):
        x = min(max(int(bande.x0 + (bande.width * (k + 0.5) / 9)), 0), rendu.width - 1)
        px = tuple(rendu.pixel(x, y)[:3])
        compte[px] = compte.get(px, 0) + 1
    r, g, b = max(compte, key=compte.get)
    return r / 255, g / 255, b / 255


def _cacher(page: pymupdf.Page, rendu: pymupdf.Pixmap, bande: pymupdf.Rect) -> None:
    page.draw_rect(bande, color=None, fill=_couleur_fond(rendu, bande), width=0, overlay=True)


def _ecrire(page: pymupdf.Page, polices: Polices, rapport: Rapport, texte: str, origine: tuple[float, float],
            police: str, taille: float, couleur: int, largeur: float, nom_passage: str) -> None:
    p = polices.pour(page, police, texte)
    if not p.exacte:
        rapport.polices_exactes = False
        if p.explication:
            rapport.avertir(p.explication)
    t = taille
    while p.font.text_length(texte, fontsize=t) > largeur and t > TAILLE_MIN:
        t = round(t - 0.25, 2)
    if t < taille * 0.9:  # une réduction minime ne mérite pas d'alerte
        rapport.avertir(f"« {nom_passage} » : texte long, écrit un peu plus petit ({t:g} au lieu de {taille:g}).")
    if p.font.text_length(texte, fontsize=t) > largeur:
        rapport.avertir(f"« {nom_passage} » : texte trop long pour la place disponible ; il dépasse.")
    page.insert_text(pymupdf.Point(*origine), texte, fontname=polices.inscrire(page, p), fontsize=t, color=_couleur(couleur))
    largeur_ecrite = p.font.text_length(texte, fontsize=t)
    rapport.ajouter(page.number, pymupdf.Rect(origine[0], origine[1] - t * 1.1, origine[0] + largeur_ecrite + 1,
                                              origine[1] + t * 0.35))


def _couper_en_lignes(font: pymupdf.Font, texte: str, taille: float, largeur: float) -> list[str]:
    lignes: list[str] = []
    for paragraphe in texte.split("\n"):
        courante = ""
        for mot in paragraphe.split():
            essai = f"{courante} {mot}".strip()
            if font.text_length(essai, fontsize=taille) <= largeur or not courante:
                courante = essai
            else:
                lignes.append(courante)
                courante = mot
        if courante:
            lignes.append(courante)
    return lignes


def remplir(octets_modele: bytes, modele: dict, valeurs: dict[str, str], objectifs: list[dict] | None = None,
            informations: str = "", support: str = "") -> tuple[bytes, Rapport]:
    """valeurs : {civilite, prenom, nom, date_remise, adresse, lieu, conseiller, support…}."""
    doc = pymupdf.open(stream=octets_modele, filetype="pdf")
    polices = Polices(doc)
    rapport = Rapport()
    valeurs = {k: str(v or "").strip() for k, v in (valeurs or {}).items()}
    if support:
        valeurs["support"] = support.lower()

    # 1. Ce qu'on écrit, page par page
    a_ecrire: dict[int, list[tuple]] = {}
    for z in modele.get("zones", []):
        texte = remplir_gabarit(z.get("texte", ""), valeurs)
        if not texte:
            continue  # vide : le passage reste tel quel
        a_ecrire.setdefault(z["page"], []).append(
            (z["rect"], tuple(z["origine"]), texte, z["police"], z["taille"], z.get("couleur", 0),
             max(z.get("largeur_dispo", 0), z["rect"][2] - z["rect"][0]), z.get("libelle") or z.get("original", "")))

    obj = modele.get("objectifs") or {}
    if obj.get("present") and objectifs:
        lignes = obj["lignes"][: obj.get("lignes_tableau", len(obj["lignes"]))]
        for (y0, y1), o in zip(lignes, objectifs):
            for col, (x0, x1) in obj["colonnes"].items():
                texte = " ".join(str(o.get(col, "") or "").split())
                if not texte:
                    continue
                base = y0 + (y1 - y0) / 2 + obj["taille"] * 0.35
                a_ecrire.setdefault(obj["page"], []).append(
                    (None, (x0, base), texte, obj["police"], obj["taille"], obj.get("couleur", 0), x1 - x0,
                     "Objectifs"))
        if len(objectifs) > len(lignes):
            rapport.avertir(f"Le tableau du modèle n'a que {len(lignes)} lignes : "
                            f"{len(objectifs) - len(lignes)} objectif(s) non repris.")

    infos = modele.get("informations_complementaires") or {}
    texte_infos = " ".join((informations or "").split())
    if infos.get("present") and texte_infos:
        page = doc[infos["page"]]
        p = polices.pour(page, infos["police"], texte_infos)
        if infos.get("lignes"):
            places = infos["lignes"]
            largeur = min(l["rect"][2] - l["rect"][0] for l in places)
            taille = infos["taille"]
            morceaux = _couper_en_lignes(p.font, texte_infos, taille, largeur)
            while len(morceaux) > len(places) and taille > TAILLE_MIN:
                taille = round(taille - 0.5, 2)
                morceaux = _couper_en_lignes(p.font, texte_infos, taille, largeur)
            if len(morceaux) > len(places):
                rapport.avertir("Informations complémentaires : texte trop long, la fin n'est pas reprise.")
                morceaux = morceaux[: len(places)]
                morceaux[-1] = morceaux[-1].rstrip(".") + "…"
            elif taille < infos["taille"]:
                rapport.avertir(f"Informations complémentaires : écrites un peu plus petit ({taille:g}).")
            for ligne, place in zip(morceaux, places):
                a_ecrire.setdefault(infos["page"], []).append(
                    (place["rect"], tuple(place["origine"]), ligne, infos["police"], taille, infos.get("couleur", 0),
                     largeur, "Informations complémentaires"))
        elif infos.get("zone"):
            r = pymupdf.Rect(infos["zone"])
            a_ecrire.setdefault(infos["page"], []).append(("boite", r, texte_infos, infos["police"], infos["taille"],
                                                           infos.get("couleur", 0), r.width,
                                                           "Informations complémentaires"))

    # 2. Effacer les pointillés concernés, puis écrire
    for num, elements in a_ecrire.items():
        page = doc[num]
        rendu = page.get_pixmap(dpi=72, alpha=False)  # pour connaître la couleur du fond
        for rect, origine, _t, _p, taille, *_ in elements:
            if isinstance(rect, list):
                bande = _bande(rect, origine, taille)
                _cacher(page, rendu, bande)
                rapport.ajouter(num, bande)
        for rect, origine, texte, police, taille, couleur, largeur, nom in elements:
            if rect == "boite":
                p = polices.pour(page, police, texte)
                reste = page.insert_textbox(origine, texte, fontname=polices.inscrire(page, p), fontsize=taille,
                                            color=_couleur(couleur), lineheight=1.25)
                if reste < 0:
                    rapport.avertir("Informations complémentaires : texte trop long pour la place disponible.")
                rapport.ajouter(num, origine)
                continue
            _ecrire(page, polices, rapport, texte, origine, police, taille, couleur, largeur, nom)

    # 3. Support de remise : une croix dans la bonne case
    sup = modele.get("support_remise") or {}
    if sup.get("cases") and support:
        choix = next((c for c in sup["cases"] if c.lower() == support.strip().lower()), None)
        if choix:
            case = sup["cases"][choix]
            page = doc[case["page"]]
            r = pymupdf.Rect(case["rect"])
            m = r.width * 0.22
            page.draw_line((r.x0 + m, r.y0 + m), (r.x1 - m, r.y1 - m), color=(0, 0, 0), width=1)
            page.draw_line((r.x0 + m, r.y1 - m), (r.x1 - m, r.y0 + m), color=(0, 0, 0), width=1)
            rapport.ajouter(case["page"], r)

    octets = doc.tobytes(garbage=1, deflate=True)
    doc.close()
    return octets, rapport


def verifier_reste_identique(octets_modele: bytes, octets_genere: bytes, zones: list[tuple[int, list[float]]],
                             dpi: int = 72) -> list[int]:
    """Compare le rendu des pages, en ignorant seulement les zones remplies.

    Renvoie la liste des pages où quelque chose d'autre a changé (vide = tout le reste est identique).
    """
    a = pymupdf.open(stream=octets_modele, filetype="pdf")
    b = pymupdf.open(stream=octets_genere, filetype="pdf")
    if a.page_count != b.page_count:
        return list(range(max(a.page_count, b.page_count)))
    echelle = dpi / 72
    differentes = []
    for n in range(a.page_count):
        pa = a[n].get_pixmap(dpi=dpi, alpha=False)
        pb = b[n].get_pixmap(dpi=dpi, alpha=False)
        for page, rect in zones:
            if page != n:
                continue
            r = pymupdf.Rect(rect)
            ir = pymupdf.IRect(int(r.x0 * echelle) - 2, int(r.y0 * echelle) - 2,
                               int(r.x1 * echelle) + 3, int(r.y1 * echelle) + 3)
            pa.set_rect(ir, (255, 255, 255))
            pb.set_rect(ir, (255, 255, 255))
        if pa.samples != pb.samples:
            differentes.append(n + 1)
    return differentes
