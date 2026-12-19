# -*- coding: utf-8 -*-
"""Le plafond du mois d'un remplaçant, et la semaine chargée permise avec un avertissement."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from planning_foyers.controle import controler            # noqa: E402
from planning_foyers.moteur import creer                   # noqa: E402
from planning_foyers.rythme import plafond_du_mois         # noqa: E402

H = 60
QUOTA = 1860 * H


def test_rythme_normal():
    r = plafond_du_mois(QUOTA, 0, 12, 155 * H)
    assert r["plafond"] == 155 * H and r["message"] == "ok"


def test_trois_mois_a_200_heures():
    # janvier, février, mars à 200 h : il reste 1 260 h pour 9 mois, soit 140 h par mois
    r = plafond_du_mois(QUOTA, 600 * H, 9, 200 * H)
    assert r["reste_annee"] == 1260 * H
    assert r["plafond"] == 140 * H and r["message"] == "plafonne"


def test_en_avance_mais_petit_volume():
    r = plafond_du_mois(QUOTA, 600 * H, 9, 100 * H)
    assert r["plafond"] == 100 * H and r["message"] == "attention"


def test_tout_cumuler_sur_9_mois():
    # une personne qui prévoit 3 mois sans travailler peut faire 1 860 ÷ 9 = 206 h 40 par mois
    r = plafond_du_mois(QUOTA, 0, 9, 200 * H)
    assert r["plafond"] == 200 * H and r["message"] == "ok"


def test_quota_epuise():
    assert plafond_du_mois(QUOTA, 1900 * H, 2, 100 * H)["plafond"] == 0


def _maison(mode, plafond=None):
    q = {"id": 0, "statut": "remplacant", "postes": [0], "semaine_max": 50 * H, "semaine_mode": mode}
    if plafond is not None:
        q["plafond_rythme"] = plafond
    return {"format": 1, "annee": 2027, "mois": 3, "feries": [],
            "postes": [{"id": 0, "debut": 7 * H, "fin": 19 * H, "compte": 12 * H, "long": True}],
            "besoins": [{"id": 0, "postes": [0], "nombre": 1, "manque": "interim"}], "personnes": [q]}


def test_semaine_de_60_heures_permise_avec_avertissement():
    plan = {"cases": [{"jour": d, "poste": 0, "personne": 0} for d in (1, 2, 3, 4, 5)],
            "manques": [{"jour": d, "besoin": 0, "nombre": 1} for d in range(6, 32)]}
    r = controler(_maison("alerte"), plan)
    assert r["fautes"] == []
    assert [a["code"] for a in r["alertes"]] == ["M3_SEMAINE"]
    assert {f["code"] for f in controler(_maison("strict"), plan)["fautes"]} == {"M3_SEMAINE"}


def test_le_moteur_respecte_le_plafond_du_mois():
    pb = _maison("alerte", plafond=140 * H)
    r = creer(pb, temps=5)
    c = controler(pb, r)
    assert c["fautes"] == []
    assert c["compteurs"][0]["minutes"] == 132 * H            # 11 journées de 12 h : la 12e dépasserait 140 h
    pb["personnes"][0]["plafond_rythme"] = 100 * H
    assert {f["code"] for f in controler(pb, r)["fautes"]} == {"M3_RYTHME"}
