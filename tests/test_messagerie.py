"""Test des brouillons, avec des SIMULATIONS : aucune vraie boîte mail, rien n'est envoyé.

Lancer : .venv\\Scripts\\python tests\\test_messagerie.py

Outlook, Gmail (IMAP) et le coffre Windows sont remplacés par de faux objets qui notent ce qu'on leur
demande. On vérifie : brouillon créé, PDF joint, destinataire et objet justes, jamais d'envoi,
mot de passe jamais écrit dans un fichier, messages clairs en cas d'échec.
"""

from __future__ import annotations

import imaplib
import json
import sys
import types
import urllib.parse
from email import message_from_bytes, policy

from outils import RACINE, Bilan, dossier_donnees_temporaire, serveur

import keyring

from app.courriel import messagerie as mes

# ---------- Faux coffre Windows ----------
COFFRE: dict[tuple[str, str], str] = {}
keyring.get_password = lambda s, u: COFFRE.get((s, u))
keyring.set_password = lambda s, u, p: COFFRE.__setitem__((s, u), p)
keyring.delete_password = lambda s, u: COFFRE.pop((s, u))

# ---------- Faux Gmail (IMAP) ----------
JOURNAL_IMAP: list[tuple] = []
BON_MOT_DE_PASSE = "abcdefghijklmnop"


class FauxIMAP:
    def __init__(self, hote, port, timeout=None):
        JOURNAL_IMAP.append(("connexion", hote, port))

    def login(self, adresse, mot_de_passe):
        JOURNAL_IMAP.append(("login", adresse))
        if mot_de_passe != BON_MOT_DE_PASSE:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return "OK", [b"ok"]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Drafts) "/" "[Gmail]/Brouillons"']

    def append(self, dossier, drapeaux, date, message):
        JOURNAL_IMAP.append(("append", dossier, drapeaux, message))
        return "OK", [b"ok"]

    def logout(self):
        JOURNAL_IMAP.append(("logout",))


mes.imaplib.IMAP4_SSL = FauxIMAP

# ---------- Faux Outlook ----------
JOURNAL_OUTLOOK: list[tuple] = []


class FauxPiecesJointes:
    def Add(self, chemin):
        JOURNAL_OUTLOOK.append(("piece_jointe", chemin))


class FauxMail:
    def __init__(self):
        self.To = self.Subject = ""
        self.HTMLBody = ""
        self.Attachments = FauxPiecesJointes()

    def Display(self, modal=False):
        JOURNAL_OUTLOOK.append(("affiche",))
        self.HTMLBody = "<html><body><p>SIGNATURE OUTLOOK</p></body></html>"

    def Save(self):
        JOURNAL_OUTLOOK.append(("enregistre", self.To, self.Subject, self.HTMLBody))

    def Send(self):  # ne doit JAMAIS être appelé
        JOURNAL_OUTLOOK.append(("ENVOI",))


class FauxOutlook:
    def CreateItem(self, n):
        return FauxMail()


faux_client = types.ModuleType("win32com.client")
faux_client.Dispatch = lambda nom: FauxOutlook()
faux_win32com = types.ModuleType("win32com")
faux_win32com.client = faux_client
faux_pythoncom = types.ModuleType("pythoncom")
faux_pythoncom.CoInitialize = lambda: None
faux_pythoncom.CoUninitialize = lambda: None
sys.modules.update({"win32com": faux_win32com, "win32com.client": faux_client, "pythoncom": faux_pythoncom})

# ---------- Explorateur Windows ----------
DOSSIERS_OUVERTS: list = []
mes.ouvrir_dossier = lambda chemin: DOSSIERS_OUVERTS.append(chemin)


def der_cr05(c) -> dict:
    code, res = c.post_octets("/api/extraire?nom=cr05.docx", (RACINE / "tests" / "comptes_rendus" / "cr05.docx").read_bytes())
    return {"valeurs": {k: v["valeur"] for k, v in res["valeurs"].items()},
            "objectifs": [{k: o[k]["valeur"] for k in o} for o in res["objectifs"]],
            "email": {k: v["valeur"] for k, v in res["email"].items()}, "informations": "", "support": "Papier"}


