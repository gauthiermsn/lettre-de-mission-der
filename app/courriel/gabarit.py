"""Remplir un modèle d'e-mail : « Bonjour [civilité] [nom], … »."""

from __future__ import annotations

import re

CASES = {
    "civilité": "civilite", "civilite": "civilite", "prénom": "prenom", "prenom": "prenom", "nom": "nom",
    "date": "date_rdv", "conseiller": "conseiller", "lieu": "lieu",
}
PARTICULES = {"de", "du", "des", "la", "le", "d'", "van", "von", "der", "den"}


def nom_pour_courriel(nom: str) -> str:
    """« MOREAU » -> « Moreau », « DE LA TOUR » -> « de La Tour », « LEFEBVRE-MARTIN » -> « Lefebvre-Martin »."""
    mots = []
    for i, mot in enumerate((nom or "").split()):
        bas = mot.lower()
        if i > 0 and bas in PARTICULES or (i == 0 and bas in PARTICULES and len(nom.split()) > 1):
            mots.append(bas)
        else:
            mots.append("-".join(p[:1].upper() + p[1:].lower() for p in mot.split("-")))
    return " ".join(mots)


def remplir(texte: str, valeurs: dict[str, str]) -> str:
    """Remplace les cases ; une case inconnue reste telle quelle, une case vide disparaît proprement."""
    def case(m: re.Match) -> str:
        cle = CASES.get(m.group(1).strip().lower())
        if cle is None:
            return m.group(0)
        v = str(valeurs.get(cle, "") or "").strip()
        return nom_pour_courriel(v) if cle == "nom" else v
    resultat = re.sub(r"\[([^\]\n]{1,20})\]", case, texte or "")
    resultat = re.sub(r"[ \t]{2,}", " ", resultat)
    return re.sub(r" +([,.])", r"\1", resultat)


def message_complet(modele: dict, signature: str, valeurs: dict[str, str]) -> tuple[str, str]:
    """(objet, corps) prêts pour le brouillon."""
    objet = remplir(modele.get("objet", ""), valeurs).strip()
    corps = remplir(modele.get("message", ""), valeurs).rstrip()
    if signature and signature.strip():
        corps += "\n\n" + signature.strip()
    return objet, corps
