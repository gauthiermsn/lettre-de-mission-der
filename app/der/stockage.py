"""Où sont rangés le modèle du cabinet (JSON) et son PDF vierge.

- Tant que le CGP n'a pas déposé son DER : l'exemple fictif (app/exemple/).
- Ensuite : donnees/modele.json et donnees/modele.pdf.
Le PDF déposé n'est jamais modifié. En cas de remplacement, l'ancien est gardé
(donnees/modele_precedent.pdf) : rien n'est supprimé.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .. import donnees
from .analyse import analyser
from .champs import passages_depuis_zones

PDF_CABINET = "modele.pdf"
PDF_EN_COURS = "modele_en_cours.pdf"
PDF_EXEMPLE = "DER_vierge_exemple.pdf"


def modele_actif() -> dict:
    return donnees.lire("modele.json")


def chemin_pdf(modele: dict) -> Path | None:
    """Le PDF vierge qui va avec le modèle (None : pas encore de PDF)."""
    nom = modele.get("pdf")
    if not nom:
        return None
    for d in (donnees.dossier(), donnees.EXEMPLE):
        p = d / nom
        if p.exists():
            return p
    return None


def octets_pdf(modele: dict) -> bytes | None:
    p = chemin_pdf(modele)
    return p.read_bytes() if p else None


def source(modele: dict) -> str:
    """« exemple » tant que le CGP n'a pas enregistré son propre DER."""
    return "cabinet" if (donnees.dossier() / "modele.json").exists() else "exemple"


def garder_en_cours(octets: bytes, nom: str) -> dict:
    """Analyse un DER déposé (sans l'enregistrer encore) et propose les passages."""
    modele = analyser(octets, nom)
    cible = donnees.chemin(PDF_EN_COURS)
    cible.write_bytes(octets)
    modele["pdf"] = PDF_EN_COURS
    return modele


def enregistrer(modele: dict) -> dict:
    """Enregistre le modèle vérifié par le CGP. Le PDF est copié tel quel."""
    zones = [z for z in modele.get("zones", []) if z.get("texte")]
    libres = {k: v for k, v in (modele.get("libres") or {}).items()
              if any("{" + k + "}" in z["texte"] for z in zones)}
    modele = {**modele, "zones": zones, "libres": libres,
              "passages": passages_depuis_zones(zones, libres)}
    if modele.get("pdf") == PDF_EN_COURS:
        en_cours = donnees.chemin(PDF_EN_COURS)
        cabinet = donnees.chemin(PDF_CABINET)
        if cabinet.exists() and cabinet.read_bytes() != en_cours.read_bytes():
            shutil.copyfile(cabinet, donnees.chemin("modele_precedent.pdf"))
        tmp = cabinet.with_suffix(".tmp")
        shutil.copyfile(en_cours, tmp)
        os.replace(tmp, cabinet)
        modele["pdf"] = PDF_CABINET
    donnees.ecrire("modele.json", modele)
    return modele
