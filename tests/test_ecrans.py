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
    with dossier_donnees_temporaire() as dossier, serveur() as c:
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

        # 5. Du dépôt au PDF : moins de 3 secondes
        debut = time.perf_counter()
        code, res = c.post_octets("/api/extraire?nom=cr05.docx", (CR / "cr05.docx").read_bytes())
        corps = {"valeurs": {k: v["valeur"] for k, v in res["valeurs"].items()},
                 "objectifs": [{k: o[k]["valeur"] for k in o} for o in res["objectifs"]],
                 "email": {k: v["valeur"] for k, v in res["email"].items()}, "informations": "Test.",
                 "support": "Papier"}
        code, apercu = c.post_json("/api/der/apercu", corps)
        code2, cree = c.post_json("/api/der/creer", corps)
        duree = time.perf_counter() - debut
        b.verifie(code == 200 and len(apercu["pages"]) == 2 and apercu["reste_identique"],
                  "Aperçu du DER : 2 pages, texte du modèle inchangé")
        b.verifie(code2 == 200 and cree["fichier"].startswith("DER_MOREAU_"), f"DER créé : {cree.get('fichier')}")
        b.verifie(duree < 3, f"Du dépôt du compte rendu au PDF prêt : {duree:.2f} s (moins de 3 s)")
        code, pdf, entetes = c.requete("/api/der/fichier?nom=" + urllib.parse.quote(cree["fichier"]))
        b.verifie(code == 200 and pdf.startswith(b"%PDF"), "« Ouvrir le PDF » renvoie bien le PDF")
        code, _ = c.get("/api/der/fichier?nom=..%2F..%2Fmodele.json")
        b.verifie(code == 404, "Impossible d'ouvrir un autre fichier que les DER créés")
        code3, cree2 = c.post_json("/api/der/creer", corps)
        b.verifie(cree2["fichier"] != cree["fichier"], f"Un 2e DER le même jour n'écrase pas le 1er : {cree2['fichier']}")
        code, res = c.post_json("/api/der/apercu", {"valeurs": {"nom": 123, "prenom": None}, "objectifs": "x"})
        b.verifie(code == 200, "Données bizarres envoyées à l'aperçu : pas de plantage")

        # 6. Mon modèle : déposer, enregistrer
        pdf_modele = (RACINE / "app" / "exemple" / "DER_vierge_exemple.pdf").read_bytes()
        code, m = c.post_octets("/api/modele/analyser?nom=Mon%20DER.pdf", pdf_modele)
        b.verifie(code == 200 and len(m["zones"]) == 6, "Mon modèle : DER déposé, 6 passages proposés")
        code, m2 = c.post_json("/api/modele/enregistrer", m)
        b.verifie(code == 200 and m2["pdf"] == "modele.pdf", "Mon modèle : enregistré")
        code, res = c.post_octets("/api/modele/analyser?nom=faux.pdf", b"pas un pdf")
        b.verifie(code == 400 and "PDF" in res.get("erreur", ""), "Mon modèle : faux PDF refusé avec un message clair")
        code, res = c.post_octets("/api/modele/analyser?nom=image.png", b"x")
        b.verifie(code == 400, "Mon modèle : fichier qui n'est pas un PDF refusé")

        # 7. Réglages du cabinet
        code, r = c.post_json("/api/reglages", {"lieu": "  Lyon ", "conseiller": "Claire Exemple", "rc_pro_fin": "2027-06-30",
                                                "orias_fin": "28/02/2027", "support_defaut": "Papier"})
        b.verifie(code == 200 and r["lieu"] == "Lyon" and r["rc_pro_fin"] == "30/06/2027", "Réglages : enregistrés (date remise au format JJ/MM/AAAA)")
        code, page = c.get("/")
        b.verifie(b"Claire Exemple" in page and b"Papier" in page, "Réglages : repris par l'écran Préparer")
        code, r = c.post_json("/api/reglages", {"rc_pro_fin": "31/02/2027"})
        b.verifie(code == 400 and "RC Pro" in r["erreur"], f"Réglages : date impossible refusée (« {r.get('erreur')} »)")
        code, r = c.post_json("/api/reglages", {"lieu": "", "conseiller": "", "rc_pro_fin": "", "orias_fin": ""})
        b.verifie(code == 200, "Réglages : aucune case obligatoire")

        # 8. Historique : Clients et Journal
        import json as _json
        histo = _json.loads((dossier / "historique.json").read_text(encoding="utf-8"))["evenements"]
        types = [e["type"] for e in histo]
        b.verifie(types.count("der") == 2 and "modele" in types and "reglages" in types,
                  f"Journal : DER créés, modèle et réglages notés ({len(histo)} actions)")
        b.verifie(histo[0]["client"] == "Madame Isabelle MOREAU" and histo[0]["fichier"].startswith("DER_MOREAU_"),
                  "Journal : le DER est noté avec le client et le fichier")
        code, page = c.get("/clients")
        b.verifie(code == 200 and "Madame Isabelle MOREAU".encode() in page, "Écran Clients : Madame Isabelle MOREAU apparaît")
        code, page = c.get("/journal")
        b.verifie(code == 200 and b"\"type\": \"der\"" in page, "Écran Journal : les actions apparaissent")
        (dossier / "historique.json").write_text("{ abîmé", encoding="utf-8")
        code, page = c.get("/clients")
        code2, _ = c.post_json("/api/der/creer", corps)
        b.verifie(code == 200 and code2 == 200, "Historique abîmé : les écrans s'ouvrent et le DER se crée quand même")
        b.verifie(len(list(dossier.glob("historique_abime_*.json"))) == 1, "Historique abîmé : gardé de côté, jamais effacé")
    return b.fin()


if __name__ == "__main__":
    sys.exit(main())
