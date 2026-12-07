# Comptes rendus supplémentaires (fictifs)

Écrits « à l'aveugle » (sans voir le code de l'extracteur).

- **lot_a** : premier lot, écrit par un agent séparé. Avant correction : 72,8 %, 2 « sûr » faux.
  Il a ensuite servi à corriger l'extracteur : ce n'est plus une mesure honnête, seulement un test de non-régression.
- **lot_b** : deuxième lot, écrit par un agent séparé. Mesuré d'abord sans retouche : 81,8 % de justes, 14 champs faux,
  0 « sûr » faux (7 décembre 2026). Il a ensuite servi à la passe « mieux vaut vide que faux » (0 champ faux) :
  lui non plus n'est plus une mesure honnête.
- **lot_c** : vos propres comptes rendus (voir lot_c/LISEZMOI.md). C'est le prochain chiffre honnête.

Lancer un lot : `.venv\Scripts\python tests\score.py --dossier tests\comptes_rendus_supplementaires\lot_b --detail`