def main() -> int:
    b = Bilan()
    with dossier_donnees_temporaire() as dossier, serveur() as c:
        der = der_cr05(c)

        # ---------- Autre messagerie (par défaut) ----------
        code, res = c.post_json("/api/brouillon", {"der": der, "modele_mail": "envoi"})
        b.verifie(code == 200 and res["mailto"].startswith("mailto:i.moreau@exemple.fr?subject="),
                  "Autre messagerie : lien mailto prérempli vers i.moreau@exemple.fr")
        corps = urllib.parse.unquote(res["mailto"].split("body=")[1])
        b.verifie("Bonjour Madame Moreau," in corps and "25 novembre 2026" in corps, "Autre messagerie : message rempli (Madame Moreau, date)")
        b.verifie(len(DOSSIERS_OUVERTS) == 1 and DOSSIERS_OUVERTS[0].name == res["fichier"],
                  f"Autre messagerie : le dossier du PDF s'ouvre ({res['fichier']})")

        # ---------- Gmail ----------
        code, res = c.post_json("/api/messagerie/gmail", {"adresse": "cabinet@exemple.fr", "mot_de_passe": "mauvais-mot-de-passe"})
        b.verifie(code == 400 and "refuse" in res["erreur"], f"Gmail, mauvais mot de passe : « {res.get('erreur')} »")
        b.verifie(not COFFRE, "Gmail, mauvais mot de passe : rien n'est gardé dans le coffre")
        code, res = c.post_json("/api/messagerie/gmail", {"adresse": "cabinet@exemple.fr", "mot_de_passe": "abcd efgh ijkl mnop"})
        b.verifie(code == 200 and res["gmail_connecte"] and res["messagerie"] == "gmail", "Gmail : connecté (mot de passe testé)")
        b.verifie(COFFRE.get((mes.SERVICE_COFFRE, "cabinet@exemple.fr")) == BON_MOT_DE_PASSE, "Gmail : mot de passe rangé dans le coffre Windows")
        textes = " ".join(p.read_text(encoding="utf-8", errors="ignore") for p in dossier.rglob("*.json"))
        b.verifie(BON_MOT_DE_PASSE not in textes and "abcd efgh" not in textes, "Gmail : le mot de passe n'est écrit dans aucun fichier")
        code, page = c.get("/reglages")
        b.verifie(BON_MOT_DE_PASSE.encode() not in page, "Gmail : le mot de passe n'est jamais renvoyé à l'écran")

        JOURNAL_IMAP.clear()
        code, res = c.post_json("/api/brouillon", {"der": der, "modele_mail": "envoi"})
        ajouts = [e for e in JOURNAL_IMAP if e[0] == "append"]
        b.verifie(code == 200 and len(ajouts) == 1, "Gmail : un brouillon déposé")
        if ajouts:
            _, dossier_imap, drapeaux, brut = ajouts[0]
            msg = message_from_bytes(brut, policy=policy.default)
            pj = [p for p in msg.walk() if p.get_content_type() == "application/pdf"]
            b.verifie(dossier_imap == '"[Gmail]/Brouillons"' and "\\Draft" in drapeaux,
                      "Gmail : rangé dans « Brouillons », marqué brouillon")
            b.verifie(msg["To"] == "i.moreau@exemple.fr" and msg["Subject"] == "Votre document d'entrée en relation",
                      "Gmail : destinataire et objet justes")
            b.verifie(len(pj) == 1 and pj[0].get_filename().startswith("DER_MOREAU_") and pj[0].get_payload(decode=True)[:4] == b"%PDF",
                      "Gmail : le DER est joint en PDF")
            texte = next(p for p in msg.walk() if p.get_content_type() == "text/plain").get_content()
            b.verifie("Thomas Higadère" in texte, "Gmail : la signature collée est ajoutée")
        b.verifie(JOURNAL_IMAP[-1] == ("logout",), "Gmail : déconnexion propre après le dépôt")
        b.verifie("smtplib" not in sys.modules, "Gmail : aucun module d'envoi (SMTP) n'est même chargé")

        BON = BON_MOT_DE_PASSE
        COFFRE[(mes.SERVICE_COFFRE, "cabinet@exemple.fr")] = "mot-de-passe-revoque"
        code, res = c.post_json("/api/brouillon", {"der": der, "modele_mail": "envoi"})
        b.verifie(code == 400 and res.get("repli", {}).get("mailto", "").startswith("mailto:"),
                  "Gmail refusé (mot de passe révoqué) : message clair + repli « ma messagerie par défaut »")
        COFFRE[(mes.SERVICE_COFFRE, "cabinet@exemple.fr")] = BON

        code, res = c.post_json("/api/messagerie/gmail/deconnecter", {})
        b.verifie(code == 200 and not res["gmail_connecte"] and not COFFRE, "Gmail : « Déconnecter » retire le mot de passe du coffre")

        # ---------- Outlook ----------
        mes.outlook_installe = lambda: True
        c.post_json("/api/messagerie/choisir", {"messagerie": "outlook"})
        JOURNAL_OUTLOOK.clear()
        code, res = c.post_json("/api/brouillon", {"der": der, "modele_mail": "relance"})
        enregistre = [e for e in JOURNAL_OUTLOOK if e[0] == "enregistre"]
        b.verifie(code == 200 and len(enregistre) == 1, "Outlook : brouillon ouvert et rangé dans Brouillons")
        b.verifie(not any(e[0] == "ENVOI" for e in JOURNAL_OUTLOOK), "Outlook : jamais envoyé")
        if enregistre:
            _, a, objet, html = enregistre[0]
            b.verifie(a == "i.moreau@exemple.fr" and "revenir vers vous" in html, "Outlook : destinataire et modèle « Relance » justes")
            b.verifie(html.index("Bonjour Madame Moreau") < html.index("SIGNATURE OUTLOOK"),
                      "Outlook : le message est placé avant la signature d'Outlook")
            b.verifie("Thomas Higadère" not in html, "Outlook : pas de 2e signature (celle d'Outlook suffit)")
        pj = [e for e in JOURNAL_OUTLOOK if e[0] == "piece_jointe"]
        b.verifie(len(pj) == 1 and pj[0][1].endswith(".pdf"), "Outlook : le DER est joint en PDF")

        faux_client.Dispatch = lambda nom: (_ for _ in ()).throw(OSError("Outlook fermé"))
        code, res = c.post_json("/api/brouillon", {"der": der, "modele_mail": "envoi"})
        b.verifie(code == 400 and "Outlook" in res["erreur"] and res.get("repli"), f"Outlook absent : « {res.get('erreur')} » + repli")

        # ---------- Sans PDF joint, et sans e-mail client ----------
        c.post_json("/api/messagerie/choisir", {"messagerie": "autre"})
        emails = json.loads((RACINE / "app" / "exemple" / "emails.json").read_text(encoding="utf-8"))
        emails["modeles"][0]["joindre_pdf"] = False
        c.post_json("/api/emails/enregistrer", emails)
        der_vide = {**der, "email": {"email": "", "date_rdv": ""}}
        code, res = c.post_json("/api/brouillon", {"der": der_vide, "modele_mail": "envoi"})
        b.verifie(code == 200 and res["fichier"] == "" and res["mailto"].startswith("mailto:?"),
                  "Sans e-mail client et sans PDF : le brouillon se crée quand même (aucune case obligatoire)")
        code, res = c.post_json("/api/messagerie/choisir", {"messagerie": "pigeon"})
        b.verifie(code == 400, "Messagerie inconnue : refusée")
    return b.fin()


if __name__ == "__main__":
    sys.exit(main())
