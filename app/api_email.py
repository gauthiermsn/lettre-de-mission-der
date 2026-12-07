"""Adresses de l'onglet « E-mail » : les modèles de courriel du CGP."""

from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import donnees, historique
from .donnees import EXEMPLE

routeur = APIRouter()


def textes_par_defaut() -> dict:
    return json.loads((EXEMPLE / "emails.json").read_text(encoding="utf-8"))


def donnees_ecran_email() -> dict:
    return {"emails": donnees.lire("emails.json"), "defaut": textes_par_defaut()}


def _propre(corps: dict) -> dict:
    """Ne garde que ce qui est attendu, avec des longueurs raisonnables."""
    modeles = []
    for m in corps.get("modeles", [])[:20]:
        if not isinstance(m, dict):
            continue
        modeles.append({
            "id": str(m.get("id", ""))[:40] or f"m{len(modeles) + 1}",
            "nom": str(m.get("nom", "") or "Sans nom")[:60],
            "objet": str(m.get("objet", ""))[:300],
            "message": str(m.get("message", ""))[:10000],
            "joindre_pdf": bool(m.get("joindre_pdf", True)),
            "fixe": bool(m.get("fixe", False)),
        })
    if not modeles:
        raise ValueError("Il faut au moins un modèle d'e-mail.")
    ids = [m["id"] for m in modeles]
    par_defaut = corps.get("par_defaut") if corps.get("par_defaut") in ids else ids[0]
    return {"modeles": modeles, "par_defaut": par_defaut, "signature": str(corps.get("signature", ""))[:3000]}


@routeur.post("/api/emails/enregistrer")
async def enregistrer(request: Request) -> JSONResponse:
    try:
        corps = json.loads(await request.body() or b"{}")
        if not isinstance(corps, dict):
            raise ValueError("Demande mal formée.")
        propre = _propre(corps)
    except ValueError as e:
        return JSONResponse({"erreur": str(e) if str(e) else "Demande mal formée."}, status_code=400)
    try:
        donnees.ecrire("emails.json", propre)
    except OSError:
        return JSONResponse({"erreur": "Les modèles n'ont pas pu être enregistrés."}, status_code=500)
    historique.noter("emails", detail=", ".join(m["nom"] for m in propre["modeles"]))
    return JSONResponse(propre)
