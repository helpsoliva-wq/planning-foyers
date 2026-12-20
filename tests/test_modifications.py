# -*- coding: utf-8 -*-
"""Les modifications types sur la maison inventée : 3 solutions, vite, et 0 faute au contrôle."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "exemples"))
from tilleuls import probleme                                                       # noqa: E402
from planning_foyers.controle import controler                                      # noqa: E402
from planning_foyers.moteur import (changer_besoin, creer, declarer_absence,        # noqa: E402
                                    exiger_presence, reparer)


@pytest.fixture(scope="module")
def mois():
    pb = probleme()
    plan = creer(pb, temps=20)
    assert plan["statut"] == "OK" and controler(pb, plan)["fautes"] == []
    return pb, plan


def verifier(pb2, plan, solutions, duree):
    assert len(solutions) == 3
    assert duree < 10
    for s in solutions:
        assert controler(pb2, s)["fautes"] == []
        assert len(s["changements"]) >= 0
    assert len({str(s["changements"]) for s in solutions}) == 3      # trois réparations différentes


def jour_travaille(plan, personne, apres=1):
    return next(c["jour"] for c in plan["cases"] if c["personne"] == personne and c["jour"] >= apres)


def test_absent_un_jour(mois):
    pb, plan = mois
    d = jour_travaille(plan, 3, 10)
    avant = controler(pb, plan)["compteurs"][3]["minutes"]
    pb2 = declarer_absence(pb, plan, 3, [d])
    t = time.time()
    sol = reparer(pb2, plan)
    verifier(pb2, plan, sol, time.time() - t)
    assert all(not (c["personne"] == 3 and c["jour"] == d) for c in sol[0]["cases"])
    assert controler(pb2, sol[0])["compteurs"][3]["minutes"] >= avant - 1   # les heures de l'absent restent comptées


def test_absent_une_semaine(mois):
    pb, plan = mois
    pb2 = declarer_absence(pb, plan, 4, list(range(15, 22)))
    t = time.time()
    sol = reparer(pb2, plan, max_changements=12)
    verifier(pb2, plan, sol, time.time() - t)


def test_changement_de_besoin(mois):
    pb, plan = mois
    pb2 = changer_besoin(pb, 1, 18, 3)          # une personne de plus le soir du 18
    t = time.time()
    sol = reparer(pb2, plan)
    verifier(pb2, plan, sol, time.time() - t)


def test_presence_requise(mois):
    pb, plan = mois
    libres = [d for d in range(8, 27) if not any(c["personne"] == 6 and c["jour"] == d for c in plan["cases"])]
    pb2 = exiger_presence(pb, 6, libres[0])
    t = time.time()
    sol = reparer(pb2, plan)
    verifier(pb2, plan, sol, time.time() - t)
    assert any(c["personne"] == 6 and c["jour"] == libres[0] for c in sol[0]["cases"])


def test_les_remplacants_d_abord(mois):
    """Avec « les remplaçants d'abord », on ne touche pas plus de fixes que sans, et le planning reste sans faute."""
    pb, plan = mois
    fixes = {q["id"] for q in pb["personnes"] if q.get("statut") != "remplacant"}
    avant = {(c["personne"], c["jour"]): c["poste"] for c in plan["cases"]}

    def fixes_touches(sol):
        return sum(1 for c in sol["cases"] if c["personne"] in fixes and avant.get((c["personne"], c["jour"])) != c["poste"])

    for personne, jours in ((3, None), (4, list(range(15, 18)))):
        jours = jours or [jour_travaille(plan, personne, 10)]
        pb2 = declarer_absence(pb, plan, personne, jours)
        sans = reparer(pb2, plan, solutions=1, max_changements=10)
        avec = reparer(pb2, plan, solutions=1, max_changements=10, remplacants_dabord=True)
        assert sans and avec
        assert controler(pb2, avec[0])["fautes"] == []
        assert avec[0]["interim"] <= sans[0]["interim"]              # jamais plus d'intérim pour épargner un fixe
        assert fixes_touches(avec[0]) <= fixes_touches(sans[0])
