"""Créer le brouillon dans la messagerie du CGP. Rien n'est JAMAIS envoyé.

- Outlook (installé sur le PC) : via pywin32 ; le brouillon s'ouvre avec la signature par défaut d'Outlook,
  et il est aussi rangé dans « Brouillons ».
- Gmail : par IMAP, avec un mot de passe d'application gardé dans le coffre Windows (keyring) ;
  le brouillon est déposé dans le dossier « Brouillons » de Gmail. Aucun envoi (pas de SMTP).
- Autre : un lien « mailto: » ouvre la messagerie avec le mail prérempli, et le dossier du PDF s'ouvre
  pour joindre le fichier à la main (un lien mailto: ne peut pas joindre de fichier).
"""

from __future__ import annotations

import html
import imaplib
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from urllib.parse import quote

SERVICE_COFFRE = "Agent DER - Gmail"
IMAP_GMAIL = ("imap.gmail.com", 993)


class BrouillonImpossible(Exception):
    """Le brouillon n'a pas pu être créé ; le message est destiné au CGP."""


@dataclass
class Brouillon:
    destinataire: str
    objet: str
    corps: str
    piece_jointe: Path | None = None


# ---------------------------------------------------------------- Outlook

def outlook_installe() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Outlook.Application\CLSID"):
            return True
    except OSError:
        return False


def _html(texte: str) -> str:
    return "<div style=\"font-family:Calibri,Arial,sans-serif;font-size:11pt\">" + \
        "<br>".join(html.escape(l) for l in texte.split("\n")) + "</div><br>"


def brouillon_outlook(b: Brouillon) -> str:
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        raise BrouillonImpossible("Outlook n'est pas utilisable sur cet ordinateur. Choisissez Gmail ou « Autre messagerie ».")
    pythoncom.CoInitialize()
    try:
        try:
            outlook = win32com.client.Dispatch("Outlook.Application")
        except Exception:
            raise BrouillonImpossible("Outlook ne répond pas. Ouvrez Outlook, puis réessayez.")
        try:
            mail = outlook.CreateItem(0)  # 0 = un e-mail
            mail.To = b.destinataire
            mail.Subject = b.objet
            mail.Display(False)  # ouvre le brouillon : Outlook y ajoute la signature par défaut
            signature = mail.HTMLBody or ""
            m = re.search(r"<body[^>]*>", signature, re.IGNORECASE)
            mail.HTMLBody = (signature[:m.end()] + _html(b.corps) + signature[m.end():]) if m else _html(b.corps) + signature
            if b.piece_jointe:
                mail.Attachments.Add(str(b.piece_jointe))
            mail.Save()  # rangé dans « Brouillons » ; jamais mail.Send()
        except BrouillonImpossible:
            raise
        except Exception:
            raise BrouillonImpossible("Outlook n'a pas pu préparer le brouillon. Vérifiez qu'Outlook est ouvert, puis réessayez.")
    finally:
        pythoncom.CoUninitialize()
    return "Brouillon ouvert dans Outlook (et rangé dans Brouillons). Relisez-le, puis envoyez-le vous-même."


# ---------------------------------------------------------------- Gmail

def mot_de_passe_gmail(adresse: str) -> str | None:
    if not adresse:
        return None
    try:
        import keyring
        return keyring.get_password(SERVICE_COFFRE, adresse)
    except Exception:
        return None


def enregistrer_mot_de_passe_gmail(adresse: str, mot_de_passe: str) -> None:
    import keyring
    keyring.set_password(SERVICE_COFFRE, adresse, mot_de_passe)


def oublier_mot_de_passe_gmail(adresse: str) -> None:
    try:
        import keyring
        keyring.delete_password(SERVICE_COFFRE, adresse)
    except Exception:
        pass  # déjà absent : rien à faire


def _connexion_gmail(adresse: str, mot_de_passe: str) -> imaplib.IMAP4_SSL:
    try:
        imap = imaplib.IMAP4_SSL(*IMAP_GMAIL, timeout=20)
    except (OSError, socket.timeout):
        raise BrouillonImpossible("Impossible de joindre Gmail. Vérifiez la connexion Internet.")
    try:
        imap.login(adresse, mot_de_passe.replace(" ", ""))
    except imaplib.IMAP4.error:
        try:
            imap.logout()
        except Exception:
            pass
        raise BrouillonImpossible("Gmail refuse la connexion : vérifiez l'adresse et le mot de passe d'application.")
    return imap


def _dossier_brouillons(imap: imaplib.IMAP4_SSL) -> str:
    """Le dossier marqué \\Drafts (« [Gmail]/Brouillons » en français, « [Gmail]/Drafts » en anglais)."""
    try:
        typ, lignes = imap.list()
    except imaplib.IMAP4.error:
        lignes = []
    for brut in lignes or []:
        ligne = brut.decode("utf-8", "replace") if isinstance(brut, bytes) else str(brut)
        if "\\Drafts" in ligne:
            m = re.search(r'"([^"]+)"\s*$', ligne) or re.search(r"(\S+)\s*$", ligne)
            if m:
                return '"' + m.group(1) + '"'
    return '"[Gmail]/Drafts"'


def tester_gmail(adresse: str, mot_de_passe: str) -> None:
    imap = _connexion_gmail(adresse, mot_de_passe)
    try:
        imap.logout()
    except Exception:
        pass


def message_mime(b: Brouillon, expediteur: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = expediteur
    msg["To"] = b.destinataire
    msg["Subject"] = b.objet
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()
    msg.set_content(b.corps)
    if b.piece_jointe:
        msg.add_attachment(Path(b.piece_jointe).read_bytes(), maintype="application", subtype="pdf",
                           filename=Path(b.piece_jointe).name)
    return msg


def brouillon_gmail(b: Brouillon, adresse: str) -> str:
    mot_de_passe = mot_de_passe_gmail(adresse)
    if not mot_de_passe:
        raise BrouillonImpossible("Gmail n'est pas connecté : ajoutez votre mot de passe d'application dans « Connexion et réglages ».")
    imap = _connexion_gmail(adresse, mot_de_passe)
    try:
        dossier = _dossier_brouillons(imap)
        typ, _ = imap.append(dossier, "(\\Draft)", imaplib.Time2Internaldate(time.time()),
                             message_mime(b, adresse).as_bytes())
        if typ != "OK":
            raise BrouillonImpossible("Gmail n'a pas accepté le brouillon. Réessayez dans un instant.")
    except imaplib.IMAP4.error:
        raise BrouillonImpossible("Gmail n'a pas accepté le brouillon. Réessayez dans un instant.")
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return "Brouillon déposé dans Gmail (dossier Brouillons). Relisez-le, puis envoyez-le vous-même."


# ---------------------------------------------------------------- Autre messagerie

def lien_mailto(b: Brouillon) -> str:
    return f"mailto:{quote(b.destinataire, safe='@.')}?subject={quote(b.objet)}&body={quote(b.corps)}"


def ouvrir_dossier(chemin: Path) -> None:
    """Ouvre l'explorateur sur le PDF (sélectionné), pour le joindre à la main."""
    if sys.platform == "win32":
        if chemin.is_file():
            subprocess.Popen(["explorer", "/select,", str(chemin)])
        else:
            os.startfile(str(chemin))  # type: ignore[attr-defined]
