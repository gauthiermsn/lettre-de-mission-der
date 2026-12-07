"""Lecture du DER vierge du cabinet : on propose « ce qui change d'un client à l'autre ».

On repère :
- les pointillés et les cases à remplir (« Remis à : ........ », « [Nom] », « JJ/MM/AAAA ») ;
- le tableau des objectifs (en-tête Objectif · Horizon · Montant) ;
- le passage « Informations complémentaires » ;
- les cases à cocher du support de remise (Électronique / Papier).
Rien n'est modifié dans le PDF : on ne fait que le lire.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

import pymupdf

from .champs import gabarit_pour, passages_depuis_zones


class ModeleIllisible(Exception):
    """Le PDF du modèle n'a pas pu être lu ; message destiné au CGP."""


@dataclass
class Car:
    c: str
    x0: float
    y0: float
    x1: float
    y1: float
    ox: float
    oy: float
    police: str
    taille: float
    couleur: int


RE_TROU = re.compile(
    r"(?:[.…_](?: ?)){4,}[.…_]?|\[[^\]\n]{1,40}\]|\{[^}\n]{1,40}\}|(?:JJ|XX)/(?:MM|XX)/(?:AAAA|XXXX)")
RE_POINTILLES_SEULS = re.compile(r"^[\s.…_]+$")
RE_INFOS = re.compile(r"informations? compl[ée]mentaires?|observations|remarques particuli[èe]res", re.IGNORECASE)


