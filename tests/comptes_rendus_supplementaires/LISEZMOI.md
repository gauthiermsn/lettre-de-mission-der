# Comptes rendus supplémentaires (fictifs)

Écrits par un agent séparé qui ne voyait pas le code de l'extracteur (« à l'aveugle »).

- **lot_a** : premier lot à l'aveugle. Score avant correction : 72,8 %, 2 « sûr » faux.
  Il a ensuite servi à améliorer l'extracteur : ce n'est plus une mesure honnête, seulement un test de non-régression.
- **lot_b** : deuxième lot à l'aveugle, mesuré sans aucune retouche de l'extracteur :
  **81,8 % de champs justes, 0 « sûr » faux** (7 décembre 2026). C'est le chiffre le plus proche de la réalité.

Lancer un lot : `.venv\Scripts\python tests\score.py --dossier tests\comptes_rendus_supplementaires\lot_b --detail`

Pour mesurer honnêtement une nouvelle version : faire écrire un nouveau lot à l'aveugle, le mesurer avant toute correction.
