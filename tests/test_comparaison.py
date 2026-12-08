"""Test de « Mon modèle » par comparaison de 2 DER remplis.

Lancer : .venv\\Scripts\\python tests\\test_comparaison.py

Sur 2 DER fictifs de même structure (tests/der_paire, créés par outils/creer_der_paire.py),
avec 2 clients inventés et un nombre d'objectifs différent (1 et 3), le test prouve :
- les bons passages sont trouvés, avec le bon type, en moins de 3 secondes ;
- le tableau d'objectifs est reconnu comme UN tableau ;
- le texte commun (dont « Lu et approuvé, le ..... / ..... / ..... ») reste intact ;
- le DER créé pour un 3e client ne contient plus rien des 2 anciens clients ;
- en dehors des passages, les pages sont identiques au pixel près ;
- les accords (« Je soussignée ») suivent la civilité ;
- un PDF bizarre donne un message clair.
"""

from __future__ import annotations

import sys
import time

import pymupdf

from outils import RACINE, Bilan
from app.der.comparaison import ModeleIllisible, comparer, preparer_modele, zone_depuis_rect
from app.der.remplir import remplir, restes_anciens, verifier_reste_identique

DOSSIER = RACINE / "tests" / "der_paire"
A = (DOSSIER / "DER_client_A.pdf").read_bytes()
B = (DOSSIER / "DER_client_B.pdf").read_bytes()

ANCIENS = ["LEFORT", "Paul", "BERNARDIN-ROUX", "Juliette", "rue des Lilas", "avenue Foch",
           "p.lefort@exemple.fr", "j.bernardin@exemple.fr", "12 novembre 2026", "3 décembre 2026"]
VALEURS = {"civilite": "Madame", "prenom": "Sophie", "nom": "LAURENT", "date_remise": "5 janvier 2027",
           "adresse": "7 quai Rambaud, 69002 Lyon", "email": "s.laurent@exemple.fr",
           "lieu": "Lyon", "conseiller": "Thomas HIGADÈRE"}
OBJECTIFS = [{"objectif": "Transmission", "horizon": "Long terme (> 8 ans)", "montant": "80 000 €"},
             {"objectif": "Revenus complémentaires", "horizon": "Moyen terme", "montant": "30 000 €"}]


def texte(octets: bytes) -> str:
    with pymupdf.open(stream=octets, filetype="pdf") as doc:
        return "\n".join(p.get_text() for p in doc)


