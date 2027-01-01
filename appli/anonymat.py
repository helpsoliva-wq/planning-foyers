# -*- coding: utf-8 -*-
"""
La garde de l'anonymat : avant chaque envoi au calcul, on vérifie que le message ne contient
que des numéros et des mots techniques connus. Sinon, l'envoi est bloqué.

Le vocabulaire est fermé : chaque clé et chaque texte du message doit être un mot du format
d'échange (docs/FORMAT.md). Un prénom, un nom ou un symbole ne peut donc pas passer, ni comme
valeur ni comme clé.

On ne compare pas le message aux noms de la base : une personne qui s'appelle « Max » ou « Sem »
ressemble à un mot technique (« max », « semaine_max ») et bloquait toute sa maison pour rien.
"""
from __future__ import annotations

CLES_PERMISES = frozenset({
    # l'enveloppe
    "probleme", "plan", "depart", "temps", "solutions", "max_changements", "jour", "jours", "besoin", "personne",
    "remplacants_dabord", "a_couvrir",
    # le problème
    "format", "annee", "mois", "feries", "postes", "besoins", "personnes", "maison", "priorites",
    "presences", "reserves",
    # un poste, un besoin
    "id", "debut", "fin", "compte", "long", "dates", "nombre", "nombre_ferie", "manque", "exceptions",
    "presents_min", "sans_groupe",
    # une personne
    "statut", "absences", "deja_compte", "heures", "max", "min", "fenetre", "cible", "cibles_postes",
    "jours_semaine_impossibles", "poses", "poste", "requis", "max_affilee", "max_longs_affilee",
    "weekends", "entier", "bloc_repos", "repos", "bloc_libre", "fois", "jamais_de_suite", "memes_jours",
    "comparaisons", "plus", "moins", "quotas", "min_souhaite", "variete", "part_max", "semaine_max", "semaine_mode",
    "quota_annee_reste", "plafond_rythme", "avant", "j",
    # la maison
    "meme_poste_weekend", "interim_max_jour", "fixes_max_weekend", "interim_max_poste_mois",
    "interim_serie_max", "jours_max_semaine", "conge_hebdo_jours", "repos_min", "repos_weekend",
    "weekends_suite_max",
    # le plan
    "cases", "manques",
})

MOTS_PERMIS = frozenset({
    "fixe", "remplacant", "interim", "jamais_interim", "obligatoire", "facultatif",
    "strict", "moyenne2", "alerte", "mois", "semaine",
    "interim_reparti", "heures", "weekends", "repos_isoles", "variete", "preferences",
})


class FuiteDeNom(Exception):
    """Le message pour le calcul contient autre chose que des numéros : envoi refusé."""


def _numero(k: str) -> bool:
    return k.lstrip("-").isdigit()


def verifier(message: dict) -> None:
    def parcourir(x, chemin="racine"):
        if isinstance(x, dict):
            for k, v in x.items():
                if not isinstance(k, str) or not (k in CLES_PERMISES or _numero(k)):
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
