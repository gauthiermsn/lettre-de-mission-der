"""Adresse de l'écran « Connexion et réglages » : les informations du cabinet."""

from __future__ import annotations

import json
import re
from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import donnees, historique

routeur = APIRouter()
SUPPORTS = ("Électronique", "Papier")


def date_valide(texte: str) -> str | None:
    """« 31/12/2026 » ou « 2026-12-31 » -> « 31/12/2026 » ; None si illisible. Vide accepté."""
    t = (texte or "").strip()
    if not t:
        return ""
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t)
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
    try:
        if m:
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        elif iso:
            d = date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        else:
            return None
    except ValueError:
        return None
    return d.strftime("%d/%m/%Y")


@routeur.post("/api/reglages")
async def enregistrer(request: Request) -> JSONResponse:
    try:
        corps = json.loads(await request.body() or b"{}")
        if not isinstance(corps, dict):
            raise ValueError
    except ValueError:
        return JSONResponse({"erreur": "Demande mal formée."}, status_code=400)
    nouveaux = {
        "lieu": " ".join(str(corps.get("lieu", "")).split())[:80],
        "conseiller": " ".join(str(corps.get("conseiller", "")).split())[:80],
    }
    for cle, nom in (("rc_pro_fin", "RC Pro"), ("orias_fin", "ORIAS")):
        d = date_valide(str(corps.get(cle, "")))
        if d is None:
            return JSONResponse({"erreur": f"Date {nom} illisible : écrivez-la comme 31/12/2026."}, status_code=400)
        nouveaux[cle] = d
    support = str(corps.get("support_defaut", "Électronique"))
    nouveaux["support_defaut"] = support if support in SUPPORTS else "Électronique"
    reglages = donnees.lire("reglages.json")
    reglages.update(nouveaux)  # la messagerie et l'adresse Gmail ne bougent pas
    try:
        donnees.ecrire("reglages.json", reglages)
    except OSError:
        return JSONResponse({"erreur": "Les réglages n'ont pas pu être enregistrés."}, status_code=500)
    historique.noter("reglages", detail="Infos du cabinet")
    return JSONResponse(nouveaux)
