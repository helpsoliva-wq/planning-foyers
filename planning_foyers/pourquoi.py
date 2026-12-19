# -*- coding: utf-8 -*-
"""
Le « pourquoi » d'une case à remplacer : pour chaque personne, la règle qui l'empêche de la tenir.

Ce fichier s'appuie sur le contrôle indépendant, pas sur le moteur : on essaie de mettre la
personne sur la case, et on regarde quelles fautes nouvelles le contrôle trouve.
Il rend des codes de règles ; l'appli les traduit en phrases avec les noms.
"""
from __future__ import annotations

import copy

from .controle import controler


def pourquoi_manque(pb: dict, plan: dict, jour: int, besoin: int) -> list[dict]:
    b = next(x for x in pb["besoins"] if x["id"] == besoin)
    base = {(f["code"], f["personne"], f["jour"], f["detail"]) for f in controler(pb, plan)["fautes"]}
    pris = {c["personne"]: c["poste"] for c in plan["cases"] if c["jour"] == jour}
    manques = [m for m in plan.get("manques", []) if not (m["jour"] == jour and m["besoin"] == besoin)]
    reste = next((m["nombre"] for m in plan.get("manques", []) if m["jour"] == jour and m["besoin"] == besoin), 0) - 1
    if reste > 0:
        manques.append({"jour": jour, "besoin": besoin, "nombre": reste})
    sortie = []
    for q in pb["personnes"]:
        n = q["id"]
        if n in pris:
            sortie.append({"personne": n, "raisons": ["DEJA_EN_POSTE"], "poste_tenu": pris[n]})
            continue
        meilleur = None
        for p in b["postes"]:
            essai = copy.deepcopy(plan)
            essai["cases"].append({"jour": jour, "poste": p, "personne": n})
            essai["manques"] = manques
            nouvelles = [f for f in controler(pb, essai)["fautes"]
                         if (f["code"], f["personne"], f["jour"], f["detail"]) not in base]
            if meilleur is None or len(nouvelles) < len(meilleur):
                meilleur = nouvelles
        sortie.append({"personne": n, "raisons": sorted({f["code"] for f in meilleur}),
                       "details": [f["detail"] for f in meilleur]})
    return sortie
