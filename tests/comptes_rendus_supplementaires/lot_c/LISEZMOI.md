# Lot C : vos propres comptes rendus (fictifs)

1. Déposez chaque compte rendu ici en `.txt` (ex. `c01.txt`), écrit sans regarder ce que trouve l'extracteur ; noms, e-mails et adresses inventés (e-mails en `@exemple.fr`).
2. Écrivez ses réponses dans `attendus/c01.json`, sur le modèle de `../lot_b/attendus/b01.json` (mettez `null` si l'information est absente). Facultatif : `depots.json`, ex. `{"c01.txt": "2026-12-08"}`, pour la date de dépôt (sinon : la date du fichier).
3. Lancez depuis le dossier du projet : `.venv\Scripts\python tests\score.py --dossier tests\comptes_rendus_supplementaires\lot_c --detail`
