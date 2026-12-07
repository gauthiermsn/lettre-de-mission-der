"""Interface commune des extracteurs.

Aujourd'hui : un extracteur par règles (regex), sans IA.
Plus tard : un autre extracteur (par exemple une IA avec clé API) pourra
respecter la même interface, sans rien changer au reste de l'application.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
from typing import Protocol

# Niveaux de confiance affichés à l'écran (pastilles).
SUR = "sur"              # vert : sûr
A_VERIFIER = "verifier"  # orange : à vérifier
A_COMPLETER = "completer"  # rouge : à compléter (vide)


@dataclass
class Champ:
    valeur: str = ""
    confiance: str = A_COMPLETER
    source: str = ""  # phrase du compte rendu d'où vient la valeur

    @staticmethod
    def trouve(valeur: str, confiance: str, source: str = "") -> "Champ":
        if not valeur:
            return Champ()
        return Champ(valeur, confiance, " ".join(source.split()))


@dataclass
class Contexte:
    """Ce que l'extracteur sait en dehors du compte rendu (jamais les réponses attendues)."""
    date_depot: date                 # le jour du dépôt (sert pour « hier », dates sans année…)
    conseiller: str = ""             # à ne pas confondre avec le client
    cabinet: str = ""                # idem pour le nom du cabinet


@dataclass
class Resultat:
    valeurs: dict[str, Champ] = field(default_factory=dict)       # un champ par passage du modèle
    objectifs: list[dict[str, Champ]] = field(default_factory=list)
    email: dict[str, Champ] = field(default_factory=dict)         # email, date_rdv

    def vers_dict(self) -> dict:
        """Même forme que app/exemple/compte_rendu.json (utilisée par l'écran)."""
        return {
            "valeurs": {k: asdict(v) for k, v in self.valeurs.items()},
            "objectifs": [{k: asdict(v) for k, v in o.items()} for o in self.objectifs],
            "email": {k: asdict(v) for k, v in self.email.items()},
        }


class Extracteur(Protocol):
    def extraire(self, texte: str, modele: dict, contexte: Contexte) -> Resultat:
        """Lit le texte du compte rendu et remplit les passages du modèle."""
        ...
