"""Fabrique 2 DER fictifs DÉJÀ REMPLIS (même cabinet, 2 clients inventés) pour tester « Mon modèle ».

Lancer : .venv\\Scripts\\python outils\\creer_der_paire.py
Résultat : tests/der_paire/DER_client_A.pdf et DER_client_B.pdf (données entièrement fictives).

Les PDF sont imprimés par Microsoft Edge (comme beaucoup de DER produits par un logiciel web) :
on retrouve donc les mêmes particularités que dans un vrai DER (polices Type3, police de titre
embarquée en partie, texte qui se recompose quand le nom du client est plus long).
Structure calquée sur un DER réel : couverture, intermédiaire, contrat, réclamations,
communication + objectifs, attestation et signatures.
"""

from __future__ import annotations

import html
import subprocess
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "tests" / "der_paire"
EDGE = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]

CABINET = "Cabinet Exemple Patrimoine"
CONSEILLER = "Thomas HIGADÈRE"
MENTIONS = (f"{CABINET}, SAS au capital de 10 000,00 € - SIREN 000 000 000, RCS Lyon - 1 place Exemple, 69000 Lyon - "
            "01 00 00 00 00 · contact@cabinet.exemple.test - Immatriculé à l'ORIAS sous le n° 00 000 000 "
            "(www.orias.fr) en qualité de courtier d'assurance")

CLIENTS = {
    "A": {
        "civilite": "Monsieur", "prenom": "Paul", "nom": "LEFORT", "accord": "",
        "adresse": "12 rue des Lilas, 69003 Lyon", "email": "p.lefort@exemple.fr",
        "date": "12 novembre 2026",
        "support": "Le choix du support de remise n'a pas encore été recueilli auprès du client.",
        "objectifs": [("Protéger sa famille", "Long terme (> 8 ans)", "100 000 €")],
    },
    "B": {
        "civilite": "Madame", "prenom": "Juliette", "nom": "BERNARDIN-ROUX", "accord": "e",
        "adresse": "4 avenue Foch, 75116 Paris", "email": "j.bernardin@exemple.fr",
        "date": "3 décembre 2026",
        "support": "La cliente a choisi de recevoir les informations sur support durable électronique.",
        "objectifs": [("Préparer la retraite", "Long terme (> 8 ans)", "150 000 €"),
                      ("Financer les études des enfants", "Moyen terme (3 à 8 ans)", "40 000 €"),
                      ("Épargne de précaution", "Court terme (< 3 ans)", "15 000 €")],
    },
}

