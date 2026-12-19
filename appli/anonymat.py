# -*- coding: utf-8 -*-
"""
La garde de l'anonymat : avant chaque envoi au calcul, on vérifie que le message ne contient
que des numéros et quelques mots techniques connus. Sinon, l'envoi est bloqué.

Deux contrôles :
  1. la forme : chaque texte du message doit être une clé ou un mot de la liste blanche ;
  2. le fond : aucun nom, prénom ou symbole de la base n'apparaît dans le message.
"""
from __future__ import annotations

import json
import re

MOTS_PERMIS = {
    # valeurs
    "fixe", "remplacant", "interim", "jamais_interim", "obligatoire", "facultatif",
    "strict", "moyenne2", "alerte", "mois", "semaine",
    "jamais_interim", "interim_reparti", "heures", "weekends", "repos_isoles", "variete", "preferences",
}
CLE = re.compile(r"^[a-z_0-9]+$")


class FuiteDeNom(Exception):
    """Le message pour le calcul contient autre chose que des numéros : envoi refusé."""


def verifier(message: dict, noms_interdits: set[str] | None = None) -> None:
    def parcourir(x, chemin="racine"):
        if isinstance(x, dict):
            for k, v in x.items():
                if not isinstance(k, str) or not (CLE.match(k) or k.lstrip("-").isdigit()):
                    raise FuiteDeNom(f"clé non permise à {chemin}")
                parcourir(v, f"{chemin}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                parcourir(v, f"{chemin}[{i}]")
        elif isinstance(x, str):
            if x not in MOTS_PERMIS:
                raise FuiteDeNom(f"texte non permis à {chemin}")
        elif x is None or isinstance(x, (bool, int, float)):
            return
        else:
            raise FuiteDeNom(f"valeur non permise à {chemin}")

    parcourir(message)
    if noms_interdits:
        texte = json.dumps(message, ensure_ascii=False).lower()
        for nom in noms_interdits:
            nom = (nom or "").strip().lower()
            # Un symbole d'une ou deux lettres (« V », « AB ») ne peut pas apparaître : aucun texte libre ne passe.
            if len(nom) >= 3 and nom in texte:
                raise FuiteDeNom("un nom de la base apparaît dans le message")
