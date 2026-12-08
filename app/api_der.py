"""Adresses du remplissage du DER : aperçu, création du PDF, ouverture."""

from __future__ import annotations

import base64
import json
import re
import time
import unicodedata
from datetime import date
from pathlib import Path

import pymupdf
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from . import donnees, historique
from .der import stockage
from .der.remplir import remplir, restes_anciens, verifier_reste_identique

routeur = APIRouter()
DOSSIER_DER = "DER créés"


def dossier_der() -> Path:
    d = donnees.dossier() / DOSSIER_DER
    d.mkdir(parents=True, exist_ok=True)
    return d


def _erreur(message: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"erreur": message}, status_code=code)


def nom_fichier(nom_client: str, jour: date | None = None) -> str:
    propre = unicodedata.normalize("NFD", nom_client or "")
    propre = re.sub(r"[^A-Za-z0-9-]+", "", propre.encode("ascii", "ignore").decode()) or "client"
    return f"DER_{propre.upper()}_{(jour or date.today()).isoformat()}.pdf"


def _sans_ecraser(dossier: Path, nom: str) -> Path:
    cible = dossier / nom
    n = 2
    while cible.exists():
        cible = dossier / f"{Path(nom).stem}_{n}.pdf"
        n += 1
    return cible


def _preparer(corps: dict) -> tuple[bytes, dict, dict]:
    """Remplit le DER à partir de ce que l'écran envoie. Renvoie (pdf, rapport, infos)."""
    modele = stockage.modele_actif()
    octets_modele = stockage.octets_pdf(modele)
    if not octets_modele:
        raise ValueError("Aucun DER vierge : déposez-le dans « Mon modèle ».")
    reglages = donnees.lire("reglages.json")
    valeurs = {k: str(v) for k, v in (corps.get("valeurs") or {}).items() if isinstance(v, (str, int, float))}
    valeurs.setdefault("lieu", reglages.get("lieu", ""))
    valeurs.setdefault("conseiller", reglages.get("conseiller", ""))
    for cle in ("email", "date_rdv"):
        if cle in (corps.get("email") or {}):
            valeurs.setdefault(cle, str(corps["email"][cle] or ""))
    support = str(corps.get("support") or reglages.get("support_defaut", ""))
    objectifs = [o for o in (corps.get("objectifs") or []) if isinstance(o, dict)]
    debut = time.perf_counter()
    pdf, rapport = remplir(octets_modele, modele, valeurs, objectifs, str(corps.get("informations") or ""), support)
    t_remplir = time.perf_counter() - debut
    differentes = verifier_reste_identique(octets_modele, pdf, rapport.zones_modifiees)
    restes = restes_anciens(pdf, modele, rapport.ecrits)  # données d'un ancien client encore présentes ?
    avertissements = list(rapport.avertissements)
    if any("charlie" in v.lower() for v in valeurs.values()) or "charlie" in str(corps.get("informations", "")).lower():
        avertissements.append("Le mot « Charlie » figure dans une case : vérifiez que c'est bien voulu.")
    infos = {
        "avertissements": avertissements,
        "reste_identique": not differentes,
        "pages_differentes": differentes,
        "polices_exactes": rapport.polices_exactes,
        "passages_modele": len(modele.get("zones", [])),
        "temps_ms": round(t_remplir * 1000),
        "nom": valeurs.get("nom", ""),
        "restes_anciens": restes,
    }
    return pdf, modele, infos


async def _corps(request: Request) -> dict:
    corps = json.loads(await request.body() or b"{}")
    if not isinstance(corps, dict):
        raise ValueError
    return corps


@routeur.post("/api/der/apercu")
async def apercu(request: Request) -> JSONResponse:
    """Le DER rempli, en images (une par page), pour l'aperçu de l'écran."""
    debut = time.perf_counter()
    try:
        pdf, _modele, infos = _preparer(await _corps(request))
    except ValueError as e:
        return _erreur(str(e) or "Demande mal formée.")
    except Exception:
        return _erreur("L'aperçu n'a pas pu être préparé.", 500)
    pages = []
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        for page in doc:
            png = page.get_pixmap(dpi=70, alpha=False).tobytes("png")
            pages.append("data:image/png;base64," + base64.b64encode(png).decode())
    infos["pages"] = pages
    infos["temps_total_ms"] = round((time.perf_counter() - debut) * 1000)
    return JSONResponse(infos)


class CreationImpossible(Exception):
    """Le DER n'a pas pu être créé ; message destiné au CGP."""


def creer_fichier(corps: dict) -> dict:
    """Remplit le DER et l'enregistre dans donnees/DER créés/ (jamais par-dessus un autre)."""
    debut = time.perf_counter()
    try:
        pdf, _modele, infos = _preparer(corps)
    except ValueError as e:
        raise CreationImpossible(str(e) or "Demande mal formée.")
    except Exception:
        raise CreationImpossible("Le DER n'a pas pu être créé.")
    try:
        cible = _sans_ecraser(dossier_der(), nom_fichier(infos["nom"]))
        cible.write_bytes(pdf)
    except OSError:
        raise CreationImpossible("Le DER n'a pas pu être enregistré sur cet ordinateur.")
    infos.update({"fichier": cible.name, "chemin": str(cible), "dossier": str(cible.parent),
                  "temps_total_ms": round((time.perf_counter() - debut) * 1000)})
    v = corps.get("valeurs") or {}
    historique.noter("der", client=" ".join(str(v.get(k) or "") for k in ("civilite", "prenom", "nom")).strip(),
                     nom=v.get("nom"), prenom=v.get("prenom"), email=(corps.get("email") or {}).get("email"),
                     fichier=cible.name)
    return infos


@routeur.post("/api/der/creer")
async def creer(request: Request) -> JSONResponse:
    try:
        infos = creer_fichier(await _corps(request))
    except ValueError:
        return _erreur("Demande mal formée.")
    except CreationImpossible as e:
        return _erreur(str(e))
    return JSONResponse(infos)


@routeur.get("/api/der/fichier")
def fichier(nom: str) -> Response:
    """Ouvre un DER créé (dans le navigateur). Seuls les fichiers du dossier « DER créés »."""
    cible = (dossier_der() / Path(nom).name)
    if cible.suffix.lower() != ".pdf" or not cible.is_file():
        return Response("DER introuvable.", status_code=404)
    return FileResponse(cible, media_type="application/pdf", filename=cible.name, content_disposition_type="inline")
