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
from .comparaison import comparer, preparer_modele

PDF_CABINET = "modele.pdf"
PDF_AUTRE = "modele_autre.pdf"            # le 2e DER rempli (pour l'aperçu côte à côte)
PDF_EN_COURS = "modele_en_cours.pdf"
PDF_EN_COURS_DEPOTS = {"1": "modele_en_cours_1.pdf", "2": "modele_en_cours_2.pdf"}
PDF_EXEMPLE = "DER_vierge_exemple.pdf"
# Les seuls PDF que l'écran peut demander à afficher
PDF_AFFICHABLES = {PDF_CABINET, PDF_AUTRE, PDF_EN_COURS, PDF_EXEMPLE, *PDF_EN_COURS_DEPOTS.values()}


def modele_actif() -> dict:
    return preparer_modele(donnees.lire("modele.json"))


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
    """Analyse un DER vierge déposé (sans l'enregistrer encore) et propose les passages."""
    modele = analyser(octets, nom)
    cible = donnees.chemin(PDF_EN_COURS)
    cible.write_bytes(octets)
    modele["pdf"] = PDF_EN_COURS
    return preparer_modele(modele)


def deposer_rempli(cote: str, octets: bytes, nom: str) -> dict:
    """Un des 2 DER remplis. Dès que les 2 sont là : la comparaison. Reste sur cet ordinateur."""
    from .analyse import ouvrir
    ouvrir(octets).close()   # message clair si le PDF est illisible
    donnees.chemin(PDF_EN_COURS_DEPOTS[cote]).write_bytes(octets)
    noms = donnees.lire("modele_depots.json", defaut={})
    noms[cote] = nom
    donnees.ecrire("modele_depots.json", noms)
    autre_cote = "2" if cote == "1" else "1"
    chemin_autre = donnees.chemin(PDF_EN_COURS_DEPOTS[autre_cote])
    if not chemin_autre.exists():
        return {"attente": autre_cote, "deposes": noms}
    a = donnees.chemin(PDF_EN_COURS_DEPOTS["1"]).read_bytes()
    b = donnees.chemin(PDF_EN_COURS_DEPOTS["2"]).read_bytes()
    modele = comparer(a, b, noms.get("1", "DER 1.pdf"), noms.get("2", "DER 2.pdf"))
    modele["pdf"] = PDF_EN_COURS_DEPOTS["1" if modele["base"] == "a" else "2"]
    modele["pdf_autre"] = PDF_EN_COURS_DEPOTS["2" if modele["base"] == "a" else "1"]
    modele["deposes"] = noms
    return modele


def enregistrer(modele: dict) -> dict:
    """Enregistre le modèle vérifié par le CGP. Le PDF est copié tel quel."""
    ids_cases = {c["id"] for c in modele.get("cases", [])}
    zones = [z for z in modele.get("zones", []) if z.get("texte") and (not ids_cases or z.get("case") in ids_cases)]
    for c in modele.get("cases", []):
        c["zones"] = [z["id"] for z in zones if z.get("case") == c["id"]]
    modele = {**modele, "zones": zones, "cases": [c for c in modele.get("cases", []) if c["zones"]]}
    modele.pop("deposes", None)
    modele = preparer_modele(modele)
    if modele.get("pdf_autre") in PDF_EN_COURS_DEPOTS.values():
        source_autre = donnees.chemin(modele["pdf_autre"])
        if source_autre.exists():
            shutil.copyfile(source_autre, donnees.chemin(PDF_AUTRE))
            modele["pdf_autre"] = PDF_AUTRE
    if modele.get("pdf") in (PDF_EN_COURS, *PDF_EN_COURS_DEPOTS.values()):
        en_cours = donnees.chemin(modele["pdf"])
        cabinet = donnees.chemin(PDF_CABINET)
        if cabinet.exists() and cabinet.read_bytes() != en_cours.read_bytes():
            shutil.copyfile(cabinet, donnees.chemin("modele_precedent.pdf"))
        tmp = cabinet.with_suffix(".tmp")
        shutil.copyfile(en_cours, tmp)
        os.replace(tmp, cabinet)
        modele["pdf"] = PDF_CABINET
    donnees.ecrire("modele.json", modele)
    return modele
