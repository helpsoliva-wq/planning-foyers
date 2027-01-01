# -*- coding: utf-8 -*-
"""Une maison INVENTÉE, saisie comme par le questionnaire, pour les essais de l'appli (aucune vraie donnée)."""
H = 60

POSTES = [
    {"symbole": "AB", "description": "Accompagnement", "debut": 7 * H, "fin": 20 * H, "pause": H,
     "type": "accompagnement", "besoin": [1] * 7, "interim": "jamais"},
    {"symbole": "Groupe", "description": "Groupe de vie", "debut": 7 * H + 30, "fin": 20 * H + 30, "pause": H,
     "type": "accompagnement", "besoin": [2] * 7, "interim": "permis"},
    {"symbole": "V", "description": "Veille de nuit", "debut": 21 * H, "fin": 7 * H, "pause": 0,
     "type": "nuit", "besoin": [1] * 7, "interim": "permis"},
    {"symbole": "Adm", "description": "Administration", "debut": 8 * H, "fin": 17 * H, "pause": H,
     "type": "court", "besoin": [1, 1, 1, 1, 1, 0, 0], "interim": "vide_permis"},
]

EQUIPE = [
    ("Ana", "Berger", "fixe", 80, ["AB", "Groupe", "Adm"]),
    ("Bruno", "Costa", "fixe", 100, ["AB", "Groupe"]),
    ("Léa", "Perret", "fixe", 90, ["AB", "Groupe", "V"]),
    ("Marc", "Aubry", "fixe", 80, ["Groupe", "V"]),
    ("Nora", "Blanc", "fixe", 80, ["AB", "Groupe"]),
    ("Hugo", "Cornu", "fixe", 100, ["Groupe", "V", "Adm"]),
    ("Zoé", "Dumas", "fixe", 70, ["AB", "Groupe"]),
    ("Théo", "Girod", "fixe", 60, ["Groupe", "V"]),
    ("Emma", "Garnier", "fixe", 100, ["AB", "Groupe", "Adm"]),
    ("Paul", "Roux", "remplacant", 0, ["AB", "Groupe", "V"]),
    ("Inès", "Moreau", "remplacant", 0, ["Groupe", "V"]),
    ("Sam", "Weber", "remplacant", 0, ["Groupe"]),
]


def equipe(postes_ids: dict) -> list[dict]:
    sortie = []
    for prenom, nom, statut, taux, ps in EQUIPE:
        x = {"prenom": prenom, "nom": nom, "statut": statut, "taux": taux or 100,
             "postes": [postes_ids[p] for p in ps]}
        if statut == "remplacant":
            x["volume_mois"] = {"Paul": 160, "Inès": 120, "Sam": 100}[prenom] * H
            x["heures_annee"] = 0
        sortie.append(x)
    sortie[0]["referent"] = [postes_ids["AB"]]
    sortie[4]["referent"] = [postes_ids["AB"]]
    sortie[0]["remarques"] = "Préfère les blocs de deux jours"
    sortie[1]["solde"] = 14 * H                     # en avance de 14 h
    sortie[5]["solde"] = -6 * H
    sortie[8]["fin_contrat"] = "2027-06-30"
    for x, h in zip(sortie[9:], (150, 96, 110)):    # remplaçants : heures de janvier reprises de tipee
        x["heures_annee"], x["heures_annee_au"] = h * H, "2027-01"
    return sortie
