# -*- coding: utf-8 -*-
"""Fabrique des maisons inventées au hasard (toujours les mêmes pour une même graine)."""
import random

H = 60


def maison(graine: int) -> dict:
    r = random.Random(graine)
    annee, mois = 2027, r.choice([2, 3, 4, 6, 11])
    modeles = [
        (7 * H, 15 * H, 8 * H, False), (14 * H, 22 * H, 8 * H, False), (6 * H + 45, 19 * H + 45, 12 * H, True),
        (8 * H + 15, 21 * H + 15, 12 * H, True), (21 * H + 30, 31 * H, 9 * H + 30, True), (8 * H, 17 * H, 8 * H, False),
    ]
    choisis = r.sample(modeles, r.randint(3, 5))
    postes, besoins = [], []
    for i, (a, b, c, lg) in enumerate(choisis):
        po = {"id": i, "debut": a, "fin": b, "compte": c, "long": lg}
        be = {"id": i, "postes": [i], "nombre": r.choice([1, 1, 2]),
              "manque": r.choice(["interim", "interim", "jamais_interim", "facultatif"])}
        if r.random() < 0.25:
            po["jours"] = be["jours"] = [0, 1, 2, 3, 4]
            po["feries"] = be["feries"] = False
        postes.append(po)
        besoins.append(be)
    ids = [p["id"] for p in postes]
    personnes = []
    for n in range(r.randint(6, 14)):
        fixe = r.random() < 0.7
        ps = sorted(r.sample(ids, r.randint(1, len(ids))))
        q = {"id": n, "statut": "fixe" if fixe else "remplacant", "postes": ps,
             "max_affilee": r.choice([2, 3, 4, 5]), "weekends": {"max": r.choice([1, 2, 3])}}
        if fixe:
            du = r.choice([50, 60, 70, 80, 90, 100]) * 100 * H // 100 + 60 * H
            q["heures"] = {"max": du, "fenetre": [du - 8 * H, du], "cible": du}
        else:
            voulu = r.choice([60, 100, 140]) * H
            q["heures"] = {"max": voulu, "cible": voulu}
            q["semaine_max"] = 50 * H
            q["semaine_mode"] = r.choice(["strict", "moyenne2"])
            q["quota_annee_reste"] = r.choice([40, 400]) * H
        if r.random() < 0.3:
            a = r.randint(1, 20)
            q["absences"] = list(range(a, a + r.randint(1, 7)))
        if r.random() < 0.3:
            q["max_longs_affilee"] = 2
        if r.random() < 0.2:
            q["jours_semaine_impossibles"] = [r.randint(0, 6)]
        if r.random() < 0.2:
            q["jamais_de_suite"] = [[ps[0]]]
        if r.random() < 0.2:
            q["bloc_repos"] = {"jours": q["max_affilee"], "repos": 2}
        if r.random() < 0.2:
            q["bloc_libre"] = {"jours": 3, "fois": 1}
        if r.random() < 0.2:
            q["quotas"] = [{"postes": [ps[0]], "max": r.randint(2, 6)}]
        if r.random() < 0.3:
            p = choisis[ps[0]]
            q["avant"] = {"jours": [{"j": j, "debut": p[0], "fin": p[1], "compte": p[2], "long": p[3], "poste": ps[0]}
                                    for j in sorted(r.sample([0, -1, -2, -3], r.randint(1, 2)))],
                          "weekends": [r.random() < 0.5, r.random() < 0.5]}
        if r.random() < 0.2:
            jour = r.randint(21, 27)
            if jour not in q.get("absences", []):
                q["poses"] = [{"jour": jour, "poste": ps[-1]}]
        personnes.append(q)
    return {"format": 1, "annee": annee, "mois": mois, "feries": r.sample(range(1, 28), r.randint(0, 2)),
            "postes": postes, "besoins": besoins, "personnes": personnes,
            "maison": {"interim_max_jour": 2}}
