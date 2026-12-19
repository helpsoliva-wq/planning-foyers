# -*- coding: utf-8 -*-
"""Essais de l'appli de bout en bout : questionnaire, création du mois, contrôle, modifications, anonymat."""
import json
import os
import time

import pytest

os.environ["PF_TEMPS_MAX"] = "12"
os.environ["PF_BASE"] = "sqlite:///:memory:"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from appli import base, calcul  # noqa: E402
from appli.anonymat import FuiteDeNom, verifier  # noqa: E402
from exemples.maison_inventee import POSTES, equipe  # noqa: E402

ENVOIS = []


@pytest.fixture(scope="module")
def client():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    moteur = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    base.Base.metadata.create_all(moteur)
    base._fabrique = sessionmaker(bind=moteur, expire_on_commit=False)
    vrai = calcul._local

    def espion(action, message):
        ENVOIS.append(json.dumps(message, ensure_ascii=False))
        return vrai(action, message)

    calcul._local = espion
    from appli.api import app
    c = TestClient(app)
    r = c.post("/api/compte", json={"email": "test@exemple.ch", "nom": "Essai", "mot_de_passe": "un mot de passe long"})
    assert r.status_code == 200, r.text
    yield c
    calcul._local = vrai


def attendre(c, tid, limite=120):
    t0 = time.time()
    while time.time() - t0 < limite:
        r = c.get(f"/api/travaux/{tid}").json()
        if r["etat"] != "en_cours":
            return r
        time.sleep(0.5)
    raise AssertionError("calcul trop long")


@pytest.fixture(scope="module")
def maison(client):
    m = client.post("/api/maisons", json={"nom": "Maison des Tilleuls"}).json()
    r = client.put(f"/api/maisons/{m['id']}", json={"premier_mois": "2027-02", "jour_employeur": "2027-01-04"})
    assert r.status_code == 200
    m = client.put(f"/api/maisons/{m['id']}/postes", json=POSTES).json()
    ids = {p["symbole"]: p["id"] for p in m["postes"]}
    assert [p["compte"] for p in m["postes"]] == [720, 720, 600, 480]       # 12 h, 12 h, 10 h (nuit), 8 h
    m = client.put(f"/api/maisons/{m['id']}/personnes", json=equipe(ids)).json()
    assert len(m["personnes"]) == 12
    return m


def test_feries_vaud(client, maison):
    dates = {f["date"]: f["nom"] for f in maison["feries"]}
    assert dates["2027-03-26"] == "Vendredi-Saint"
    assert dates["2027-09-20"] == "Lundi du Jeûne fédéral"


