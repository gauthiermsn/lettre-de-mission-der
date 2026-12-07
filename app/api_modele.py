"""Adresses de l'écran « Mon modèle » : déposer le DER vierge, vérifier les passages, enregistrer."""

from __future__ import annotations

import json
from urllib.parse import unquote

import pymupdf
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from . import historique
from .der import stockage
from .der.analyse import ModeleIllisible, chercher
from .der.champs import CHAMPS, REGLAGES

routeur = APIRouter()

# Ce que peut devenir un passage (liste de choix de l'écran)
DEVIENT = [
    ["{civilite} {prenom} {nom}", "Civilité · prénom · nom"],
    ["{prenom} {nom}", "Prénom · nom"],
    *[["{" + k + "}", v["nom"]] for k, v in CHAMPS.items()],
    *[["{" + k + "}", f"{v} (réglages)"] for k, v in REGLAGES.items()],
]


def _erreur(message: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"erreur": message}, status_code=code)


def _avec_pages(modele: dict) -> dict:
    """Ajoute la taille de chaque page (pour placer les repères jaunes sur l'aperçu)."""
    octets = stockage.octets_pdf(modele)
    tailles = []
    if octets:
        with pymupdf.open(stream=octets, filetype="pdf") as doc:
            tailles = [[p.rect.width, p.rect.height] for p in doc]
    return {**modele, "tailles_pages": tailles}


def donnees_ecran_modele() -> dict:
    modele = stockage.modele_actif()
    return {"modele": _avec_pages(modele), "source": stockage.source(modele), "devient": DEVIENT}


@routeur.post("/api/modele/analyser")
async def analyser(request: Request, nom: str = "DER.pdf") -> JSONResponse:
    nom = unquote(nom)[:200]
    octets = await request.body()  # toujours lire le fichier avant de répondre (sinon Windows coupe parfois la connexion)
    if not nom.lower().endswith(".pdf"):
        return _erreur("Déposez le DER vierge du cabinet au format PDF.")
    if len(octets) > 30 * 1024 * 1024:
        return _erreur("Ce PDF est trop lourd (plus de 30 Mo).")
    try:
        modele = stockage.garder_en_cours(octets, nom)
    except ModeleIllisible as e:
        return _erreur(str(e))
    except Exception:
        return _erreur("Ce PDF n'a pas pu être analysé. Vérifiez qu'il s'ouvre bien, puis réessayez.")
    return JSONResponse(_avec_pages(modele))


@routeur.post("/api/modele/chercher")
async def chercher_passage(request: Request) -> JSONResponse:
    try:
        corps = json.loads(await request.body() or b"{}")
        texte = str(corps.get("texte", ""))[:200]
        modele = corps.get("modele") or stockage.modele_actif()
    except (ValueError, AttributeError):
        return _erreur("Demande mal formée.")
    octets = stockage.octets_pdf(modele)
    if not octets:
        return _erreur("Déposez d'abord le DER vierge du cabinet.")
    try:
        trouves = chercher(octets, texte)
    except Exception:
        return _erreur("La recherche dans le PDF a échoué.")
    if not trouves:
        return _erreur(f"« {texte} » n'a pas été trouvé dans le PDF. Recopiez-le exactement comme il est écrit.")
    return JSONResponse({"zones": trouves})


@routeur.post("/api/modele/enregistrer")
async def enregistrer(request: Request) -> JSONResponse:
    try:
        modele = json.loads(await request.body() or b"{}")
        if not isinstance(modele, dict) or not isinstance(modele.get("zones", []), list):
            raise ValueError
    except ValueError:
        return _erreur("Le modèle envoyé est mal formé.")
    if not stockage.octets_pdf(modele):
        return _erreur("Le PDF du modèle est introuvable : déposez-le à nouveau.")
    modele.pop("tailles_pages", None)
    try:
        modele = stockage.enregistrer(modele)
    except OSError:
        return _erreur("Le modèle n'a pas pu être enregistré sur cet ordinateur.", 500)
    historique.noter("modele", detail=f"{modele.get('fichier', '')} · {len(modele.get('zones', []))} passage(s)")
    return JSONResponse(_avec_pages(modele))


@routeur.get("/api/modele/page")
def page_png(n: int = 0, en_cours: int = 0, dpi: int = 80) -> Response:
    """Image d'une page du DER vierge (aperçu de l'écran « Mon modèle »)."""
    modele = {"pdf": stockage.PDF_EN_COURS} if en_cours else stockage.modele_actif()
    octets = stockage.octets_pdf(modele)
    if not octets:
        return Response(status_code=404)
    with pymupdf.open(stream=octets, filetype="pdf") as doc:
        if not 0 <= n < doc.page_count:
            return Response(status_code=404)
        png = doc[n].get_pixmap(dpi=max(40, min(dpi, 150)), alpha=False).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})
