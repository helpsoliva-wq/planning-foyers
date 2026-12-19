# -*- coding: utf-8 -*-
"""
Maison des Tilleuls : une maison INVENTÉE pour les essais (aucune vraie donnée).
12 personnes, 4 postes dont une veille de nuit, février 2027.
Les noms et les symboles ci-dessous restent dans l'appli : le moteur ne reçoit que le problème en numéros.
"""
import json
import sys

NOMS = ["Ana Berger", "David Favre", "Léa Perret", "Marc Aubry", "Nora Blanc", "Hugo Cornu",
        "Zoé Dumas", "Théo Girod", "Inès Moreau", "Paul Roux", "Lina Vidal", "Sam Weber"]
SYMBOLES = ["M", "S", "V", "B"]      # Matin, Soir, Veille (nuit), Bureau

H = 60
DU_100 = 20 * 498                    # février 2027 : 20 jours ouvrés × 8 h 18 (41,5 h ÷ 5)


def probleme():
    postes = [
        {"id": 0, "debut": 7 * H, "fin": 15 * H, "compte": 8 * H, "long": False},
        {"id": 1, "debut": 14 * H, "fin": 22 * H, "compte": 8 * H, "long": False},
        {"id": 2, "debut": 21 * H + 45, "fin": 24 * H + 7 * H + 15, "compte": 9 * H + 30, "long": True},
        {"id": 3, "debut": 8 * H + 30, "fin": 17 * H, "compte": 8 * H, "long": False, "jours": [0, 1, 2, 3, 4]},
    ]
    besoins = [
        {"id": 0, "postes": [0], "nombre": [3, 3, 3, 3, 3, 2, 2], "manque": "interim"},
        {"id": 1, "postes": [1], "nombre": 2, "manque": "interim"},
        {"id": 2, "postes": [2], "nombre": 1, "manque": "jamais_interim"},
        {"id": 3, "postes": [3], "nombre": 1, "manque": "facultatif", "jours": [0, 1, 2, 3, 4]},
    ]
    taux = [100, 100, 90, 80, 80, 80, 70, 60, 50]
    savoir = [[0, 1, 3], [0, 1, 2], [0, 1, 2], [0, 1], [1, 2], [0, 1, 2, 3], [0, 1], [0, 2], [0, 1]]
    personnes = []
    for i, (t, ps) in enumerate(zip(taux, savoir)):
        du = DU_100 * t // 100
        personnes.append({
            "id": i, "statut": "fixe", "postes": ps,
            "heures": {"max": du + 2 * H, "fenetre": [du - 6 * H, du], "cible": du},
            "max_affilee": 4, "max_longs_affilee": 3,
            "weekends": {"max": 2}, "variete": [p for p in ps if p != 3],
        })
    personnes[0]["quotas"] = [{"postes": [3], "min": 4, "max": 8}]
    personnes[5]["quotas"] = [{"postes": [3], "max": 4}]
    personnes[1]["absences"] = [8, 9, 10, 11, 12, 13, 14]            # une semaine de vacances
    personnes[1]["deja_compte"] = 5 * 498
    personnes[3]["jours_semaine_impossibles"] = [2]                  # jamais le mercredi
    personnes[6]["memes_jours"] = [8]
    personnes[2]["poses"] = [{"jour": 5, "poste": 0, "compte": 6 * H}]   # poste réduit déjà posé
    for i, (voulu, ps) in enumerate([(100 * H, [0, 1]), (155 * H, [0, 1, 2]), (60 * H, [2])], start=9):
        personnes.append({
            "id": i, "statut": "remplacant", "postes": ps,
            "heures": {"max": voulu, "cible": voulu},
            "semaine_max": 50 * H, "semaine_mode": "alerte", "quota_annee_reste": 1860 * H - 150 * H,
            "max_affilee": 4, "max_longs_affilee": 3, "weekends": {"max": 2},
        })
    personnes[10]["bloc_repos"] = {"jours": 4, "repos": 2}
    return {
        "format": 1, "annee": 2027, "mois": 2, "feries": [],
        "postes": postes, "besoins": besoins, "personnes": personnes,
        "maison": {"interim_max_jour": 2, "fixes_max_weekend": 5},
    }


if __name__ == "__main__":
    json.dump(probleme(), sys.stdout, indent=1)