CSS = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; color: #2a2a2a; }
.page { width: 210mm; height: 297mm; position: relative; padding: 20mm 18mm 0 18mm; page-break-after: always; overflow: hidden; }
.page:last-child { page-break-after: auto; }
.tete { position: absolute; top: 10mm; left: 18mm; right: 18mm; font-size: 7pt; letter-spacing: .08em; display: flex; justify-content: space-between; color: #555; }
.pied { position: absolute; bottom: 10mm; left: 18mm; right: 18mm; font-size: 6.2pt; color: #666; display: flex; gap: 10mm; }
.pied span:last-child { white-space: nowrap; font-size: 7pt; }
h1, .titre, .nom-client, .signataire { font-family: Georgia, serif; font-weight: 600; }
h2 { font-size: 7.7pt; letter-spacing: .1em; margin: 18pt 0 8pt; }
p, li { font-size: 8.2pt; line-height: 1.5; margin: 0 0 6pt; }
.couverture { background: #f6f3ee; }
.couverture .bloc { position: absolute; top: 110mm; left: 20mm; right: 20mm; }
.surtitre { font-size: 8pt; letter-spacing: .3em; }
.titre { font-size: 38pt; line-height: 1.05; margin: 6pt 0 26pt; }
.nom-client { font-size: 17pt; margin: 0 0 8pt; }
.legal-couv { position: absolute; bottom: 18mm; left: 20mm; font-size: 7.4pt; }
table { width: 100%; border-collapse: collapse; margin: 6pt 0; }
th { font-size: 6.9pt; text-align: left; letter-spacing: .06em; padding: 5pt 4pt; border-bottom: 1px solid #999; }
td { font-size: 7.8pt; padding: 7pt 4pt; border-bottom: 1px solid #ddd; }
.infos td:first-child { width: 36%; color: #555; }
.signatures { display: flex; gap: 20mm; margin-top: 14pt; }
.signatures div { flex: 1; font-size: 7pt; }
.signataire { font-size: 11pt; margin: 4pt 0 50pt; }
"""


def _page(titre_tete: str, n: int, contenu: str) -> str:
    return (f'<section class="page"><div class="tete"><span>DOCUMENT D\'ENTRÉE EN RELATION</span><span>{titre_tete}</span></div>'
            f'{contenu}<div class="pied"><span>{html.escape(MENTIONS)}</span><span>{n} / 6</span></div></section>')


def document(c: dict) -> str:
    client = f"{c['prenom']} {c['nom']}"
    lignes = "".join(f"<tr><td>{html.escape(o)}</td><td>{html.escape(h)}</td><td>{html.escape(m)}</td></tr>"
                     for o, h, m in c["objectifs"])
    pages = [
        f'''<section class="page couverture"><div class="bloc"><div class="surtitre">ENTRÉE EN RELATION</div>
            <div class="titre">Document<br>d'entrée en relation</div>
            <div class="nom-client">{html.escape(c['civilite'])} {html.escape(client)}</div>
            <p>Remis le {c['date']} par {CONSEILLER}</p><p>{CABINET}</p></div>
            <div class="legal-couv">Informations légales communiquées lors de l'entrée en relation, articles L. 521-2 et<br>suivants du Code des assurances</div></section>''',
        _page("VOTRE INTERMÉDIAIRE", 2, f'''<h1 style="font-size:21pt">Document d'entrée en relation</h1>
            <p>Vous êtes entré en relation avec un intermédiaire en assurance dont l'activité est réglementée et contrôlée. Le présent document réunit les informations légales que cet intermédiaire doit vous communiquer lors de l'entrée en relation.</p>
            <h2>VOTRE INTERMÉDIAIRE</h2>
            <table class="infos"><tr><td>Intermédiaire</td><td>{CABINET}, SAS au capital de 10 000,00 €</td></tr>
            <tr><td>Immatriculation</td><td>SIREN 000 000 000, RCS Lyon</td></tr>
            <tr><td>ORIAS</td><td>N° 00 000 000 en qualité de courtier d'assurance, consultable sur www.orias.fr</td></tr>
            <tr><td>Responsabilité civile professionnelle</td><td>Assureur Exemple RCP, contrat n° RCP 0000 000 000</td></tr>
            <tr><td>Autorité de contrôle</td><td>Autorité de Contrôle Prudentiel et de Résolution (ACPR), 4 place de Budapest, 75436 Paris Cedex 09</td></tr></table>
            <h2>VOS COORDONNÉES</h2>
            <table class="infos"><tr><td>Adresse</td><td>{html.escape(c['adresse'])}</td></tr>
            <tr><td>E-mail</td><td>{html.escape(c['email'])}</td></tr></table>
            <h2>MONTANTS DE GARANTIE</h2>
            <p>Intermédiation en assurance : 1 500 000 € par sinistre et 2 500 000 € par année d'assurance, du 1er janvier 2026 au 31 décembre 2026.</p>'''),
        _page("LA FOURNITURE DU CONTRAT", 3, f'''<h2>LA FOURNITURE DU CONTRAT</h2>
            <p>{CABINET} n'est pas soumis à une obligation contractuelle de travailler exclusivement avec une ou plusieurs entreprises d'assurance. Il fonde son analyse sur un nombre restreint de contrats présents sur le marché.</p>
            <h2>LA RÉMUNÉRATION</h2>
            <p>Pour les contrats distribués, {CABINET} est rémunéré sur la base d'une commission incluse dans la prime d'assurance.</p>
            <h2>POLITIQUE EN MATIÈRE DE DURABILITÉ</h2>
            <p>{CABINET} tient compte des facteurs de durabilité au sens du règlement (UE) 2019/2088 du 27 novembre 2019. Ces éléments sont expliqués au client au cours de la mission.</p>'''),
        _page("RÉCLAMATIONS ET MÉDIATION", 4, '''<h2>RÉCLAMATIONS</h2>
            <p>Toute réclamation peut être adressée par courrier ou par courrier électronique. Le cabinet en accuse réception sous dix jours ouvrables et y répond sous deux mois au plus.</p>
            <h2>MÉDIATION</h2>
            <p>En cas de désaccord, le client peut saisir gratuitement le médiateur de l'assurance, 1 rue de la Médiation, 75001 Paris.</p>'''),
        _page("COMMUNICATION", 5, f'''<h2>MODES DE COMMUNICATION ET SUPPORT DURABLE</h2>
            <p>Les informations réglementaires peuvent être remises au client sur support papier ou sur support durable électronique, notamment par fichier PDF adressé par courrier électronique.</p>
            <p>{html.escape(c['support'])}</p>
            <h2>MISE À JOUR DES INFORMATIONS</h2>
            <p>{CABINET} fait parvenir au client toute mise à jour de ces informations, par courrier ou par courrier électronique.</p>
            <h2>VOS OBJECTIFS</h2>
            <table><tr><th>OBJECTIF</th><th>HORIZON DE PLACEMENT</th><th>MONTANT ENVISAGÉ</th></tr>{lignes}</table>
            <p>Ces objectifs sont ceux exprimés lors de l'entretien. Ils servent de base au conseil et se corrigent à tout moment.</p>'''),
        _page("ATTESTATION ET SIGNATURES", 6, f'''<h1 style="font-size:16pt">Attestation</h1>
            <p>Je soussigné{c['accord']} {html.escape(client)} atteste avoir reçu le présent document, avoir pris connaissance des informations qu'il contient et les avoir comprises. Établi en deux exemplaires, dont un remis au client. Fait à Lyon, le {c['date']}.</p>
            <div class="signatures"><div>LE CLIENT<div class="signataire">{html.escape(client)}</div>Lu et approuvé, le ..... / ..... / .....</div>
            <div>LE CONSEILLER<div class="signataire">{CONSEILLER}</div>Lu et approuvé, le ..... / ..... / .....</div></div>'''),
    ]
    return f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>Document d\'entrée en relation</title><style>{CSS}</style></head><body>{"".join(pages)}</body></html>'


def main() -> None:
    edge = next((e for e in EDGE if e.exists()), None)
    if not edge:
        raise SystemExit("Microsoft Edge introuvable : il sert à imprimer les DER fictifs.")
    SORTIE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for lettre, client in CLIENTS.items():
            page = Path(tmp) / f"der_{lettre}.html"
            page.write_text(document(client), encoding="utf-8")
            cible = SORTIE / f"DER_client_{lettre}.pdf"
            subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--user-data-dir={Path(tmp) / 'profil'}", f"--print-to-pdf={cible}", page.as_uri()],
                           check=True, timeout=60, capture_output=True)
            print("créé :", cible.relative_to(RACINE))


if __name__ == "__main__":
    main()
