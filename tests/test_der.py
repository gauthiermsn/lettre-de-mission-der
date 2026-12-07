"""Test du DER : lecture du modèle vierge, remplissage, et preuve que rien d'autre ne change.

Lancer : .venv\\Scripts\\python tests\\test_der.py

Ce que le test prouve, sur le DER fictif (app/exemple/DER_vierge_exemple.pdf) :
- seuls les passages choisis changent : l'image des pages est identique au pixel près en dehors d'eux,
  et chaque mot du modèle est toujours là, au même endroit, même police, même taille ;
- les valeurs sont écrites avec la même police et la même taille que le modèle ;
- un passage vide laisse le PDF tel quel ;
- « Charlie » n'apparaît nulle part dans le DER créé ;
- un PDF bizarre ne fait rien planter.
"""

from __future__ import annotations

import sys
import time

import pymupdf

from outils import RACINE, Bilan
from app.der.analyse import ModeleIllisible, analyser
from app.der.remplir import remplir, verifier_reste_identique

PDF = (RACINE / "app" / "exemple" / "DER_vierge_exemple.pdf").read_bytes()

VALEURS = {"civilite": "Madame", "prenom": "Isabelle", "nom": "MOREAU", "date_remise": "25 novembre 2026",
           "adresse": "8 place Bellecour, 69002 Lyon", "lieu": "Paris", "conseiller": "Thomas HIGADÈRE"}
OBJECTIFS = [{"objectif": "Épargne de précaution", "horizon": "Court terme", "montant": "20 000 €"},
             {"objectif": "Transmission", "horizon": "", "montant": ""}]


def mots(doc: pymupdf.Document) -> list[set]:
    """(texte, police, taille, position) de chaque morceau de texte, page par page."""
    pages = []
    for page in doc:
        ens = set()
        for b in page.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                for s in l["spans"]:
                    if s["text"].strip():
                        ens.add((s["text"].replace("\xa0", " "), s["font"], round(s["size"], 2), tuple(round(v, 1) for v in s["bbox"])))
        pages.append(ens)
    return pages


def famille(nom: str) -> str:
    return nom.split("+")[-1].replace(" ", "").lower().replace("regular", "").replace("mt", "")[:5]


