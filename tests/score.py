"""Banc d'essai de l'extracteur : 20 comptes rendus fictifs.

Lancement (depuis le dossier du projet) :
    .venv\\Scripts\\python tests\\score.py
    .venv\\Scripts\\python tests\\score.py --detail      (affiche aussi chaque erreur)

Les réponses attendues (tests/comptes_rendus/attendus/) sont lues ici seulement,
jamais par l'extracteur.
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.stdout.reconfigure(encoding="utf-8")

DOSSIER = RACINE / "tests" / "comptes_rendus"
if "--dossier" in sys.argv:
    DOSSIER = Path(sys.argv[sys.argv.index("--dossier") + 1])
CHAMPS = ["civilite", "prenom", "nom", "date_remise", "adresse", "email", "date_rdv"]
CASES_OBJECTIF = ["objectif", "horizon", "montant"]
LIMITE_EXTRACTION = 1.0  # secondes
LIMITE_TOTAL = 3.0


def normaliser(v) -> str:
    """Comparaison souple : casse, accents des majuscules, espaces, ponctuation, « 1er »."""
    if v is None:
        return ""
    s = str(v).strip().lower()
    s = re.sub(r"\b1er\b", "1", s)
    s = re.sub(r"[\s,.;]+", " ", s).strip()
    s = s.replace(" €", "€").replace("€ /", "€/")
    s = re.sub(r"(\d) (?=\d{3}\b)", r"\1", s)  # 150 000 -> 150000
    return s


def comparer(attendu, obtenu, confiance, bilan, champ, erreurs, nom_cr):
    a, o = normaliser(attendu), normaliser(obtenu)
    b = bilan.setdefault(champ, {"justes": 0, "faux": 0, "vides": 0, "surs_faux": 0})
    if a == o:
        b["justes"] += 1
        return True
    if not o:
        b["vides"] += 1
        erreurs.append((nom_cr, champ, attendu, "(vide)", confiance))
    else:
        b["faux"] += 1
        if confiance == "sur":
            b["surs_faux"] += 1
        erreurs.append((nom_cr, champ, attendu, obtenu, confiance))
    return False


def main() -> int:
    detail = "--detail" in sys.argv

    t0 = time.perf_counter()
    from app.extraction import Contexte, extracteur_par_defaut, lire_fichier  # démarrage
    demarrage = time.perf_counter() - t0

    modele = json.loads((RACINE / "app" / "exemple" / "modele.json").read_text(encoding="utf-8"))
    reglages = json.loads((RACINE / "app" / "exemple" / "reglages.json").read_text(encoding="utf-8"))
    # depots.json est facultatif : sans lui, la date du fichier sert de date de dépôt (pour « hier »).
    fichier_depots = DOSSIER / "depots.json"
    depots = json.loads(fichier_depots.read_text(encoding="utf-8")) if fichier_depots.exists() else {}
    extracteur = extracteur_par_defaut()

    bilan: dict[str, dict] = {}
    erreurs: list[tuple] = []
    lignes = []
    temps_max_extraction = 0.0
    depassements = []

    fichiers = sorted(p for p in DOSSIER.iterdir() if p.suffix in (".txt", ".docx", ".pdf"))
    if not fichiers:
        print(f"Aucun compte rendu (.txt, .docx, .pdf) dans {DOSSIER}")
        return 1
    for chemin in fichiers:
        fichier_attendu = DOSSIER / "attendus" / f"{chemin.stem}.json"
        if not fichier_attendu.exists():
            print(f"⚠ {chemin.name} ignoré : pas de réponses attendues dans attendus/{chemin.stem}.json")
            continue
        try:
            attendu = json.loads(fichier_attendu.read_text(encoding="utf-8"))
        except ValueError as e:
            print(f"⚠ {chemin.name} ignoré : attendus/{chemin.stem}.json mal écrit ({e})")
            continue
        jour = depots.get(chemin.name) or date.fromtimestamp(chemin.stat().st_mtime).isoformat()
        contexte = Contexte(date_depot=date.fromisoformat(jour),
                            conseiller=reglages["conseiller"], cabinet=modele.get("cabinet", ""))

        a = time.perf_counter()
        texte = lire_fichier(chemin)
        b = time.perf_counter()
        resultat = extracteur.extraire(texte, modele, contexte)
        c = time.perf_counter()
        t_lecture, t_extraction, t_total = b - a, c - b, c - a
        temps_max_extraction = max(temps_max_extraction, t_extraction)
        if t_extraction > LIMITE_EXTRACTION or t_total > LIMITE_TOTAL:
            depassements.append(chemin.name)

        valeurs = {**resultat.valeurs, **resultat.email}
        justes = total = 0
        for champ in CHAMPS:
            v = valeurs.get(champ)
            total += 1
            justes += comparer(attendu.get(champ), v.valeur if v else "", v.confiance if v else "",
                               bilan, champ, erreurs, chemin.name)

        # Objectifs : rapprochés par libellé, l'ordre ne compte pas.
        obtenus = {o["objectif"].valeur: o for o in resultat.objectifs}
        for obj in attendu.get("objectifs", []):
            trouve = obtenus.pop(obj["objectif"], None)
            for case in CASES_OBJECTIF:
                total += 1
                champ_o = trouve[case] if trouve else None
                justes += comparer(obj[case], champ_o.valeur if champ_o else "",
                                   champ_o.confiance if champ_o else "", bilan, case, erreurs,
                                   f"{chemin.name} [{obj['objectif']}]")
        for nom_obj, o in obtenus.items():  # objectifs inventés
            for case in CASES_OBJECTIF:
                if o[case].valeur:
                    total += 1
                    comparer(None, o[case].valeur, o[case].confiance, bilan, case, erreurs,
                             f"{chemin.name} [en trop : {nom_obj}]")

        lignes.append((chemin.name, justes, total, t_lecture, t_extraction, t_total))

    # ---------- Affichage ----------
    print(f"\nDémarrage (chargement des bibliothèques, une seule fois) : {demarrage * 1000:.0f} ms\n")
    print(f"{'Compte rendu':<14}{'Justes':>10}   {'Lecture':>9}{'Extraction':>12}{'Total':>9}")
    for nom, j, t, tl, te, tt in lignes:
        alerte = "  ⚠ trop lent" if nom in depassements else ""
        print(f"{nom:<14}{j:>5} / {t:<3}   {tl * 1000:>6.0f} ms{te * 1000:>9.0f} ms{tt * 1000:>6.0f} ms{alerte}")

    print(f"\n{'Champ':<14}{'Justes':>8}{'Faux':>7}{'Vides':>7}{'« sûr » faux':>14}")
    tj = tf = tv = ts = 0
    for champ in CHAMPS + CASES_OBJECTIF:
        b = bilan.get(champ, {"justes": 0, "faux": 0, "vides": 0, "surs_faux": 0})
        print(f"{champ:<14}{b['justes']:>8}{b['faux']:>7}{b['vides']:>7}{b['surs_faux']:>14}")
        tj, tf, tv, ts = tj + b["justes"], tf + b["faux"], tv + b["vides"], ts + b["surs_faux"]
    total = tj + tf + tv
    pct = 100 * tj / total if total else 0
    print(f"{'TOTAL':<14}{tj:>8}{tf:>7}{tv:>7}{ts:>14}")

    if detail and erreurs:
        print("\nErreurs :")
        for nom, champ, att, obt, conf in erreurs:
            print(f"  {nom:<40} {champ:<12} attendu « {att} »  obtenu « {obt} »  ({conf or '-'})")

    print()
    ok_score, ok_sur, ok_temps = pct >= 90, ts == 0, not depassements
    print(f"{'✅' if ok_score else '❌'} Champs justes : {pct:.1f} %  (objectif : au moins 90 %)")
    print(f"{'✅' if ok_sur else '❌'} « sûr » faux : {ts}  (objectif : 0)")
    print(f"{'✅' if ok_temps else '❌'} Extraction la plus lente : {temps_max_extraction * 1000:.0f} ms  "
          f"(objectif : moins de 1 s, total moins de 3 s)")
    return 0 if (ok_score and ok_sur and ok_temps) else 1


if __name__ == "__main__":
    sys.exit(main())
