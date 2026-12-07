"""Adresses de la messagerie : choix (Outlook / Gmail / autre), connexion Gmail, « Créer le brouillon ».

Rien n'est jamais envoyé : on prépare un brouillon, le CGP l'envoie lui-même.
Le mot de passe d'application Gmail ne passe que par le coffre Windows (keyring) :
il n'est jamais écrit dans un fichier ni renvoyé à l'écran.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import donnees, historique
from .api_der import CreationImpossible, creer_fichier
from .courriel import messagerie as mes
from .courriel.gabarit import message_complet

routeur = APIRouter()
MESSAGERIES = ("outlook", "gmail", "autre")
RE_GMAIL = re.compile(r"^[\w.+-]+@(?:gmail\.com|googlemail\.com|[\w-]+(?:\.[\w-]+)+)$", re.IGNORECASE)


def _erreur(message: str, code: int = 400, **extra) -> JSONResponse:
    return JSONResponse({"erreur": message, **extra}, status_code=code)


async def _corps(request: Request) -> dict:
    corps = json.loads(await request.body() or b"{}")
    if not isinstance(corps, dict):
        raise ValueError
    return corps


def etat() -> dict:
    r = donnees.lire("reglages.json")
    adresse = r.get("gmail_adresse", "")
    return {
        "messagerie": r.get("messagerie", ""),
        "outlook_installe": mes.outlook_installe(),
        "gmail_adresse": adresse,
        "gmail_connecte": bool(adresse and mes.mot_de_passe_gmail(adresse)),
    }


def _modifier_reglages(**valeurs) -> dict:
    r = donnees.lire("reglages.json")
    r.update(valeurs)
    donnees.ecrire("reglages.json", r)
    return r


@routeur.get("/api/messagerie/etat")
def api_etat() -> JSONResponse:
    return JSONResponse(etat())


@routeur.post("/api/messagerie/choisir")
async def choisir(request: Request) -> JSONResponse:
    try:
        choix = str((await _corps(request)).get("messagerie", ""))
    except ValueError:
        return _erreur("Demande mal formée.")
    if choix not in MESSAGERIES:
        return _erreur("Messagerie inconnue.")
    _modifier_reglages(messagerie=choix)
    historique.noter("messagerie", detail=f"Messagerie choisie : {choix}")
    return JSONResponse(etat())


@routeur.post("/api/messagerie/gmail")
async def connecter_gmail(request: Request) -> JSONResponse:
    """Teste l'adresse et le mot de passe d'application, puis range le mot de passe dans le coffre Windows."""
    try:
        corps = await _corps(request)
    except ValueError:
        return _erreur("Demande mal formée.")
    adresse = str(corps.get("adresse", "")).strip().lower()
    mot_de_passe = str(corps.get("mot_de_passe", "")).strip()
    if not RE_GMAIL.match(adresse):
        return _erreur("Adresse Gmail invalide.")
    if len(mot_de_passe.replace(" ", "")) < 8:
        return _erreur("Mot de passe d'application trop court (16 lettres, donné par Google).")
    try:
        mes.tester_gmail(adresse, mot_de_passe)
    except mes.BrouillonImpossible as e:
        return _erreur(str(e))
    try:
        mes.enregistrer_mot_de_passe_gmail(adresse, mot_de_passe.replace(" ", ""))
    except Exception:
        return _erreur("Le coffre Windows n'a pas accepté le mot de passe.", 500)
    _modifier_reglages(gmail_adresse=adresse, messagerie="gmail")
    historique.noter("messagerie", detail="Gmail connecté")
    return JSONResponse(etat())


@routeur.post("/api/messagerie/gmail/deconnecter")
def deconnecter_gmail() -> JSONResponse:
    r = donnees.lire("reglages.json")
    if r.get("gmail_adresse"):
        mes.oublier_mot_de_passe_gmail(r["gmail_adresse"])
    _modifier_reglages(gmail_adresse="", messagerie="" if r.get("messagerie") == "gmail" else r.get("messagerie", ""))
    historique.noter("messagerie", detail="Gmail déconnecté")
    return JSONResponse(etat())


def _valeurs_courriel(der: dict, reglages: dict) -> dict:
    v = {k: str(x or "") for k, x in (der.get("valeurs") or {}).items() if isinstance(x, (str, int, float, type(None)))}
    e = der.get("email") or {}
    v["date_rdv"] = str(e.get("date_rdv") or "")
    v.setdefault("conseiller", reglages.get("conseiller", ""))
    v.setdefault("lieu", reglages.get("lieu", ""))
    return v


def _repli(brouillon: mes.Brouillon) -> dict:
    return {"mailto": mes.lien_mailto(brouillon),
            "fichier": brouillon.piece_jointe.name if brouillon.piece_jointe else ""}


@routeur.post("/api/brouillon")
async def creer_brouillon(request: Request) -> JSONResponse:
    try:
        corps = await _corps(request)
        der = corps.get("der") or {}
        if not isinstance(der, dict):
            raise ValueError
    except ValueError:
        return _erreur("Demande mal formée.")
    reglages = donnees.lire("reglages.json")
    emails = donnees.lire("emails.json")
    modele_mail = next((m for m in emails.get("modeles", []) if m.get("id") == corps.get("modele_mail")),
                       (emails.get("modeles") or [{}])[0])
    messagerie = reglages.get("messagerie") or "autre"

    pdf = None
    infos_pdf: dict = {}
    if modele_mail.get("joindre_pdf", True):
        try:
            infos_pdf = creer_fichier(der)
            pdf = Path(infos_pdf["chemin"])
        except CreationImpossible as e:
            return _erreur(f"Brouillon non créé : {e}")

    signature = "" if messagerie == "outlook" else emails.get("signature", "")
    objet, texte = message_complet(modele_mail, signature, _valeurs_courriel(der, reglages))
    destinataire = str((der.get("email") or {}).get("email") or "").strip()
    brouillon = mes.Brouillon(destinataire, objet, texte, pdf)
    resultat = {"messagerie": messagerie, "fichier": infos_pdf.get("fichier", ""), "objet": objet,
                "destinataire": destinataire}

    try:
        if messagerie == "outlook":
            resultat["message"] = mes.brouillon_outlook(brouillon)
        elif messagerie == "gmail":
            resultat["message"] = mes.brouillon_gmail(brouillon, reglages.get("gmail_adresse", ""))
        else:
            resultat.update(_repli(brouillon))
            if pdf:
                try:
                    mes.ouvrir_dossier(pdf)
                except Exception:
                    pass  # l'explorateur n'a pas pu s'ouvrir : le chemin est affiché à l'écran
            resultat["message"] = ("Votre messagerie s'ouvre avec le mail prérempli. "
                                   + ("Joignez le PDF depuis le dossier qui vient de s'ouvrir." if pdf else ""))
    except mes.BrouillonImpossible as e:
        return _erreur(str(e), 400, repli=_repli(brouillon), fichier=infos_pdf.get("fichier", ""))
    resultat["chemin_pdf"] = str(pdf) if pdf else ""
    _noter_historique(der, resultat)
    return JSONResponse(resultat)


def _noter_historique(der: dict, resultat: dict) -> None:
    v = der.get("valeurs") or {}
    noms = {"outlook": "Outlook", "gmail": "Gmail", "autre": "autre messagerie"}
    historique.noter("brouillon", client=" ".join(str(v.get(k) or "") for k in ("civilite", "prenom", "nom")).strip(),
                     nom=v.get("nom"), prenom=v.get("prenom"), email=resultat.get("destinataire"),
                     messagerie=noms.get(resultat.get("messagerie"), ""), fichier=resultat.get("fichier"),
                     modele=resultat.get("objet"))