def main() -> int:
    b = Bilan()

    # ---------- 1. Lecture du modèle ----------
    m = analyser(PDF, "DER_vierge_exemple.pdf")
    gabarits = [z["texte"] for z in m["zones"]]
    b.verifie(gabarits == ["{civilite} {prenom} {nom}", "{adresse}", "{date_remise}", "{conseiller}", "{lieu}",
                           "{date_remise}"], f"Passages repérés dans le DER fictif : {len(gabarits)}")
    b.verifie(m["objectifs"]["present"] and m["objectifs"]["lignes_tableau"] == 3, "Tableau des objectifs : 3 lignes")
    b.verifie(len(m["informations_complementaires"].get("lignes", [])) == 3, "Informations complémentaires : 3 lignes")
    b.verifie(set(m["support_remise"].get("cases", {})) == {"Électronique", "Papier"}, "Support : 2 cases à cocher")

    # ---------- 2. Remplissage ----------
    debut = time.perf_counter()
    sortie, rapport = remplir(PDF, m, VALEURS, OBJECTIFS, "Cliente prudente, souhaite un point annuel.", "Électronique")
    duree = (time.perf_counter() - debut) * 1000
    b.verifie(duree < 1000, f"DER rempli en {duree:.0f} ms (moins d'1 s)")

    differentes = verifier_reste_identique(PDF, sortie, rapport.zones_modifiees, dpi=144)
    b.verifie(not differentes, "Image des pages identique au pixel près en dehors des passages remplis"
              + (f" (différences page {differentes})" if differentes else ""))

    avant, apres = mots(pymupdf.open(stream=PDF)), mots(pymupdf.open(stream=sortie))
    pointilles = lambda t: set(t[0]) <= set(". ,…_")
    disparus = [t for p in range(len(avant)) for t in avant[p] - apres[p] if not pointilles(t)]
    b.verifie(not disparus, "Tout le texte du modèle est toujours là, même place, même police, même taille"
              + (f" ; disparus : {disparus[:3]}" if disparus else ""))

    ajoutes = [t for p in range(len(apres)) for t in apres[p] - avant[p]]
    polices = {(famille(t[1]), t[2]) for t in ajoutes if t[0] in ("Madame Isabelle MOREAU", "8 place Bellecour, 69002 Lyon")}
    b.verifie(polices == {("arial", 10.0)}, f"Valeurs écrites en Arial taille 10, comme le modèle : {sorted(polices)}")
    texte = " ".join(p.get_text() for p in pymupdf.open(stream=sortie)).replace("\xa0", " ")
    for attendu in ["Madame Isabelle MOREAU", "8 place Bellecour, 69002 Lyon", "Thomas HIGADÈRE", "Épargne de précaution",
                    "20 000 €", "Cliente prudente"]:
        b.verifie(attendu in texte, f"« {attendu} » est dans le DER")
    b.verifie(rapport.polices_exactes, "Même police que le modèle (aucune police remplacée)")

    # ---------- 3. Rien de rempli : PDF inchangé à l'œil ----------
    vide, rapport_vide = remplir(PDF, m, {}, [], "", "")
    b.verifie(not verifier_reste_identique(PDF, vide, [], dpi=144) and not rapport_vide.zones_modifiees,
              "Aucune case remplie : le DER est identique au modèle")

    # ---------- 4. « Charlie » n'apparaît jamais ----------
    doc = pymupdf.open(stream=sortie)
    meta = " ".join(str(v) for v in doc.metadata.values())
    b.verifie("charlie" not in (texte + meta).lower(), "Le mot « Charlie » n'apparaît ni dans le texte ni dans les propriétés")

    # ---------- 5. Valeurs très longues ----------
    long_, rapport_long = remplir(PDF, m, {**VALEURS, "adresse": "Résidence des Grands Chênes, bâtiment B, escalier 4, "
                                           "appartement 112, 145 boulevard du Maréchal de Lattre de Tassigny, 69003 Lyon"},
                                 OBJECTIFS * 3, "Texte très long. " * 80, "Papier")
    b.verifie(bool(rapport_long.avertissements), f"Texte trop long : signalé ({len(rapport_long.avertissements)} avertissements)")
    b.verifie(not verifier_reste_identique(PDF, long_, rapport_long.zones_modifiees, dpi=144),
              "Même avec des textes trop longs, le reste du DER est identique")

    # ---------- 6. Une autre mise en page : crochets, Times, tableau sans traits ----------
    autre = pymupdf.open()
    p = autre.new_page()
    p.insert_text((60, 80), "Client : [Nom du client]", fontname="tiro", fontsize=11)
    p.insert_text((60, 100), "Date de remise : JJ/MM/AAAA", fontname="tiro", fontsize=11)
    p.insert_text((60, 130), "Objectif        Horizon        Montant", fontname="tiro", fontsize=11)
    p.insert_text((60, 230), "Téléphone : ..............................", fontname="tiro", fontsize=11)
    octets_autre = autre.tobytes()
    m2 = analyser(octets_autre)
    b.verifie([z["texte"] for z in m2["zones"]] == ["{civilite} {prenom} {nom}", "{date_remise}", "{autre_1}"],
              f"Autre DER : [Nom du client], JJ/MM/AAAA, et un passage inconnu (Téléphone) : {[z['texte'] for z in m2['zones']]}")
    b.verifie(m2["objectifs"].get("estime") is True, "Tableau sans traits : lignes estimées (et signalé)")
    s2, r2 = remplir(octets_autre, m2, VALEURS, OBJECTIFS)
    b.verifie(not verifier_reste_identique(octets_autre, s2, r2.zones_modifiees, dpi=144) and r2.polices_exactes,
              "Autre DER (police Times standard) : rempli, reste identique, même police")
    b.verifie("Madame Isabelle MOREAU" in pymupdf.open(stream=s2)[0].get_text().replace("\xa0", " "), "Autre DER : nom du client écrit")

    # ---------- 7. PDF bizarres ----------
    image_seule = pymupdf.open()
    pg = image_seule.new_page()
    pg.draw_rect(pymupdf.Rect(50, 50, 300, 300), fill=(0.5, 0.5, 0.5))
    chiffre = pymupdf.open()
    chiffre.new_page().insert_text((50, 50), "Secret")
    cas = [("vide", b""), ("abîmé", b"%PDF-1.4 n'importe quoi"), ("pas un PDF", b"Bonjour"),
           ("protégé par mot de passe", chiffre.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"))]
    for nom, octets in cas:
        try:
            analyser(octets)
            b.verifie(False, f"PDF {nom} : aurait dû être refusé")
        except ModeleIllisible as e:
            b.verifie(True, f"PDF {nom} : message clair « {e} »")
    m3 = analyser(image_seule.tobytes())
    b.verifie(m3["zones"] == [] and not m3["objectifs"]["present"], "PDF sans texte (scan) : aucun passage, pas de plantage")
    return b.fin()


if __name__ == "__main__":
    sys.exit(main())