def sans_accents(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()


def ouvrir(octets: bytes) -> pymupdf.Document:
    if not octets:
        raise ModeleIllisible("Le fichier est vide.")
    try:
        doc = pymupdf.open(stream=octets, filetype="pdf")
    except Exception:
        raise ModeleIllisible("Ce fichier n'est pas un PDF lisible. Déposez le DER vierge du cabinet, en PDF.")
    if doc.needs_pass:
        raise ModeleIllisible("Ce PDF est protégé par un mot de passe. Déposez une version sans mot de passe.")
    if doc.page_count == 0:
        raise ModeleIllisible("Ce PDF ne contient aucune page.")
    return doc


def lignes_page(page: pymupdf.Page) -> list[list[Car]]:
    """Les lettres de la page, regroupées par ligne (même ligne de base), de gauche à droite."""
    cars: list[Car] = []
    for bloc in page.get_text("rawdict", flags=0)["blocks"]:
        for ligne in bloc.get("lines", []):
            for span in ligne["spans"]:
                for ch in span["chars"]:
                    x0, y0, x1, y1 = ch["bbox"]
                    cars.append(Car(ch["c"], x0, y0, x1, y1, ch["origin"][0], ch["origin"][1],
                                    span["font"], round(span["size"], 2), span["color"]))
    cars.sort(key=lambda c: (round(c.oy), c.ox))
    lignes: list[list[Car]] = []
    for c in cars:
        if lignes and abs(lignes[-1][0].oy - c.oy) <= max(1.5, c.taille * 0.2):
            lignes[-1].append(c)
        else:
            lignes.append([c])
    resultat = []
    for l in lignes:
        l.sort(key=lambda c: c.ox)
        avec_espaces: list[Car] = []
        for c in l:
            if avec_espaces and c.x0 - avec_espaces[-1].x1 > c.taille * 0.25 and avec_espaces[-1].c != " " and c.c != " ":
                p = avec_espaces[-1]
                avec_espaces.append(Car(" ", p.x1, p.y0, c.x0, p.y1, p.x1, p.oy, p.police, p.taille, p.couleur))
            avec_espaces.append(c)
        resultat.append(avec_espaces)
    return resultat


def texte_ligne(ligne: list[Car]) -> str:
    return "".join(c.c for c in ligne)


def _rect(cars: list[Car]) -> pymupdf.Rect:
    visibles = [c for c in cars if not c.c.isspace()] or cars
    r = pymupdf.Rect(visibles[0].x0, visibles[0].y0, visibles[0].x1, visibles[0].y1)
    for c in visibles[1:]:
        r |= pymupdf.Rect(c.x0, c.y0, c.x1, c.y1)
    return r


def _style(car: Car) -> dict:
    return {"police": car.police, "taille": car.taille, "couleur": car.couleur}


def _police_du_texte(lignes: list[list[Car]]) -> dict:
    compte = Counter((c.police, c.taille, c.couleur) for l in lignes for c in l if c.c.strip())
    if not compte:
        return {"police": "Helvetica", "taille": 10, "couleur": 0}
    police, taille, couleur = compte.most_common(1)[0][0]
    return {"police": police, "taille": taille, "couleur": couleur}


def _segments_horizontaux(page: pymupdf.Page) -> list[tuple[float, float, float]]:
    """(y, x0, x1) des traits horizontaux (lignes et bords de rectangles)."""
    traits = []
    for d in page.get_drawings():
        for item in d.get("items", []):
            if item[0] == "l":
                p1, p2 = item[1], item[2]
                if abs(p1.y - p2.y) < 0.8 and abs(p1.x - p2.x) > 20:
                    traits.append((p1.y, min(p1.x, p2.x), max(p1.x, p2.x)))
            elif item[0] == "re":
                r = item[1]
                if r.width > 20:
                    traits.append((r.y0, r.x0, r.x1))
                    traits.append((r.y1, r.x0, r.x1))
    return traits


def _carres(page: pymupdf.Page) -> list[pymupdf.Rect]:
    carres = []
    for d in page.get_drawings():
        for item in d.get("items", []):
            if item[0] == "re":
                r = item[1]
                if 4 <= r.width <= 16 and 4 <= r.height <= 16 and abs(r.width - r.height) < 3:
                    carres.append(pymupdf.Rect(r))
    return carres


def _tableau_objectifs(page: pymupdf.Page, lignes: list[list[Car]], police_texte: dict) -> dict | None:
    for ligne in lignes:
        t = sans_accents(texte_ligne(ligne))
        if not ("objectif" in t and "horizon" in t and "montant" in t):
            continue
        xs = []
        for mot in ("objectif", "horizon", "montant"):
            i = t.index(mot)
            xs.append(ligne[i].x0)
        haut_texte = min(c.y0 for c in ligne)
        bas_entete = max(c.y1 for c in ligne)
        traits = [tr for tr in _segments_horizontaux(page) if tr[1] <= xs[0] + 10 and tr[2] >= xs[2] + 20]
        ys = sorted({round(tr[0], 1) for tr in traits if tr[0] > bas_entete - 1})
        fusion: list[float] = []
        for y in ys:
            if not fusion or y - fusion[-1] > 3:
                fusion.append(y)
        droite = max((tr[2] for tr in traits), default=page.rect.width - xs[0])
        lignes_tab: list[list[float]] = []
        for a, b in zip(fusion, fusion[1:]):
            if b - a > 60 or len(lignes_tab) >= 12:
                break
            lignes_tab.append([a, b])
        estime = False
        if not lignes_tab:  # pas de traits : on suppose 3 lignes sous l'en-tête
            h = police_texte["taille"] * 2.2
            lignes_tab = [[bas_entete + 2 + k * h, bas_entete + 2 + (k + 1) * h] for k in range(3)]
            estime = True
        colonnes = {
            "objectif": [xs[0], xs[1] - 8],
            "horizon": [xs[1], xs[2] - 8],
            "montant": [xs[2], droite - 4],
        }
        return {"present": True, "page": page.number, "lignes_tableau": len(lignes_tab), "lignes": lignes_tab,
                "colonnes": colonnes, "estime": estime, "entete": [xs[0], haut_texte, droite, bas_entete],
                **police_texte}
    return None


def analyser(octets: bytes, nom_fichier: str = "DER.pdf") -> dict:
    """Propose un modèle (JSON) à partir du DER vierge. Ne modifie rien."""
    doc = ouvrir(octets)
    zones: list[dict] = []
    libres: dict[str, str] = {}
    objectifs = None
    infos = None
    support = None
    texte_complet = []
    for page in doc:
        lignes = lignes_page(page)
        police_texte = _police_du_texte(lignes)
        bord_droit = max((c.x1 for l in lignes for c in l), default=page.rect.width - 40)
        texte_complet.extend(texte_ligne(l) for l in lignes)
        consommees: set[int] = set()

        if objectifs is None:
            objectifs = _tableau_objectifs(page, lignes, police_texte)

        # Informations complémentaires : le titre, puis les lignes de pointillés juste dessous.
        if infos is None:
            for i, ligne in enumerate(lignes):
                if RE_INFOS.search(texte_ligne(ligne)) and not RE_TROU.search(texte_ligne(ligne).split(":")[0]):
                    pointilles = []
                    j = i + 1
                    while j < len(lignes) and RE_POINTILLES_SEULS.match(texte_ligne(lignes[j])):
                        pointilles.append(j)
                        j += 1
                    morceaux = []
                    m = RE_TROU.search(texte_ligne(ligne))
                    if m:
                        morceaux.append(ligne[m.start():m.end()])
                    morceaux += [[c for c in lignes[j]] for j in pointilles]
                    if morceaux:
                        rects = [_rect(m) for m in morceaux]
                        infos = {"present": True, "page": page.number,
                                 "lignes": [{"rect": list(r), "origine": [m[0].ox, m[0].oy]}
                                            for r, m in zip(rects, morceaux)],
                                 **_style(morceaux[0][0])}
                    else:  # pas de pointillés : l'espace libre sous le titre
                        haut = max(c.y1 for c in ligne) + 2
                        suivante = lignes[i + 1] if i + 1 < len(lignes) else None
                        bas = (min(c.y0 for c in suivante) - 2) if suivante else page.rect.height - 60
                        if bas - haut > 14:
                            infos = {"present": True, "page": page.number, "zone": [ligne[0].x0, haut, bord_droit, bas],
                                     **police_texte}
                    consommees.update([i] + pointilles)
                    break

        # Support de remise : cases à cocher devant « Électronique » et « Papier ».
        if support is None:
            carres = _carres(page)
            for i, ligne in enumerate(lignes):
                t = sans_accents(texte_ligne(ligne))
                if "support" in t and "electronique" in t and "papier" in t:
                    cases = {}
                    for mot, libelle in (("electronique", "Électronique"), ("papier", "Papier")):
                        k = t.index(mot)
                        x_mot, c_mot = ligne[k].x0, ligne[k]
                        for r in carres:
                            if 0 <= x_mot - r.x1 < 30 and r.y0 < c_mot.y1 and r.y1 > c_mot.y0:
                                cases[libelle] = {"page": page.number, "rect": list(r)}
                    if len(cases) == 2:
                        support = {"present": True, "cases": cases}
                        consommees.add(i)
                    break

        # Pointillés et cases à remplir.
        for i, ligne in enumerate(lignes):
            if i in consommees:
                continue
            t = texte_ligne(ligne)
            if objectifs and objectifs["page"] == page.number:
                y = ligne[0].oy
                if objectifs["lignes"][0][0] - 2 <= y <= objectifs["lignes"][-1][1] + 2:
                    continue  # dans le tableau des objectifs
            fin_prec = 0
            trous = list(RE_TROU.finditer(t))
            for n, m in enumerate(trous):
                cars = ligne[m.start():m.end()]
                while cars and cars[-1].c == " ":
                    cars = cars[:-1]
                libelle = t[fin_prec:m.start()]
                if not libelle.strip(" .:") and i > 0 and n == 0:
                    libelle = texte_ligne(lignes[i - 1])[-40:]  # le libellé est sur la ligne du dessus
                interieur = m.group().strip("[]{}") if m.group()[0] in "[{" else ""
                gabarit = gabarit_pour(libelle) or (gabarit_pour(interieur) if interieur else "")
                if not gabarit and interieur:
                    i_sa = sans_accents(interieur)
                    gabarit = next((g for mot, g in [("prenom", "{prenom}"), ("civilite", "{civilite}"),
                                                    ("adresse", "{adresse}"), ("mail", "{email}"),
                                                    ("date", "{date_remise}"), ("lieu", "{lieu}"),
                                                    ("ville", "{lieu}"), ("conseiller", "{conseiller}"),
                                                    ("client", "{civilite} {prenom} {nom}"),
                                                    ("nom", "{nom}")] if mot in i_sa), "")
                if not gabarit:  # passage inconnu : une case vide à remplir à la main
                    cle = f"autre_{len(libres) + 1}"
                    libres[cle] = " ".join((libelle or interieur).split()).strip(" :.")[:40] or "Autre passage"
                    gabarit = "{" + cle + "}"
                r = _rect(cars)
                suivant = trous[n + 1].start() if n + 1 < len(trous) else None
                prochain_texte = next((c.x0 for c in ligne[m.end():] if c.c.strip()), None)
                limite = (prochain_texte - 3) if prochain_texte else bord_droit
                if suivant is not None:
                    limite = min(limite, ligne[m.end()].x0 if m.end() < len(ligne) else limite)
                zones.append({
                    "id": f"z{len(zones) + 1}", "page": page.number, "rect": [round(v, 2) for v in r],
                    "origine": [round(cars[0].ox, 2), round(cars[0].oy, 2)],
                    "largeur_dispo": round(max(r.x1, limite) - r.x0, 2),
                    "texte": gabarit, "libelle": " ".join(libelle.split()).strip(),
                    "original": m.group().strip()[:30], **_style(cars[0]),
                })
                fin_prec = m.end()

    if "charlie" in sans_accents(" ".join(texte_complet)):
        pass  # le modèle du cabinet peut citer ce qu'il veut ; l'application n'y ajoute jamais ce nom
    cabinet = next((l.strip() for l in texte_complet if l.strip() and l.strip().isupper() and len(l.strip()) > 5), "")
    modele = {
        "version": 2,
        "fichier": nom_fichier,
        "cabinet": cabinet,
        "pages": doc.page_count,
        "zones": zones,
        "libres": libres,
        "objectifs": objectifs or {"present": False},
        "informations_complementaires": infos or {"present": False},
        "support_remise": support or {"present": any("{support}" in z["texte"] for z in zones)},
    }
    modele["passages"] = passages_depuis_zones(zones, libres)
    return modele


def chercher(octets: bytes, texte: str) -> list[dict]:
    """« + Ajouter un passage » : où apparaît ce texte dans le PDF (avec sa police) ?"""
    doc = ouvrir(octets)
    trouves = []
    texte = " ".join((texte or "").split())
    if not texte:
        return []
    for page in doc:
        lignes = lignes_page(page)
        bord_droit = max((c.x1 for l in lignes for c in l), default=page.rect.width - 40)
        for r in page.search_for(texte):
            cars = [c for l in lignes for c in l if c.c.strip() and r.contains(pymupdf.Point((c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2))]
            if not cars:
                continue
            cars.sort(key=lambda c: c.ox)
            rr = _rect(cars)
            trouves.append({"page": page.number, "rect": [round(v, 2) for v in rr],
                            "origine": [round(cars[0].ox, 2), round(cars[0].oy, 2)],
                            "largeur_dispo": round(max(rr.x1, bord_droit) - rr.x0, 2),
                            "original": texte[:30], "libelle": "", **_style(cars[0])})
    return trouves
