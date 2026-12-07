"""Test des écrans et de l'adresse d'extraction, sur un serveur temporaire.

Lancer : .venv\\Scripts\\python tests\\test_ecrans.py
"""

from __future__ import annotations

import sys
import time
import urllib.parse

from outils import RACINE, Bilan, dossier_donnees_temporaire, serveur

CR = RACINE / "tests" / "comptes_rendus"


def main() -> int:
    b = Bilan()
    with dossier_donnees_temporaire(), serveur() as c:
        # 1. Les écrans s'ouvrent
        from app.main import ECRANS
        for chemin, _, libelle in ECRANS:
            code, page = c.get(chemin)
            b.verifie(code == 200 and b"Agent DER" in page, f"Écran « {libelle} » s'ouvre ({chemin})")

        # 2. Dépôt d'un fichier de chaque format
        for nom in ("cr01.txt", "cr05.docx", "cr08.pdf"):
            debut = time.perf_counter()
            code, res = c.post_octets("/api/extraire?nom=" + urllib.parse.quote(nom), (CR / nom).read_bytes())
            duree = (time.perf_counter() - debut) * 1000
            remplis = sum(1 for v in res.get("valeurs", {}).values() if v["valeur"])
            b.verifie(code == 200 and remplis >= 3 and duree < 1000,
                      f"Dépôt {nom} : {remplis} cases remplies, {duree:.0f} ms (moins d'1 s)")

        # 3. Texte collé
        code, res = c.post_json("/api/extraire-texte",
                                {"texte": "RDV le 12/11/2026 avec Mme Claire Martin. Elle souhaite préparer sa retraite."})
        b.verifie(code == 200 and res["valeurs"]["nom"]["valeur"] == "MARTIN", "Texte collé : nom trouvé (MARTIN)")

        # 4. Fichiers bizarres : message clair, pas de plantage
        for nom, octets in [("abime.pdf", b"%PDF-1.4 n'importe quoi"), ("vide.txt", b""),
                            ("image.png", b"\x89PNG\r\n"), ("binaire.txt", bytes(range(256)) * 10)]:
            code, res = c.post_octets("/api/extraire?nom=" + nom, octets)
            b.verifie(code == 400 and res.get("erreur"), f"Fichier bizarre {nom} : message « {res.get('erreur', '')[:60]}… »")
        code, res = c.post_json("/api/extraire-texte", {"texte": "   "})
        b.verifie(code == 400 and res.get("erreur"), "Texte collé vide : message clair")
        code, corps, _ = c.requete("/api/extraire-texte", b"pas du json")
        b.verifie(code == 400, "Requête mal formée : refusée sans plantage")
    return b.fin()


if __name__ == "__main__":
    sys.exit(main())
