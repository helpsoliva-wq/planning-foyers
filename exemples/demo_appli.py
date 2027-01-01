# -*- coding: utf-8 -*-
"""
Remplit l'appli avec la Maison des Tilleuls, INVENTÉE (aucune vraie donnée), pour une démo.

    python -m exemples.demo_appli            # compte demo@exemple.ch, mot de passe « demonstration »
"""
from __future__ import annotations

import sys

from fastapi.testclient import TestClient

from appli.api import app
from exemples.maison_inventee import POSTES, equipe

EMAIL, MDP = "demo@exemple.ch", "demonstration"


def main(premier_mois: str = "2027-02") -> None:
    c = TestClient(app)
    r = c.post("/api/compte", json={"email": EMAIL, "nom": "Démo", "mot_de_passe": MDP})
    if r.status_code != 200:
        r = c.post("/api/connexion", json={"email": EMAIL, "mot_de_passe": MDP})
        r.raise_for_status()
    m = c.post("/api/maisons", json={"nom": "Maison des Tilleuls"}).json()
    c.put(f"/api/maisons/{m['id']}", json={"premier_mois": premier_mois, "jour_employeur": "2026-12-28",
                                           "questionnaire_etape": 5}).raise_for_status()
    m = c.put(f"/api/maisons/{m['id']}/postes", json=POSTES).json()
    ids = {p["symbole"]: p["id"] for p in m["postes"]}
    c.put(f"/api/maisons/{m['id']}/personnes", json=equipe(ids)).raise_for_status()
    print(f"Maison des Tilleuls créée (n° {m['id']}). Connexion : {EMAIL} / {MDP}")


if __name__ == "__main__":
    main(*sys.argv[1:])
