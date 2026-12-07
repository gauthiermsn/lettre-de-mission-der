"""Historique local : ce que l'application a fait (DER créés, brouillons préparés, réglages).

Rangé dans donnees/historique.json, sur cet ordinateur uniquement (jamais sur GitHub, jamais envoyé).
Sert aux écrans « Clients » et « Journal ».
"""

from __future__ import annotations

import threading
import unicodedata
from datetime import datetime

from . import donnees

FICHIER = "historique.json"
MAX_EVENEMENTS = 5000
_verrou = threading.Lock()

LIBELLES = {
    "der": "DER créé",
    "brouillon": "Brouillon préparé",
    "modele": "Modèle de DER enregistré",
    "reglages": "Réglages modifiés",
    "messagerie": "Messagerie",
    "emails": "Modèles d'e-mail enregistrés",
}


def _mettre_de_cote() -> None:
    """Historique abîmé : on le garde de côté (jamais effacé) avant de repartir de zéro."""
    chemin = donnees.dossier() / FICHIER
    if chemin.exists():
        chemin.replace(chemin.with_name(f"historique_abime_{datetime.now():%Y%m%d_%H%M%S}.json"))


def _lire(reparer: bool = False) -> list[dict]:
    try:
        contenu = donnees.lire(FICHIER, defaut={"evenements": []})
    except donnees.FichierIllisible:
        if reparer:
            _mettre_de_cote()
        return []  # on ne plante jamais
    evenements = contenu.get("evenements", []) if isinstance(contenu, dict) else []
    return [e for e in evenements if isinstance(e, dict)]


def noter(type_: str, **details) -> None:
    """Ajoute une ligne au journal. Ne fait jamais planter l'action qui l'appelle."""
    try:
        with _verrou:
            evenements = _lire(reparer=True)
            propres = {k: str(v)[:300] for k, v in details.items() if v not in (None, "")}
            evenements.append({"quand": datetime.now().isoformat(timespec="seconds"), "type": type_, **propres})
            donnees.ecrire(FICHIER, {"evenements": evenements[-MAX_EVENEMENTS:]})
    except Exception:
        pass


def journal() -> list[dict]:
    """Du plus récent au plus ancien, avec un libellé lisible."""
    return [{**e, "libelle": LIBELLES.get(e.get("type", ""), e.get("type", ""))} for e in reversed(_lire())]


def _cle(e: dict) -> str:
    brut = f"{e.get('nom', '')}|{e.get('prenom', '')}".lower()
    sans = "".join(c for c in unicodedata.normalize("NFD", brut) if unicodedata.category(c) != "Mn")
    return sans if sans.strip("|") else (e.get("email", "") or "").lower()


def clients() -> list[dict]:
    """Un client par nom + prénom, avec son dernier DER et son dernier brouillon."""
    fiches: dict[str, dict] = {}
    for e in _lire():
        if e.get("type") not in ("der", "brouillon"):
            continue
        cle = _cle(e)
        if not cle:
            continue
        f = fiches.setdefault(cle, {"client": "", "email": "", "nb_der": 0, "dernier_der": None, "dernier_brouillon": None})
        f["client"] = e.get("client") or f["client"]
        f["email"] = e.get("email") or f["email"]
        if e["type"] == "der":
            f["nb_der"] += 1
            f["dernier_der"] = {"quand": e["quand"], "fichier": e.get("fichier", "")}
        else:
            f["dernier_brouillon"] = {"quand": e["quand"], "messagerie": e.get("messagerie", ""), "modele": e.get("modele", "")}
    liste = list(fiches.values())
    for f in liste:
        dates = [x["quand"] for x in (f["dernier_der"], f["dernier_brouillon"]) if x]
        f["derniere_action"] = max(dates) if dates else ""
    return sorted(liste, key=lambda f: f["derniere_action"], reverse=True)
