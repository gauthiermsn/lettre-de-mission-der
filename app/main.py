"""Serveur local de l'Agent DER : affiche les 4 écrans (étape 1, sans logique)."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

DOSSIER = Path(__file__).parent

app = FastAPI(title="Agent DER", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=DOSSIER / "static"), name="static")
templates = Jinja2Templates(directory=DOSSIER / "templates")

# (adresse, gabarit, libellé du menu)
ECRANS = [
    ("/", "preparer.html", "Préparer un DER"),
    ("/modele", "modele.html", "Mon modèle"),
    ("/email", "email.html", "E-mail"),
    ("/reglages", "reglages.html", "Connexion et réglages"),
]


def _route(chemin: str, gabarit: str):
    def page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request, gabarit, {"menu": ECRANS, "actif": chemin}
        )

    return page


for chemin, gabarit, _ in ECRANS:
    app.add_api_route(chemin, _route(chemin, gabarit), response_class=HTMLResponse)
