"""Remplissage du DER : seuls les passages choisis changent.

Deux sortes de modèles :
- DER vierge à pointillés : on cache les pointillés sous un rectangle de la couleur du fond, puis on
  écrit la valeur par-dessus. Un passage vide garde ses pointillés.
- Modèle fait à partir de 2 DER remplis (« comparaison ») : la base contient les données d'un ancien
  client. Ses passages sont EFFACÉS du PDF (le texte disparaît vraiment : impossible de le copier-coller),
  même si la nouvelle valeur est vide, puis la nouvelle valeur est écrite au même endroit.
Toujours : même police (ou la plus proche, signalée), même taille, même couleur ; le reste du PDF est
identique. Le PDF du modèle n'est jamais modifié : on travaille sur une copie en mémoire.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pymupdf

import re
import unicodedata

from .champs import remplir_gabarit
from .polices import Polices

TAILLE_MIN = 6.0


@dataclass
class Rapport:
    zones_modifiees: list[tuple[int, list[float]]] = field(default_factory=list)  # (page, rect) écrits ou effacés
    avertissements: list[str] = field(default_factory=list)
    polices_exactes: bool = True
    ecrits: list[str] = field(default_factory=list)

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
            police: str, taille: float, couleur: int, largeur: float, nom_passage: str,
            proche: dict | None = None) -> None:
    p = polices.pour(page, police, texte, proche)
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
    civ = valeurs.get("civilite", "").lower()
    valeurs["e"] = "e" if civ.startswith(("madame", "mme", "mademoiselle", "mlle")) else (
        "" if civ.startswith(("monsieur", "m.")) else "(e)")
    phrases = (modele.get("support_remise") or {}).get("phrases") or {}
    valeurs["support_phrase"] = phrases.get((support or "").strip().capitalize()) or phrases.get("Non précisé", "")
    proches = modele.get("polices_proches") or {}
    effacements: dict[int, list[list[float]]] = {}
    ecrits: list[str] = []

    # 1. Ce qu'on écrit, page par page
    a_ecrire: dict[int, list[tuple]] = {}
    zones = modele.get("zones", [])
    suites: dict[str, list[dict]] = {}
    for z in zones:
        if z.get("effacer"):
            effacements.setdefault(z["page"], []).append(z["effacer"])
        if z.get("suite_de"):
            suites.setdefault(z["suite_de"], []).append(z)
    for z in zones:
        if z.get("suite_de"):
            continue  # écrit avec la première ligne de son passage
        texte = remplir_gabarit(z.get("texte", ""), valeurs)
        if not texte:
            continue  # vide : pointillés gardés (DER vierge) ou passage effacé (comparaison)
        ecrits.append(texte)
        nom = z.get("libelle") or z.get("original", "")
        efface = bool(z.get("effacer"))
        places = [z] + suites.get(z["id"], [])
        if len(places) > 1:  # un passage sur plusieurs lignes : le texte y est réparti
            p = polices.pour(doc[z["page"]], z["police"], texte, proches.get(z["police"]))
            morceaux = _couper_en_lignes(p.font, texte, z["taille"], min(pl["largeur_dispo"] for pl in places))
            if len(morceaux) > len(places):
                morceaux = morceaux[: len(places) - 1] + [" ".join(morceaux[len(places) - 1:])]
        else:
            morceaux = [texte]
        for pl, morceau in zip(places, morceaux):
            a_ecrire.setdefault(pl["page"], []).append(
                (None if efface else pl["rect"], tuple(pl["origine"]), morceau, pl["police"], pl["taille"],
                 pl.get("couleur", 0), max(pl.get("largeur_dispo", 0), pl["rect"][2] - pl["rect"][0]), nom))

    obj = modele.get("objectifs") or {}
    if obj.get("present") and obj.get("effacer"):
        effacements.setdefault(obj["page"], []).extend(obj["effacer"])  # objectifs de l'ancien client
    if obj.get("present") and objectifs:
        lignes = obj["lignes"][: obj.get("lignes_tableau", len(obj["lignes"]))]
        bases = obj.get("bases") or []
        for k, ((y0, y1), o) in enumerate(zip(lignes, objectifs)):
            for col, (x0, x1) in obj["colonnes"].items():
                texte = " ".join(str(o.get(col, "") or "").split())
                if not texte:
                    continue
                ecrits.append(texte)
                base = bases[k] if k < len(bases) else y0 + (y1 - y0) / 2 + obj["taille"] * 0.35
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

    # 2. Effacer pour de bon les passages de l'ancien client (modèle fait à partir de 2 DER remplis)
    for num, rects in effacements.items():
        page = doc[num]
        for r in rects:
            page.add_redact_annot(pymupdf.Rect(r), fill=False)
            rapport.ajouter(num, pymupdf.Rect(r))
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    if effacements:
        _nettoyer_proprietes(doc, modele)

    # 3. Cacher les pointillés concernés, puis écrire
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
            _ecrire(page, polices, rapport, texte, origine, police, taille, couleur, largeur, nom, proches.get(police))

    # 4. Support de remise : une croix dans la bonne case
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

    rapport.ecrits = ecrits
    octets = doc.tobytes(garbage=1, deflate=True)
    doc.close()
    return octets, rapport


def _normal(t: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()
    return " ".join(re.sub(r"[\u2019']", "'", t).split())


def _nettoyer_proprietes(doc: pymupdf.Document, modele: dict) -> None:
    """Titre, sujet, mots-clés… du PDF : on retire ceux qui citent un ancien client."""
    anciens = [_normal(a["texte"]) for a in modele.get("anciennes_valeurs", []) if a.get("texte")]
    meta = dict(doc.metadata or {})
    change = False
    for cle in ("title", "subject", "keywords", "author"):
        if meta.get(cle) and any(a in _normal(meta[cle]) for a in anciens):
            meta[cle] = ""
            change = True
    if change:
        doc.set_metadata(meta)
    try:
        xml = doc.get_xml_metadata()
        if xml and any(a in _normal(xml) for a in anciens):
            doc.del_xml_metadata()
    except Exception:
        pass


GENRES = {
    "client": "Le nom de l'ancien client", "adresse": "L'adresse de l'ancien client",
    "email": "L'e-mail de l'ancien client", "date_remise": "Une date de l'ancien DER",
    "date_rdv": "Une date de l'ancien DER", "objectif": "Un objectif de l'ancien client",
}


def restes_anciens(octets: bytes, modele: dict, ecrits: list[str]) -> list[str]:
    """Cherche dans le DER créé les valeurs des anciens clients (texte, titre, propriétés).

    Une valeur que le nouveau client a lui aussi (même objectif, même date) n'est pas comptée.
    Renvoie des messages clairs, vides si tout va bien.
    """
    anciens = modele.get("anciennes_valeurs") or []
    if not anciens:
        return []
    nouveaux = " | ".join(_normal(e) for e in ecrits)
    messages = []
    with pymupdf.open(stream=octets, filetype="pdf") as doc:
        pages = [f" {_normal(p.get_text())} " for p in doc]
        meta = _normal(" ".join(str(v) for v in (doc.metadata or {}).values() if v))
        toc = _normal(" ".join(t[1] for t in doc.get_toc()))
        for a in anciens:
            n = _normal(a.get("texte", ""))
            if len(n) < 3 or (n and n in nouveaux):
                continue
            ou = [str(i + 1) for i, t in enumerate(pages) if re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", t)]
            qui = GENRES.get(a.get("genre"), "Un passage de l'ancien DER")
            if ou:
                messages.append(f"{qui} apparaît encore page {', '.join(ou)} (« {a['texte'][:40]} »).")
            elif n in meta or n in toc:
                messages.append(f"{qui} apparaît encore dans les propriétés du PDF (« {a['texte'][:40]} »).")
    return messages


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
