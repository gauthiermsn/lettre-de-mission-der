"""Vérifie qu'un fichier illisible ou bizarre ne fait jamais planter l'application.

Lancement : .venv\\Scripts\\python tests\\test_robustesse.py
"""

from __future__ import annotations

import io
import json
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.stdout.reconfigure(encoding="utf-8")

import docx  # noqa: E402

from app.extraction import (Contexte, LectureImpossible, extracteur_par_defaut, lire_octets,  # noqa: E402
                            lire_texte_colle)

MODELE = json.loads((RACINE / "app" / "exemple" / "modele.json").read_text(encoding="utf-8"))
CONTEXTE = Contexte(date_depot=date(2026, 11, 20), conseiller="Thomas HIGADÈRE", cabinet="THOMAS PATRIMOINE")


def docx_vide() -> bytes:
    flux = io.BytesIO()
    docx.Document().save(flux)
    return flux.getvalue()


CAS_FICHIERS = [
    ("PDF abîmé", b"%PDF-1.4 ceci n'est pas un vrai pdf", "cr.pdf"),
    ("Word abîmé", b"PK\x03\x04 pas vraiment un docx", "cr.docx"),
    ("Word vide", docx_vide(), "cr.docx"),
    ("Fichier vide", b"", "cr.txt"),
    ("Binaire déguisé en .txt", bytes(range(256)) * 10, "cr.txt"),
    ("Format inconnu", b"bonjour", "cr.odt"),
    ("Sans extension", b"bonjour", "compte_rendu"),
    ("Texte en Windows-1252", "Rendez-vous avec Mme Hélène Garnier le 12/11/2026.".encode("cp1252"), "cr.txt"),
]

CAS_TEXTES = [
    ("Texte vide", ""),
    ("Que des espaces", "   \n\n  "),
    ("Texte sans rapport", "Liste de courses : pain, lait, œufs. Penser à appeler le garage."),
    ("Caractères étranges", "☃☃☃ 💶💶 @@@ /// 12/13/2026 99/99 M. M. Mme ::: ;;;"),
    ("Très long texte", "M. Jean Dupont souhaite préparer sa retraite. " * 5000),
    ("Modèle inconnu", "Rendez-vous du 12/11/2026 avec M. Jean Dupont."),
]


def main() -> int:
    extracteur = extracteur_par_defaut()
    echecs = 0

    for nom, octets, fichier in CAS_FICHIERS:
        try:
            texte = lire_octets(octets, fichier)
            extracteur.extraire(texte, MODELE, CONTEXTE)
            print(f"✅ {nom} : lu sans erreur")
        except LectureImpossible as e:
            print(f"✅ {nom} : message clair → {e}")
        except Exception as e:  # tout autre problème = plantage
            echecs += 1
            print(f"❌ {nom} : PLANTAGE {type(e).__name__}: {e}")

    for nom, texte in CAS_TEXTES:
        modele = MODELE
        if nom == "Modèle inconnu":
            modele = {"passages": [{"id": "x", "champ": "numero_de_secu", "nom": "N° sécu", "type": "texte"}]}
        try:
            try:
                texte = lire_texte_colle(texte)
            except LectureImpossible as e:
                print(f"✅ {nom} : message clair → {e}")
                continue
            import time
            t = time.perf_counter()
            r = extracteur.extraire(texte, modele, CONTEXTE)
            duree = (time.perf_counter() - t) * 1000
            remplis = sum(1 for c in r.valeurs.values() if c.valeur)
            if nom == "Modèle inconnu":
                assert r.valeurs["x"].valeur == "" and r.valeurs["x"].confiance == "completer"
            print(f"✅ {nom} : pas de plantage ({remplis} case(s) remplie(s), {duree:.0f} ms)")
        except Exception as e:
            echecs += 1
            print(f"❌ {nom} : PLANTAGE {type(e).__name__}: {e}")

    print()
    print("✅ Aucun plantage." if not echecs else f"❌ {echecs} plantage(s).")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
