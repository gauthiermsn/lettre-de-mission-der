"""Ce que peut devenir un passage du DER : le catalogue des cases."""

from __future__ import annotations

import re

# id -> (nom affiché, type, options). L'ordre est celui des cases à l'écran.
CHAMPS: dict[str, dict] = {
    "civilite": {"nom": "Civilité", "type": "choix", "options": ["Monsieur", "Madame"]},
    "prenom": {"nom": "Prénom", "type": "texte"},
    "nom": {"nom": "Nom", "type": "texte"},
    "date_remise": {"nom": "Date de remise", "type": "date"},
    "adresse": {"nom": "Adresse", "type": "texte"},
    "email": {"nom": "E-mail du client", "type": "texte"},
    "date_rdv": {"nom": "Date du rendez-vous", "type": "date"},
}
# Ces valeurs viennent des réglages, pas du compte rendu (lecture seule à l'écran).
REGLAGES = {"lieu": "Lieu", "conseiller": "Conseiller", "support": "Support de remise"}
# Remplis tout seuls, jamais affichés comme une case : l'accord (« soussigné{e} ») et la phrase du support.
AUTOMATIQUES = {"e", "support_phrase"}

# Libellé trouvé devant un pointillé -> ce qu'il devient. Le premier qui correspond gagne ;
# on regarde la fin du libellé (« Remis le … par … » : « par » -> conseiller).
REGLES_LIBELLE: list[tuple[re.Pattern, str]] = [
    (re.compile(p, re.IGNORECASE), t) for p, t in [
        (r"(?:fait|sign[ée]) [àa]\s*:?$", "{lieu}"),
        (r"\bpar\s*:?$|conseill(?:er|[eè]re)\s*:?$|interlocuteur\s*:?$", "{conseiller}"),
        (r"support(?: de remise)?\s*:?$", "{support}"),
        (r"(?:e-?mail|courriel|adresse (?:e-?mail|électronique))\s*:?$", "{email}"),
        (r"(?:demeurant|domicili[ée]e?|r[ée]sidant|adresse(?: postale)?)\s*(?:au|à|:)?\s*:?$", "{adresse}"),
        (r"civilit[ée]\s*:?$", "{civilite}"),
        (r"pr[ée]nom\s*:?$", "{prenom}"),
        (r"(?:nom de famille|\bnom)\s*:?$", "{nom}"),
        (r"(?:remis|remise|d[ée]livr[ée]|transmis)\s+[àa]\s*:?$|\bclient(?:e)?\s*:?$|nom et pr[ée]nom\s*:?$|"
         r"pr[ée]nom et nom\s*:?$|madame,? monsieur\s*:?$|entre\s*:?$|souscripteur\s*:?$", "{civilite} {prenom} {nom}"),
        (r"(?:remis|remise|d[ée]livr[ée]|transmis|[ée]tabli|sign[ée])\s+le\s*:?$|date de (?:remise|signature)\s*:?$|"
         r"\ble\s*:?$|en date du\s*:?$|date\s*:?$", "{date_remise}"),
        (r"(?:rendez-vous|entretien|rdv)(?: du)?\s*:?$", "{date_rdv}"),
    ]
]


def gabarit_pour(libelle: str) -> str:
    """« Remis à : » -> « {civilite} {prenom} {nom} » ; inconnu -> ''."""
    libelle = " ".join(libelle.split()).strip(" :")
    for motif, gabarit in REGLES_LIBELLE:
        if motif.search(libelle):
            return gabarit
    return ""


def champs_du_gabarit(gabarit: str) -> list[str]:
    return re.findall(r"\{(\w+)\}", gabarit or "")


def nom_du_champ(cle: str, passages: list[dict] | None = None) -> str:
    if cle in CHAMPS:
        return CHAMPS[cle]["nom"]
    if cle in REGLAGES:
        return REGLAGES[cle]
    for p in passages or []:
        if p.get("id") == cle:
            return p.get("nom", cle)
    return cle


def remplir_gabarit(gabarit: str, valeurs: dict[str, str]) -> str:
    texte = re.sub(r"\{(\w+)\}", lambda m: str(valeurs.get(m.group(1), "") or "").strip(), gabarit or "")
    return " ".join(texte.split())


def passages_depuis_zones(zones: list[dict], libres: dict[str, str] | None = None) -> list[dict]:
    """Les cases de l'écran « Préparer » : une par champ client utilisé dans le DER."""
    utilises: list[str] = []
    for z in zones:
        for c in champs_du_gabarit(z.get("texte", "")):
            if c not in utilises and c not in REGLAGES and c not in AUTOMATIQUES:
                utilises.append(c)
    ordre = list(CHAMPS)
    utilises.sort(key=lambda c: ordre.index(c) if c in ordre else len(ordre))
    passages = []
    for c in utilises:
        if c in CHAMPS:
            passages.append({"id": c, "champ": c, **CHAMPS[c]})
        else:  # passage inconnu : une case vide (rouge), à remplir à la main
            passages.append({"id": c, "champ": "", "nom": (libres or {}).get(c, "Autre passage"), "type": "texte"})
    return passages