def main() -> int:
    b = Bilan()

    debut = time.perf_counter()
    modele = comparer(A, B, "DER_client_A.pdf", "DER_client_B.pdf")
    duree = time.perf_counter() - debut
    b.verifie(duree < 3, f"Comparaison en {duree:.2f} s (moins de 3 s)")

    types = {c["type"]: c for c in modele["cases"]}
    b.verifie(set(types) == {"client", "date_remise", "adresse", "email", "support"},
              f"Cases trouvées : {sorted(types)}")
    b.verifie(types.get("client", {}).get("pages") == [1, 6] and len(types["client"]["zones"]) == 3,
              "Le nom du client : une seule case, écrite aux 3 endroits (pages 1 et 6)")
    b.verifie(types.get("date_remise", {}).get("pages") == [1, 6], "La date : une seule case, pages 1 et 6")
    b.verifie(all(c["nom"] and "/" not in c["nom"] and "{" not in c["nom"] for c in modele["cases"]),
              "Titres lisibles (jamais « / » ni texte technique)")
    o = modele["objectifs"]
    b.verifie(o["present"] and o["lignes_tableau"] == 3, "Tableau d'objectifs reconnu comme un seul tableau, 3 lignes")
    b.verifie(modele["base"] == "b", "Base : le DER qui a le plus de lignes d'objectifs")
    b.verifie(len(modele["support_remise"]["phrases"]) >= 2, "Phrase du support de remise : les 2 choix connus")

    base = B if modele["base"] == "b" else A
    debut = time.perf_counter()
    pdf, rapport = remplir(base, modele, VALEURS, OBJECTIFS, support="Électronique")
    duree = time.perf_counter() - debut
    b.verifie(duree < 3, f"DER créé en {duree:.2f} s")
    t = texte(pdf)
    restes = [v for v in ANCIENS if v in t]
    b.verifie(not restes, f"Aucun reste des anciens clients dans le texte du DER créé {restes or ''}")
    b.verifie(restes_anciens(pdf, modele, rapport.ecrits) == [], "Contrôle « ancien client » : rien trouvé")
    for v in ("Sophie LAURENT", "5 janvier 2027", "s.laurent@exemple.fr", "Transmission", "Revenus complémentaires"):
        b.verifie(v in t, f"« {v} » est écrit dans le DER")
    b.verifie("soussignée Sophie LAURENT" in t, "Accord : « soussignée » pour Madame")
    b.verifie(t.count("Lu et approuvé, le ..... / ..... / .....") == texte(base).count("Lu et approuvé, le ..... / ..... / .....") > 0,
              "Signatures « Lu et approuvé, le ..... / ..... / ..... » intactes")
    b.verifie("Charlie" not in t, "« Charlie » n'apparaît pas")
    differentes = verifier_reste_identique(base, pdf, rapport.zones_modifiees)
    b.verifie(not differentes, f"Pages identiques au pixel près hors des passages {differentes or ''}")

    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        meta = " ".join(str(v) for v in doc.metadata.values())
    b.verifie(not any(v in meta for v in ANCIENS), "Propriétés du PDF sans ancien client")

    # Monsieur : l'accord suit
    pdf2, r2 = remplir(base, modele, {**VALEURS, "civilite": "Monsieur", "prenom": "Marc"}, OBJECTIFS[:1])
    b.verifie("soussigné Marc LAURENT" in texte(pdf2), "Accord : « soussigné » pour Monsieur")

    # Un reste volontaire est bien signalé : on retire la case « adresse »
    sans = {**modele, "cases": [c for c in modele["cases"] if c["type"] != "adresse"]}
    sans["zones"] = [z for z in modele["zones"] if z.get("case") in {c["id"] for c in sans["cases"]}]
    sans = preparer_modele(sans)
    pdf3, r3 = remplir(base, sans, VALEURS, OBJECTIFS)
    alertes = restes_anciens(pdf3, sans, r3.ecrits)
    b.verifie(any("page 2" in a for a in alertes), f"Reste signalé quand une case est retirée : {alertes[:1]}")

    # Changer le type : « adresse » devient « Autre »
    autre = {**modele, "cases": [dict(c) for c in modele["cases"]]}
    for c in autre["cases"]:
        if c["type"] == "adresse":
            c["type"], c["nom"] = "autre", "Passage page 2"
    autre = preparer_modele(autre)
    b.verifie(any(p["nom"] == "Passage page 2" for p in autre["passages"]), "Type changé en « Autre » : case « Passage page 2 »")

    # Ajout manuel par clic sur un mot
    with pymupdf.open(stream=base, filetype="pdf") as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "Cabinet")
    z = zone_depuis_rect(base, 0, [w[0] + 2, w[1] + 2, w[0] + 2, w[1] + 2], True)
    b.verifie(bool(z) and z["original"] == "Cabinet", "Clic sur un mot de l'aperçu : le mot est choisi")

    # PDF bizarre
    try:
        comparer(b"pas un pdf", B, "x.pdf", "y.pdf")
        b.verifie(False, "Un faux PDF est refusé")
    except ModeleIllisible as e:
        b.verifie(bool(str(e)), f"Un faux PDF donne un message clair : {e}")
    with pymupdf.open() as d:
        d.new_page().insert_text((72, 72), "Un tout autre document, sans rapport.")
        autre_doc = d.tobytes()
    try:
        comparer(autre_doc, B, "x.pdf", "y.pdf")
        b.verifie(False, "Deux documents sans rapport sont refusés")
    except ModeleIllisible as e:
        b.verifie(True, f"Deux documents sans rapport : {e}")

    return b.fin()


if __name__ == "__main__":
    sys.exit(main())