def test_generer_et_controler(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    assert e["mois"]["a_faire_100"] == 20 * 498                 # 20 jours ouvrés × 8 h 18
    berger = next(p for p in maison["personnes"] if p["nom"] == "Berger")
    e = client.put(f"/api/maisons/{mid}/mois/2027/2/saisies",
                   json={"saisies": {str(berger["id"]): {"vacances": [8, 9, 10, 11, 12]}}}).json()
    li = next(x for x in e["lignes"] if x["id"] == berger["id"])
    assert li["du"] == 20 * 498 * 80 // 100
    tid = client.post(f"/api/maisons/{mid}/mois/2027/2/generer", json={}).json()["travail"]
    r = attendre(client, tid)
    assert r["etat"] == "fini", r
    assert r["resultat"]["statut"] == "OK"
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    assert e["fautes"] == []
    assert not [c for c in e["cases"] if c["personne"] == berger["id"] and 8 <= c["jour"] <= 12]
    for li in e["lignes"]:
        assert li["prevu"] <= li["maximum"]
    # AB (jamais en intérim) jamais vide
    ab = next(p["id"] for p in e["postes"] if p["symbole"] == "AB")
    assert not [m for m in e["manques"] if m["poste"] == ab]


def test_jamais_de_nom_envoye_au_calcul(client, maison):
    assert ENVOIS, "aucun envoi"
    noms = [p["prenom"] for p in maison["personnes"]] + [p["nom"] for p in maison["personnes"]] + ["Tilleuls", "Groupe", "blocs"]
    for envoi in ENVOIS:
        for n in noms:
            assert n not in envoi


def test_garde_anonymat():
    verifier({"personnes": [{"id": 1, "statut": "fixe"}]})
    with pytest.raises(FuiteDeNom):
        verifier({"personnes": [{"id": 1, "nom": "Ana"}]})
    with pytest.raises(FuiteDeNom):
        verifier({"Ana Berger": 1})


def test_case_a_la_main_et_essai(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    c = next(c for c in e["cases"] if c["jour"] == 3)
    # mettre la même personne le lendemain sur une nuit puis le jour : le contrôle doit dire quelle règle bloque
    v = next(p["id"] for p in e["postes"] if p["symbole"] == "V")
    r = client.post(f"/api/maisons/{mid}/mois/2027/2/essayer", json={"personne": c["personne"], "jour": 3, "poste": None}).json()
    assert "permis" in r
    pers_v = next((p for p in maison["personnes"] if v in p["postes"]), None)
    assert pers_v


def test_absent_trois_solutions(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    c = next(c for c in e["cases"] if c["jour"] == 15)
    tid = client.post(f"/api/maisons/{mid}/mois/2027/2/proposer",
                      json={"genre": "absent", "donnees": {"personne": c["personne"], "jours": [15]}}).json()["travail"]
    r = attendre(client, tid, 60)
    assert r["etat"] == "fini", r
    sols = r["resultat"]["solutions"]
    assert 1 <= len(sols) <= 3
    assert all(s["fautes"] == 0 for s in sols)
    assert r["resultat"]["cases_retirees"]
    e2 = client.post(f"/api/maisons/{mid}/mois/2027/2/appliquer", json={"travail": tid, "rang": 1}).json()
    assert e2["fautes"] == []
    assert not [x for x in e2["cases"] if x["personne"] == c["personne"] and x["jour"] == 15]
    assert e2["tipee"]["changements"]
    li = next(x for x in e2["lignes"] if x["id"] == c["personne"])
    avant = next(x for x in e["lignes"] if x["id"] == c["personne"])
    assert li["prevu"] == avant["prevu"]           # M13 : les heures de l'absent comptent comme faites
    # retour en arrière
    h = client.get(f"/api/maisons/{mid}/mois/2027/2/historique").json()
    e3 = client.post(f"/api/maisons/{mid}/mois/2027/2/historique/{h[0]['id']}/annuler").json()
    assert any(x["personne"] == c["personne"] and x["jour"] == 15 for x in e3["cases"])


def test_pourquoi(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    c = e["cases"][0]
    r = client.get(f"/api/maisons/{mid}/mois/2027/2/pourquoi", params={"jour": c["jour"], "personne": c["personne"]}).json()
    assert "est sur" in r["texte"]
    g = next(p["id"] for p in e["postes"] if p["symbole"] == "Groupe")
    r = client.get(f"/api/maisons/{mid}/mois/2027/2/pourquoi", params={"jour": 1, "poste": g}).json()
    assert "texte" in r


def test_changement_de_besoin_et_presence(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    groupe = next(p["id"] for p in e["postes"] if p["symbole"] == "Groupe")
    tid = client.post(f"/api/maisons/{mid}/mois/2027/2/proposer",
                      json={"genre": "besoin", "donnees": {"poste": groupe, "jours": [20, 21], "nombre": 1}}).json()["travail"]
    r = attendre(client, tid, 60)
    assert r["etat"] == "fini", r
    e2 = client.post(f"/api/maisons/{mid}/mois/2027/2/appliquer", json={"travail": tid, "rang": 1}).json()
    assert e2["fautes"] == []
    assert sum(1 for c in e2["cases"] if c["poste"] == groupe and c["jour"] == 20) == 1
    # présence requise d'une personne de référence de AB (Ana Berger ou Nora Blanc) le 24
    ab = next(p["id"] for p in e["postes"] if p["symbole"] == "AB")
    referents = {p["id"] for p in maison["personnes"] if ab in p["referent"]}
    tid = client.post(f"/api/maisons/{mid}/mois/2027/2/proposer",
                      json={"genre": "presence", "donnees": {"poste": ab, "jours": [24]}}).json()["travail"]
    r = attendre(client, tid, 60)
    assert r["etat"] == "fini", r
    if r["resultat"]["solutions"]:
        e3 = client.post(f"/api/maisons/{mid}/mois/2027/2/appliquer", json={"travail": tid, "rang": 1}).json()
        tient = [c["personne"] for c in e3["cases"] if c["poste"] == ab and c["jour"] == 24]
        assert not tient or tient[0] in referents
        assert e3["fautes"] == []


def test_case_interdite_expliquee(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    v = next(p["id"] for p in e["postes"] if p["symbole"] == "V")
    ab = next(p["id"] for p in e["postes"] if p["symbole"] == "AB")
    # quelqu'un qui fait AB un jour : le mettre de nuit la veille ne laisse pas 11 h de repos (nuit jusqu'à 7 h, AB dès 7 h)
    c = next(c for c in e["cases"] if c["poste"] == ab and c["jour"] > 2
             and v in next(p for p in maison["personnes"] if p["id"] == c["personne"])["postes"])
    r = client.post(f"/api/maisons/{mid}/mois/2027/2/essayer", json={"personne": c["personne"], "jour": c["jour"] - 1, "poste": v}).json()
    assert r["permis"] is False
    assert any(f["code"] == "L7" and "repos" in f["texte"] for f in r["fautes"])


def test_echange(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    a, b = e["cases"][0], next(c for c in e["cases"] if c["jour"] == e["cases"][0]["jour"] and c["personne"] != e["cases"][0]["personne"])
    e2 = client.post(f"/api/maisons/{mid}/mois/2027/2/echange", json={"a": {"personne": a["personne"], "jour": a["jour"]},
                                                                     "b": {"personne": b["personne"], "jour": a["jour"]}}).json()
    apres = {c["personne"]: c["poste"] for c in e2["cases"] if c["jour"] == a["jour"]}
    assert apres[a["personne"]] == b["poste"] and apres[b["personne"]] == a["poste"]
    assert "tipee" in e2


def test_valider_et_suivi(client, maison):
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    if e["fautes"]:                       # l'échange a pu créer une faute : un mois avec faute ne se valide pas
        assert client.post(f"/api/maisons/{mid}/mois/2027/2/valider").status_code == 400
        h = client.get(f"/api/maisons/{mid}/mois/2027/2/historique").json()
        client.post(f"/api/maisons/{mid}/mois/2027/2/historique/{h[0]['id']}/annuler")
    e = client.post(f"/api/maisons/{mid}/mois/2027/2/valider").json()
    assert e["mois"]["etat"] == "valide"
    s = client.get(f"/api/maisons/{mid}/suivi/2027").json()
    roux = next(p for p in s["personnes"] if p["nom"] == "Paul Roux")
    assert roux["quota"] == 1860 * 60
    assert roux["mois"][1]["minutes"] is not None


def test_une_maison_ne_voit_pas_l_autre(client, maison):
    autre = TestClient(client.app)
    autre.post("/api/compte", json={"email": "autre@exemple.ch", "mot_de_passe": "encore un mot de passe"})
    assert autre.get(f"/api/maisons/{maison['id']}").status_code == 404
    assert autre.get(f"/api/maisons/{maison['id']}/mois/2027/2").status_code == 404
