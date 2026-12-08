"""Adresses de l'écran « Mon modèle ».

Deux façons de donner son modèle :
- 2 DER déjà remplis pour 2 clients différents : tout ce qui diffère devient une case ;
- un DER vierge à pointillés (ancienne façon, toujours possible).
Les DER déposés restent sur cet ordinateur (dossier donnees/), rien n'est envoyé.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import unquote

import pymupdf
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from . import historique
from .der import stockage
from .der.analyse import ModeleIllisible, chercher
from .der.comparaison import TYPES, mots_page, preparer_modele, zone_depuis_rect

routeur = APIRouter()
LIMITE = 30 * 1024 * 1024
TYPES_ECRAN = [[k, v["nom"], v["source"]] for k, v in TYPES.items()]


def _erreur(message: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"erreur": message}, status_code=code)


def _octets(nom: str | None) -> bytes | None:
    """Un des PDF du modèle (jamais un autre fichier de l'ordinateur)."""
    if not nom or Path(nom).name != nom or nom not in stockage.PDF_AFFICHABLES:
        return None
    return stockage.octets_pdf({"pdf": nom})


def _tailles(nom: str | None) -> list:
    octets = _octets(nom)
    if not octets:
        return []
    with pymupdf.open(stream=octets, filetype="pdf") as doc:
        return [[p.rect.width, p.rect.height] for p in doc]


def _avec_pages(modele: dict) -> dict:
    """Ajoute la taille des pages (pour placer les surlignages sur les aperçus)."""
    return {**modele, "tailles_pages": _tailles(modele.get("pdf")),
            "tailles_pages_autre": _tailles(modele.get("pdf_autre"))}


def donnees_ecran_modele() -> dict:
    modele = stockage.modele_actif()
    return {"modele": _avec_pages(modele), "source": stockage.source(modele), "types": TYPES_ECRAN}


@routeur.post("/api/modele/analyser")
async def analyser(request: Request, nom: str = "DER.pdf") -> JSONResponse:
    """Un DER vierge à pointillés."""
    nom = unquote(nom)[:200]
    octets = await request.body()  # toujours lire le fichier avant de répondre (sinon Windows coupe parfois la connexion)
    if not nom.lower().endswith(".pdf"):
        return _erreur("Déposez le DER du cabinet au format PDF.")
    if len(octets) > LIMITE:
        return _erreur("Ce PDF est trop lourd (plus de 30 Mo).")
    try:
        modele = stockage.garder_en_cours(octets, nom)
    except ModeleIllisible as e:
        return _erreur(str(e))
    except Exception:
        return _erreur("Ce PDF n'a pas pu être analysé. Vérifiez qu'il s'ouvre bien, puis réessayez.")
    return JSONResponse(_avec_pages(modele))


@routeur.post("/api/modele/deposer")
async def deposer(request: Request, cote: str = "1", nom: str = "DER.pdf") -> JSONResponse:
    """Un des 2 DER remplis ; dès que les 2 sont déposés, on les compare."""
    nom = unquote(nom)[:200]
    octets = await request.body()
    if cote not in ("1", "2"):
        return _erreur("Demande mal formée.")
    if not nom.lower().endswith(".pdf"):
        return _erreur("Déposez un DER rempli, au format PDF.")
    if len(octets) > LIMITE:
        return _erreur("Ce PDF est trop lourd (plus de 30 Mo).")
    try:
        res = stockage.deposer_rempli(cote, octets, nom)
    except ModeleIllisible as e:
        return _erreur(str(e))
    except Exception:
        return _erreur("Ces DER n'ont pas pu être comparés. Vérifiez qu'ils s'ouvrent bien, puis réessayez.")
    return JSONResponse(res if "attente" in res else _avec_pages(res))


@routeur.get("/api/modele/mots")
def mots(pdf: str, n: int = 0) -> JSONResponse:
    octets = _octets(pdf)
    return JSONResponse({"mots": mots_page(octets, n) if octets else []})


@routeur.post("/api/modele/zone")
async def zone(request: Request) -> JSONResponse:
    """« + Ajouter un passage » : le texte cliqué ou entouré dans l'aperçu."""
    try:
        corps = json.loads(await request.body() or b"{}")
        page = int(corps.get("page", 0))
        rect = [float(v) for v in corps.get("rect", [])][:4]
        if len(rect) != 4:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return _erreur("Demande mal formée.")
    octets = _octets(corps.get("pdf"))
    if not octets:
        return _erreur("Déposez d'abord votre DER.")
    try:
        z = zone_depuis_rect(octets, page, rect, bool(corps.get("effacer")))
    except Exception:
        z = None
    if not z:
        return _erreur("Aucun texte à cet endroit. Cliquez sur un mot, ou entourez le passage.")
    return JSONResponse({"zone": z})


@routeur.post("/api/modele/chercher")
async def chercher_passage(request: Request) -> JSONResponse:
    """Secours : le texte exact du passage, tapé au clavier."""
    try:
        corps = json.loads(await request.body() or b"{}")
        texte = str(corps.get("texte", ""))[:200]
        pdf = corps.get("pdf") or stockage.modele_actif().get("pdf")
    except (ValueError, AttributeError):
        return _erreur("Demande mal formée.")
    octets = _octets(pdf)
    if not octets:
        return _erreur("Déposez d'abord votre DER.")
    try:
        trouves = chercher(octets, texte)
    except Exception:
        return _erreur("La recherche dans le PDF a échoué.")
    if not trouves:
        return _erreur(f"« {texte} » n'a pas été trouvé dans le PDF. Recopiez-le exactement comme il est écrit.")
    return JSONResponse({"zones": trouves})


@routeur.post("/api/modele/types")
async def types(request: Request) -> JSONResponse:
    """Recalcule le modèle après un changement de type ou de nom (sans l'enregistrer)."""
    try:
        modele = json.loads(await request.body() or b"{}")
        if not isinstance(modele, dict) or not isinstance(modele.get("zones", []), list):
            raise ValueError
        return JSONResponse(_avec_pages(preparer_modele(modele)))
    except Exception:
        return _erreur("Le modèle envoyé est mal formé.")


@routeur.post("/api/modele/enregistrer")
async def enregistrer(request: Request) -> JSONResponse:
    try:
        modele = json.loads(await request.body() or b"{}")
        if not isinstance(modele, dict) or not isinstance(modele.get("zones", []), list):
            raise ValueError
    except ValueError:
        return _erreur("Le modèle envoyé est mal formé.")
    if not _octets(modele.get("pdf")):
        return _erreur("Le PDF du modèle est introuvable : déposez-le à nouveau.")
    modele.pop("tailles_pages", None)
    modele.pop("tailles_pages_autre", None)
    try:
        modele = stockage.enregistrer(modele)
    except OSError:
        return _erreur("Le modèle n'a pas pu être enregistré sur cet ordinateur.", 500)
    except Exception:
        return _erreur("Le modèle envoyé est mal formé.")
    historique.noter("modele", detail=f"{modele.get('fichier', '')} · {len(modele.get('cases', []))} case(s)")
    return JSONResponse(_avec_pages(modele))


@routeur.get("/api/modele/page")
def page_png(n: int = 0, pdf: str = "", en_cours: int = 0, dpi: int = 80) -> Response:
    """Image d'une page d'un des DER du modèle (aperçu de l'écran « Mon modèle »)."""
    if not pdf:  # ancienne adresse
        pdf = stockage.PDF_EN_COURS if en_cours else (stockage.modele_actif().get("pdf") or "")
    octets = _octets(pdf)
    if not octets:
        return Response(status_code=404)
    with pymupdf.open(stream=octets, filetype="pdf") as doc:
        if not 0 <= n < doc.page_count:
            return Response(status_code=404)
        png = doc[n].get_pixmap(dpi=max(40, min(dpi, 150)), alpha=False).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})
