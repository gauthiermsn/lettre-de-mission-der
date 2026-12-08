"""Serveur local de l'Agent DER : les écrans et les petites adresses /api utilisées par les écrans."""

from __future__ import annotations

import json
import time
from datetime import date
from urllib.parse import unquote

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import donnees, historique
from .api_der import routeur as routeur_der
from .api_email import donnees_ecran_email, routeur as routeur_email
from .api_messagerie import etat as etat_messagerie, routeur as routeur_messagerie
from .api_modele import donnees_ecran_modele, routeur as routeur_modele
from .api_reglages import routeur as routeur_reglages
from .der import stockage
from .donnees import APP, FichierIllisible
from .extraction import Contexte, LectureImpossible, extracteur_par_defaut, lire_octets, lire_texte_colle

app = FastAPI(title="Agent DER", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=APP / "static"), name="static")
templates = Jinja2Templates(directory=APP / "templates")

EXTRACTEUR = extracteur_par_defaut()  # chargé une seule fois, au démarrage

# (adresse, gabarit, libellé du menu)
ECRANS = [
    ("/", "preparer.html", "Préparer un DER"),
    ("/modele", "modele.html", "Mon modèle"),
    ("/email", "email.html", "E-mail"),
    ("/clients", "clients.html", "Clients"),
    ("/journal", "journal.html", "Journal"),
    ("/reglages", "reglages.html", "Connexion et réglages"),
]
ROUTES: dict[str, callable] = {
    "/modele": lambda _chemin: donnees_ecran_modele(),
    "/email": lambda _chemin: donnees_ecran_email(),
    "/clients": lambda _chemin: {"clients": historique.clients()},
    "/journal": lambda _chemin: {"journal": historique.journal()},
}


def compte_rendu_vide() -> dict:
    return {"fichier": "", "valeurs": {}, "objectifs": [], "email": {}}


def donnees_ecran(chemin: str) -> dict:
    if chemin == "/":
        return {"modele": stockage.modele_actif(), "compte_rendu": compte_rendu_vide(),
                "reglages": donnees.lire("reglages.json"), "emails": donnees.lire("emails.json"),
                "messagerie": etat_messagerie()}
    if chemin == "/reglages":
        return {"reglages": donnees.lire("reglages.json"), "messagerie": etat_messagerie()}
    return {}


def _route(chemin: str, gabarit: str):
    def page(request: Request) -> HTMLResponse:
        contexte = {"menu": ECRANS, "actif": chemin}
        try:
            contexte["donnees"] = ROUTES.get(chemin, donnees_ecran)(chemin)
        except FichierIllisible as e:
            contexte["erreur"] = str(e)
            gabarit_final = "erreur.html"
        else:
            gabarit_final = gabarit
        return templates.TemplateResponse(request, gabarit_final, contexte)

    return page


def enregistrer_ecrans() -> None:
    for chemin, gabarit, _ in ECRANS:
        app.add_api_route(chemin, _route(chemin, gabarit), response_class=HTMLResponse)


# ---------- Extraction ----------

def erreur(message: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"erreur": message}, status_code=code)


def _extraire(texte: str, nom: str, t_lecture: float) -> JSONResponse:
    try:
        modele = stockage.modele_actif()
        reglages = donnees.lire("reglages.json")
    except FichierIllisible as e:
        return erreur(str(e), 500)
    contexte = Contexte(date_depot=date.today(), conseiller=reglages.get("conseiller", ""),
                        cabinet=modele.get("cabinet", ""))
    debut = time.perf_counter()
    try:
        resultat = EXTRACTEUR.extraire(texte, modele, contexte).vers_dict()
    except Exception:  # un texte bizarre ne doit jamais faire planter l'écran
        return erreur("Le compte rendu a été lu, mais pas analysé. Remplissez les cases à la main.", 422)
    t_extraction = time.perf_counter() - debut
    resultat.update({"fichier": nom, "temps_lecture_ms": round(t_lecture * 1000),
                     "temps_extraction_ms": round(t_extraction * 1000)})
    return JSONResponse(resultat)


@app.post("/api/extraire")
async def api_extraire(request: Request, nom: str = "compte_rendu") -> JSONResponse:
    """Le fichier arrive tel quel dans le corps de la requête (pas de formulaire)."""
    nom = unquote(nom)[:200]
    debut = time.perf_counter()
    try:
        texte = lire_octets(await request.body(), nom)
    except LectureImpossible as e:
        return erreur(str(e))
    return _extraire(texte, nom, time.perf_counter() - debut)


@app.post("/api/extraire-texte")
async def api_extraire_texte(request: Request) -> JSONResponse:
    debut = time.perf_counter()
    try:
        corps = json.loads(await request.body() or b"{}")
        texte = lire_texte_colle(str(corps.get("texte", "")))
    except (ValueError, AttributeError):
        return erreur("Le texte collé n'a pas pu être lu.")
    except LectureImpossible as e:
        return erreur(str(e))
    return _extraire(texte, "Texte collé", time.perf_counter() - debut)


app.include_router(routeur_modele)
app.include_router(routeur_der)
app.include_router(routeur_email)
app.include_router(routeur_messagerie)
app.include_router(routeur_reglages)
enregistrer_ecrans()
