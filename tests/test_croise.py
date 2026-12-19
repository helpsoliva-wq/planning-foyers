# -*- coding: utf-8 -*-
"""
Essais croisés : le moteur et le contrôle sont écrits séparément et doivent toujours être d'accord.
1. Tout planning rendu par le moteur passe le contrôle avec 0 faute.
2. Un planning abîmé au hasard est accepté par les deux, ou refusé par les deux.
"""
import calendar
import copy
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from generateur import maison                                  # noqa: E402
from planning_foyers.controle import controler                 # noqa: E402
from planning_foyers.moteur import admet, creer                # noqa: E402

import os
GRAINES = list(range(1, int(os.environ.get("GRAINES", "12")) + 1))
_cache = {}


def planning(graine):
    if graine not in _cache:
        pb = maison(graine)
        _cache[graine] = (pb, creer(pb, temps=6))
    return _cache[graine]


def refaire_manques(pb, plan):
    """Recompte les cases « à remplacer » d'un planning (écrit ici à part, sans le moteur ni le contrôle)."""
    nd = calendar.monthrange(pb["annee"], pb["mois"])[1]
    wd1 = calendar.weekday(pb["annee"], pb["mois"], 1)
    manques = []
    for b in pb["besoins"]:
        if b.get("manque") == "facultatif":
            continue
        for d in range(1, nd + 1):
            if b.get("jours") is not None and (wd1 + d - 1) % 7 not in b["jours"]:
                continue
            if d in pb["feries"] and b.get("feries") is False:
                continue
            nb = sum(1 for c in plan["cases"] if c["jour"] == d and c["poste"] in b["postes"])
            if b["nombre"] - nb > 0:
                manques.append({"jour": d, "besoin": b["id"], "nombre": b["nombre"] - nb})
    return {"cases": plan["cases"], "manques": manques}


@pytest.mark.parametrize("graine", GRAINES)
def test_le_moteur_passe_le_controle(graine):
    pb, r = planning(graine)
    if r["statut"] == "IMPOSSIBLE":
        pytest.skip("maison impossible à planifier")
    assert r["statut"] == "OK"
    assert controler(pb, r)["fautes"] == []
    assert admet(pb, r)


@pytest.mark.parametrize("graine", GRAINES)
def test_planning_abime_meme_verdict(graine):
    pb, r = planning(graine)
    if r["statut"] != "OK":
        pytest.skip("maison impossible à planifier")
    rnd = random.Random(1000 + graine)
    nd = calendar.monthrange(pb["annee"], pb["mois"])[1]
    refus = 0
    for essai in range(25):
        plan = {"cases": copy.deepcopy(r["cases"])}
        for _ in range(rnd.randint(1, 2)):
            geste = rnd.choice(["retirer", "ajouter", "donner", "changer"])
            if geste == "retirer" and plan["cases"]:
                plan["cases"].pop(rnd.randrange(len(plan["cases"])))
            elif geste == "ajouter":
                q = rnd.choice(pb["personnes"])
                d = rnd.randint(1, nd)
                if not any(c["personne"] == q["id"] and c["jour"] == d for c in plan["cases"]):
                    plan["cases"].append({"jour": d, "poste": rnd.choice(pb["postes"])["id"], "personne": q["id"]})
            elif geste == "donner" and plan["cases"]:
                c = rnd.choice(plan["cases"])
                autre = rnd.choice(pb["personnes"])["id"]
                if not any(x["personne"] == autre and x["jour"] == c["jour"] for x in plan["cases"]):
                    c["personne"] = autre
            elif geste == "changer" and plan["cases"]:
                rnd.choice(plan["cases"])["poste"] = rnd.choice(pb["postes"])["id"]
        plan = refaire_manques(pb, plan)
        rapport = controler(pb, plan)
        ok_controle = not rapport["fautes"]
        ok_moteur = admet(pb, plan)
        assert ok_controle == ok_moteur, (essai, rapport["fautes"][:5], rapport["alertes"][:5])
        refus += not ok_controle
    assert refus > 0          # l'essai sert à quelque chose : des plannings abîmés ont bien été refusés
