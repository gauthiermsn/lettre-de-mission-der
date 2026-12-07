"""Crée un DER vierge FICTIF (cabinet inventé) pour les tests et la démonstration.

Lancer : .venv\\Scripts\\python outils\\creer_der_exemple.py
Résultat : app/exemple/DER_vierge_exemple.pdf
Tout est inventé : cabinet, adresse, numéros, médiateur.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "app" / "exemple" / "DER_vierge_exemple.pdf"
ARIAL = "C:/Windows/Fonts/arial.ttf"
ARIAL_GRAS = "C:/Windows/Fonts/arialbd.ttf"

GAUCHE, DROITE = 56, 539  # marges d'une page A4 (595 x 842)
NOIR, GRIS, VERT = (0.1, 0.1, 0.1), (0.35, 0.35, 0.35), (0.12, 0.35, 0.25)


class Ecrivain:
    def __init__(self, page: pymupdf.Page):
        self.page = page
        page.insert_font(fontname="arial", fontfile=ARIAL)
        page.insert_font(fontname="arialgras", fontfile=ARIAL_GRAS)
        self.y = 60.0

    def ligne(self, texte: str, taille: float = 10, gras: bool = False, couleur=NOIR, x: float = GAUCHE,
              apres: float = 6) -> None:
        self.y += taille
        self.page.insert_text((x, self.y), texte, fontname="arialgras" if gras else "arial",
                              fontsize=taille, color=couleur)
        self.y += apres

    def paragraphe(self, texte: str, taille: float = 9.5, couleur=NOIR) -> None:
        rect = pymupdf.Rect(GAUCHE, self.y, DROITE, self.y + 200)
        reste = self.page.insert_textbox(rect, texte, fontname="arial", fontsize=taille, color=couleur,
                                         align=pymupdf.TEXT_ALIGN_JUSTIFY, lineheight=1.3)
        self.y += 200 - reste + 8

    def titre(self, texte: str) -> None:
        self.y += 6
        self.ligne(texte, 11, gras=True, couleur=VERT, apres=6)


def creer() -> None:
    doc = pymupdf.open()
    doc.set_metadata({"title": "Document d'entrée en relation", "author": "Cabinet Exemple Patrimoine",
                      "creator": "", "producer": ""})

    # ---------- Page 1 ----------
    e = Ecrivain(doc.new_page(width=595, height=842))
    e.ligne("CABINET EXEMPLE PATRIMOINE", 13, gras=True, couleur=VERT, apres=3)
    e.ligne("Conseil en gestion de patrimoine · 1 rue de l'Exemple, 75000 Paris · 01 00 00 00 00", 8.5, couleur=GRIS,
            apres=2)
    e.ligne("SAS au capital de 1 000 € · RCS Paris 000 000 000 · ORIAS n° 00 000 000 (numéros fictifs)", 8.5,
            couleur=GRIS, apres=18)
    e.ligne("DOCUMENT D'ENTRÉE EN RELATION", 15, gras=True, apres=14)

    e.ligne("Remis à : " + "." * 90, 10, apres=8)
    e.ligne("Demeurant : " + "." * 86, 10, apres=8)
    e.ligne("Remis le " + "." * 30 + " par " + "." * 50, 10, apres=12)

    e.titre("1. Qui sommes-nous ?")
    e.paragraphe(
        "Le Cabinet Exemple Patrimoine est un cabinet de conseil en gestion de patrimoine. Il est enregistré à "
        "l'ORIAS en qualité de conseiller en investissements financiers (CIF), membre d'une association agréée "
        "par l'Autorité des marchés financiers, et de courtier en assurance. Ces informations sont fictives et "
        "servent uniquement aux tests de l'application.")
    e.titre("2. Nature du conseil")
    e.paragraphe(
        "Le conseil fourni est un conseil non indépendant : le cabinet peut percevoir des rémunérations de la part "
        "des fournisseurs des produits recommandés. Le détail de ces rémunérations vous sera communiqué avant toute "
        "souscription. Le cabinet vérifie l'adéquation des solutions proposées à votre situation, à vos objectifs "
        "et à votre tolérance au risque.")

    e.titre("3. Vos objectifs")
    haut = e.y + 4
    colonnes = [GAUCHE, GAUCHE + 220, GAUCHE + 340, DROITE]
    hauteur_tete, hauteur_ligne = 20, 24
    p1 = doc[0]
    for i, nom in enumerate(["Objectif", "Horizon", "Montant"]):
        p1.insert_text((colonnes[i] + 6, haut + 14), nom, fontname="arialgras", fontsize=9.5, color=NOIR)
    lignes_y = [haut, haut + hauteur_tete] + [haut + hauteur_tete + hauteur_ligne * (k + 1) for k in range(3)]
    for y in lignes_y:
        p1.draw_line((GAUCHE, y), (DROITE, y), color=GRIS, width=0.6)
    for x in colonnes:
        p1.draw_line((x, haut), (x, lignes_y[-1]), color=GRIS, width=0.6)
    e.y = lignes_y[-1] + 14

    e.titre("4. Réclamations")
    e.paragraphe(
        "Pour toute réclamation, vous pouvez écrire au cabinet à l'adresse ci-dessus. Une réponse vous sera "
        "apportée sous deux mois au plus. En cas de désaccord, vous pouvez saisir gratuitement le médiateur "
        "(Médiateur Exemple, 1 avenue Fictive, 75000 Paris).")

    # ---------- Page 2 ----------
    e = Ecrivain(doc.new_page(width=595, height=842))
    e.titre("5. Rémunération")
    e.paragraphe(
        "Le cabinet peut être rémunéré par des honoraires, convenus à l'avance dans une lettre de mission, et/ou par "
        "des commissions versées par les fournisseurs. Aucune somme ne vous sera demandée sans votre accord écrit.")
    e.titre("6. Protection de vos données")
    e.paragraphe(
        "Vos données personnelles sont utilisées uniquement pour vous conseiller et respecter nos obligations "
        "légales. Vous pouvez y accéder, les corriger ou demander leur suppression en écrivant au cabinet.")

    e.titre("7. Informations complémentaires")
    for _ in range(3):
        e.ligne("." * 110, 10, apres=8)

    e.y += 6
    e.ligne("Support de remise :", 10, apres=0)
    p2 = doc[1]
    y_case = e.y - 9
    for x, mot in [(GAUCHE + 110, "Électronique"), (GAUCHE + 210, "Papier")]:
        p2.draw_rect(pymupdf.Rect(x, y_case, x + 9, y_case + 9), color=NOIR, width=0.8)
        p2.insert_text((x + 14, e.y), mot, fontname="arial", fontsize=10, color=NOIR)
    e.y += 22

    e.ligne("Fait à " + "." * 40 + ", le " + "." * 30, 10, apres=30)
    e.ligne("Signature du client", 10, apres=0)
    p2.insert_text((GAUCHE + 280, e.y), "Signature du conseiller", fontname="arial", fontsize=10, color=NOIR)

    doc.subset_fonts()  # comme un vrai PDF : la police n'est embarquée qu'en partie
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    doc.save(SORTIE, garbage=3, deflate=True)
    print(f"DER fictif créé : {SORTIE}")


if __name__ == "__main__":
    creer()
