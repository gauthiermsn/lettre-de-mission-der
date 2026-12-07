"""Serveur local de l'Agent DER : affiche les 4 écrans."""

import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

DOSSIER = Path(__file__).parent
EXEMPLE = DOSSIER / "exemple"  # données fictives, en attendant les vraies étapes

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


class FichierIllisible(Exception):
    """Un fichier JSON est absent ou mal écrit."""


def lire_json(nom: str) -> dict:
    """Relit le fichier à chaque appel : une modification se voit en rechargeant la page."""
    chemin = EXEMPLE / nom
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FichierIllisible(f"Le fichier {nom} est introuvable.")
    except json.JSONDecodeError as e:
        raise FichierIllisible(
            f"Le fichier {nom} est mal écrit (ligne {e.lineno}, colonne {e.colno}) : "
            "vérifiez les virgules et les guillemets."
        )


def donnees_ecran(chemin: str) -> dict:
    if chemin == "/":
        return {
            "modele": lire_json("modele.json"),
            "compte_rendu": lire_json("compte_rendu.json"),
            "reglages": lire_json("reglages.json"),
        }
    if chemin == "/reglages":
        return {"reglages": lire_json("reglages.json")}
    return {}


def _route(chemin: str, gabarit: str):
    def page(request: Request) -> HTMLResponse:
        contexte = {"menu": ECRANS, "actif": chemin}
        try:
            contexte["donnees"] = donnees_ecran(chemin)
        except FichierIllisible as e:
            contexte["erreur"] = str(e)
            gabarit_final = "erreur.html"
        else:
            gabarit_final = gabarit
        return templates.TemplateResponse(request, gabarit_final, contexte)

    return page


for chemin, gabarit, _ in ECRANS:
    app.add_api_route(chemin, _route(chemin, gabarit), response_class=HTMLResponse)
