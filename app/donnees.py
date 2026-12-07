"""Données locales du CGP (réglages, modèle, e-mails, historique).

Rangées dans un dossier « donnees » :
- en développement : à la racine du projet (ignoré par git) ;
- dans le .exe : à côté du programme.
La variable d'environnement AGENT_DER_DONNEES permet de choisir un autre dossier (tests).

Si un fichier n'existe pas encore, on part de l'exemple fictif livré avec l'application.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "app"
EXEMPLE = APP / "exemple"


class FichierIllisible(Exception):
    """Un fichier JSON est absent ou mal écrit ; le message est destiné au CGP."""


def dossier() -> Path:
    choisi = os.environ.get("AGENT_DER_DONNEES")
    if choisi:
        d = Path(choisi)
    elif getattr(sys, "frozen", False):
        d = Path(sys.executable).resolve().parent / "donnees"
    else:
        d = Path(__file__).resolve().parent.parent / "donnees"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        # Dossier du programme non modifiable (ex. Program Files) : on range dans le profil Windows.
        d = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Agent DER" / "donnees"
        d.mkdir(parents=True, exist_ok=True)
    return d


def chemin(nom: str) -> Path:
    return dossier() / nom


def _lire(fichier: Path, nom: str) -> dict | list:
    try:
        return json.loads(fichier.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FichierIllisible(f"Le fichier {nom} est introuvable.")
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        ligne = getattr(e, "lineno", "?")
        raise FichierIllisible(
            f"Le fichier {nom} est mal écrit (ligne {ligne}) : vérifiez les virgules et les guillemets."
        )


def lire(nom: str, defaut=None):
    """Lit donnees/<nom> ; sinon l'exemple fictif app/exemple/<nom> ; sinon `defaut`."""
    local = chemin(nom)
    if local.exists():
        return _lire(local, nom)
    if (EXEMPLE / nom).exists():
        return _lire(EXEMPLE / nom, nom)
    if defaut is not None:
        return defaut
    raise FichierIllisible(f"Le fichier {nom} est introuvable.")


def ecrire(nom: str, contenu) -> None:
    """Écrit d'abord un fichier temporaire, puis le renomme : jamais de fichier à moitié écrit."""
    cible = chemin(nom)
    tmp = cible.with_suffix(cible.suffix + ".tmp")
    tmp.write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, cible)
