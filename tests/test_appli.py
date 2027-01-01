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
    with pytest.raises(FuiteDeNom):
        verifier({"personnes": [{"id": 1, "ana": 3}]})           # un prénom en clé ne passe pas non plus
    with pytest.raises(FuiteDeNom):
        verifier({"personnes": [{"id": 1, "statut": "Max"}]})    # ni un prénom qui ressemble à un mot technique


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
    assert all(s["phrases"] and ("le reprend" in s["phrases"][0] or "intérim" in s["phrases"][0] or "pas remplacé" in s["phrases"][0])
               for s in sols), [s["phrases"] for s in sols]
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


def test_absent_sur_un_poste_qu_on_ne_remplace_pas(client, maison):
    """Une journée courte (admin) d'un absent reste vide : personne n'y est déplacé, pas d'intérim non plus."""
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    adm = next(p for p in e["postes"] if p["symbole"] == "Adm")
    assert adm["se_remplace"] is False                                  # une journée courte, par défaut
    assert all(p["se_remplace"] for p in e["postes"] if p["symbole"] != "Adm")
    c = next(c for c in e["cases"] if c["poste"] == adm["id"] and c["jour"] >= 8)
    tid = client.post(f"/api/maisons/{mid}/mois/2027/2/proposer",
                      json={"genre": "absent", "donnees": {"personne": c["personne"], "jours": [c["jour"]]}}).json()["travail"]
    r = attendre(client, tid, 60)
    assert r["etat"] == "fini", r
    assert [x["remplace"] for x in r["resultat"]["cases_retirees"]] == [False]
    sols = r["resultat"]["solutions"]
    assert sols and sols[0]["fautes"] == 0
    assert sols[0]["changements"] == []                                 # rien à déplacer : la case reste vide
    e2 = client.post(f"/api/maisons/{mid}/mois/2027/2/appliquer", json={"travail": tid, "rang": 1}).json()
    assert e2["fautes"] == []
    assert not [x for x in e2["cases"] if x["poste"] == adm["id"] and x["jour"] == c["jour"]]
    assert not [x for x in e2["manques"] if x["jour"] == c["jour"] and x["poste"] == adm["id"]]
    assert e2["besoins"][str(adm["id"])][str(c["jour"])] == 0
    h = client.get(f"/api/maisons/{mid}/mois/2027/2/historique").json()
    e3 = client.post(f"/api/maisons/{mid}/mois/2027/2/historique/{h[0]['id']}/annuler").json()
    assert e3["besoins"][str(adm["id"])][str(c["jour"])] == 1
    assert any(x["personne"] == c["personne"] and x["jour"] == c["jour"] for x in e3["cases"])


def test_reglage_se_remplace_par_poste(client, maison):
    mid = maison["id"]
    m = client.get(f"/api/maisons/{mid}").json()
    assert all(p["remplace"] is None for p in m["postes"])              # pas réglé : selon le type du poste
    postes = [{**p, "remplace": True} if p["symbole"] == "Adm" else p for p in m["postes"]]
    m2 = client.put(f"/api/maisons/{mid}/postes", json=postes).json()
    assert next(p for p in m2["postes"] if p["symbole"] == "Adm")["remplace"] is True
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    assert next(p for p in e["postes"] if p["symbole"] == "Adm")["se_remplace"] is True
    # Poste « on remplace » mais « peut rester vide » (comme la VOD) : quelqu'un de l'équipe le reprend, jamais l'intérim.
    adm = next(p for p in e["postes"] if p["symbole"] == "Adm")
    c = next((c for c in e["cases"] if c["poste"] == adm["id"] and c["jour"] >= 8), None)
    if c is not None:
        tid = client.post(f"/api/maisons/{mid}/mois/2027/2/proposer",
                          json={"genre": "absent", "donnees": {"personne": c["personne"], "jours": [c["jour"]]}}).json()["travail"]
        sols = attendre(client, tid, 60)["resultat"]["solutions"]
        assert sols and sols[0]["fautes"] == 0 and sols[0]["interim_plus"] <= 0, sols[:1]
        assert "le reprend" in sols[0]["phrases"][0], sols[0]["phrases"]
        assert any(x["jour"] == c["jour"] and x["poste"] == adm["id"] and x["personne"] != c["personne"]
                   for x in sols[0]["plan"]["cases"])
        cles = [(tuple(x["phrases"]), x["interim_plus"]) for x in sols]
        assert len(cles) == len(set(cles)) and len(sols) <= 3
    m3 = client.put(f"/api/maisons/{mid}/postes", json=m["postes"]).json()
    assert next(p for p in m3["postes"] if p["symbole"] == "Adm")["remplace"] is None


def test_base_plus_ancienne_mise_a_niveau(tmp_path):
    """Une base créée avant le réglage « se remplace » reçoit la colonne au démarrage, sans rien perdre."""
    from sqlalchemy import create_engine, inspect, text
    moteur = create_engine(f"sqlite:///{tmp_path / 'ancienne.db'}")
    base.Base.metadata.create_all(moteur)
    with moteur.begin() as cx:
        cx.execute(text("ALTER TABLE postes DROP COLUMN remplace"))
    assert "remplace" not in {c["name"] for c in inspect(moteur).get_columns("postes")}
    assert base.mettre_a_niveau(moteur) == ["postes.remplace"]
    assert "remplace" in {c["name"] for c in inspect(moteur).get_columns("postes")}
    assert base.mettre_a_niveau(moteur) == []


def test_vacances_posees_d_avance(client, maison):
    """Des vacances sur plusieurs mois pas encore faits : notées partout, et le rythme du remplaçant en tient compte."""
    mid = maison["id"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    li = next(x for x in e["lignes"] if x["statut"] == "remplacant")
    rythme_avant = li["rythme"]
    r = client.post(f"/api/maisons/{mid}/vacances", json={"personne": li["id"], "du": "2027-03-01", "au": "2027-05-31"})
    assert r.status_code == 200, r.text
    assert r.json()["jours"] == 92 and r.json()["deja_planifies"] == []
    per = [x for x in client.get(f"/api/maisons/{mid}/vacances/2027").json() if x["personne"] == li["id"]]
    assert [(x["du"], x["au"], x["jours"]) for x in per] == [("2027-03-01", "2027-05-31", 92)]
    assert per[0]["texte"] == "du 1 mars au 31 mai 2027"
    avril = client.get(f"/api/maisons/{mid}/mois/2027/4").json()
    assert next(x for x in avril["lignes"] if x["id"] == li["id"])["vacances"] == list(range(1, 31))
    # 3 mois de vacances sur les 11 qui restent : le quota se répartit sur 8 mois au lieu de 11
    e2 = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    rythme_apres = next(x for x in e2["lignes"] if x["id"] == li["id"])["rythme"]
    assert abs(rythme_apres - rythme_avant * 11 // 8) <= 2
    su = client.get(f"/api/maisons/{mid}/suivi/2027").json()
    ls = next(x for x in su["personnes"] if x["id"] == li["id"])
    assert ls["mois"][3]["vacances"] == 30 and ls["mois_travailles"] == "7"       # mars à décembre moins 3 mois
    # un jour où la personne a déjà une case : pas touché, et signalé
    c = next(c for c in e["cases"] if c["personne"] == li["id"])
    jour = f"2027-02-{c['jour']:02d}"
    r = client.post(f"/api/maisons/{mid}/vacances", json={"personne": li["id"], "du": jour, "au": jour}).json()
    assert r["jours"] == 0 and [d["date"] for d in r["deja_planifies"]] == [jour]
    # on retire tout
    r = client.post(f"/api/maisons/{mid}/vacances", json={"personne": li["id"], "du": "2027-03-01", "au": "2027-05-31",
                                                          "retirer": True}).json()
    assert r["jours"] == 92
    assert not [x for x in client.get(f"/api/maisons/{mid}/vacances/2027").json() if x["personne"] == li["id"]]
    e3 = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    assert next(x for x in e3["lignes"] if x["id"] == li["id"])["rythme"] == rythme_avant


def test_parts_des_mois():
    from fractions import Fraction
    from appli.traduction import parts_des_mois
    assert parts_des_mois(2027, 10, None, {}) == [1, 1, 1]
    assert parts_des_mois(2027, 10, None, {11: list(range(1, 31)), 12: list(range(1, 16))}) == [1, 0, Fraction(16, 31)]
    assert parts_des_mois(2027, 10, "2027-11-30", {}) == [1, 1]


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


# --------------------------------------------------------------- une maison aux prénoms courts (20/12/2026)
# Une personne appelée « Max » ou « Sem » ressemblait à un mot technique et bloquait toute la maison.
PRENOMS_COURTS = ["Max", "Sem", "Var", "Fin", "Jour", "Min", "Mois", "Plan", "Cas", "Nom", "Deb"]


@pytest.fixture(scope="module")
def maison_courte(client):
    m = client.post("/api/maisons", json={"nom": "Max"}).json()
    client.put(f"/api/maisons/{m['id']}", json={"premier_mois": "2027-01"})
    postes = [{"symbole": s, "description": f"Groupe {s}", "debut": 7 * 60, "fin": 20 * 60, "pause": 60,
               "type": "accompagnement", "besoin": [1] * 7, "besoin_ferie": 1, "interim": "permis"}
              for s in ("Max", "Jour", "Fin", "Sem", "Id", "Pos")]
    postes.append({"symbole": "Adm", "description": "Bureau", "debut": 7 * 60, "fin": 16 * 60, "pause": 60,
                   "type": "accompagnement", "besoin": [1, 1, 1, 1, 1, 0, 0], "besoin_ferie": 0, "interim": "permis"})
    m = client.put(f"/api/maisons/{m['id']}/postes", json=postes).json()
    tous = [p["id"] for p in m["postes"]]
    gens = [{"prenom": pr, "nom": "Cible", "statut": "fixe", "taux": 80, "postes": tous} for pr in PRENOMS_COURTS]
    gens += [{"prenom": pr, "nom": "Heures", "statut": "remplacant", "taux": 100, "postes": tous,
              "volume_mois": 140 * 60, "heures_annee": 0} for pr in ("Lea", "Tom", "Eva")]
    r = client.put(f"/api/maisons/{m['id']}/personnes", json=gens)
    assert r.status_code == 200, r.text
    return r.json()


def test_prenoms_courts_ne_bloquent_pas(client, maison_courte):
    mid = maison_courte["id"]
    r = client.get(f"/api/maisons/{mid}/mois/2027/1")
    assert r.status_code == 200, r.text
    tid = client.post(f"/api/maisons/{mid}/mois/2027/1/generer", json={}).json()["travail"]
    t = attendre(client, tid)
    assert t["etat"] == "fini", t
    assert t["resultat"]["statut"] == "OK", t
    e = client.get(f"/api/maisons/{mid}/mois/2027/1").json()
    assert e["cases"] and e["fautes"] == []
    for envoi in ENVOIS:
        assert "Cible" not in envoi and "Groupe" not in envoi and "Bureau" not in envoi


def test_toutes_les_options_passent_la_garde(client, maison_courte):
    """Chaque préférence et chaque réglage que l'appli sait envoyer doit être dans le vocabulaire de la garde."""
    mid = maison_courte["id"]
    m = client.get(f"/api/maisons/{mid}").json()
    p1, p2 = m["postes"][0]["id"], m["postes"][1]["id"]
    gens = m["personnes"]
    gens[0]["preferences"] = {"max_affilee": 3, "max_longs_affilee": 2, "weekends_max": 1,
                              "bloc_repos": {"jours": 3, "repos": 2}, "jamais_meme_poste_de_suite": True,
                              "memes_jours": [gens[1]["id"]], "comparaisons": [{"plus": p1, "moins": p2}],
                              "quotas": [{"postes": [p1], "min": 1, "max": 20}], "jours_impossibles": [2]}
    gens[1]["preferences"] = {"bloc_libre": {"jours": 3, "fois": 1}}
    gens[2]["referent"] = [p1]
    assert client.put(f"/api/maisons/{mid}/personnes", json=gens).status_code == 200
    regl = {**m["reglages"], "interim_max_jour": 3, "fixes_max_weekend": 4, "weekends_entiers": True,
            "semaine_mode_remplacant": "moyenne2",
            "colloque": {**m["reglages"]["colloque"], "actif": True, "jour_semaine": 1, "postes": [p1, p2]}}
    assert client.put(f"/api/maisons/{mid}", json={"reglages": regl}).status_code == 200
    r = client.put(f"/api/maisons/{mid}/mois/2027/1/saisies",
                   json={"saisies": {str(gens[3]["id"]): {"requis": [{"jour": 12, "postes": [p1]}], "vacances": [20, 21]}}})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/maisons/{mid}/mois/2027/1").status_code == 200
    assert client.get(f"/api/maisons/{mid}/mois/2027/2").status_code == 200      # avec la mémoire du mois d'avant


def test_arreter_un_calcul(client, maison_courte):
    mid = maison_courte["id"]
    tid = client.post(f"/api/maisons/{mid}/mois/2027/3/generer", json={}).json()["travail"]
    t = client.post(f"/api/travaux/{tid}/arreter").json()
    assert t["etat"] == "erreur" and "arrêté" in t["erreur"]
    time.sleep(16)                                # le calcul finit dans son coin ; son résultat est jeté
    assert client.get(f"/api/travaux/{tid}").json()["etat"] == "erreur"
    assert not client.get(f"/api/maisons/{mid}/mois/2027/3").json()["cases"]


def test_calcul_interrompu_par_un_redemarrage(client, maison_courte):
    from appli import travaux
    with base.session() as s:
        t = base.Travail(maison_id=maison_courte["id"], mois_id=None, genre="generer", duree_prevue=30)
        s.add(t)
        s.commit()
        tid = t.id
    travaux.reprendre_au_demarrage()
    t = client.get(f"/api/travaux/{tid}").json()
    assert t["etat"] == "erreur" and "redémarré" in t["erreur"]


# --------------------------------------------------------------- « J'ai déjà mon planning » : coller la grille
def grille_collee():
    """Une grille inventée, comme copiée depuis un tableur : en-tête des jours, puis une ligne par personne."""
    import calendar
    lignes = ["Nom\tTaux\t" + "\t".join(str(d) for d in range(1, 29))]
    def ligne(nom, taux, f):
        return nom + "\t" + taux + "\t" + "\t".join(f(d, calendar.weekday(2027, 2, d)) for d in range(1, 29))
    lignes.append(ligne("Lina Favre", "80%", lambda d, js: "J" if js in (0, 1) else ("vac" if 8 <= d <= 12 else "")))
    lignes.append(ligne("Omar Rey", "100%", lambda d, js: "J" if js in (2, 3, 4) else ""))
    lignes.append(ligne("Nina Blanc", "", lambda d, js: "S*" if js in (0, 2, 4) else ("j" if js == 5 else "")))
    lignes.append(ligne("Yves Noir", "60%", lambda d, js: "S" if js in (1, 3) else ("J" if js == 6 else "")))
    lignes.append(ligne("Intérim", "", lambda d, js: "S" if js == 5 else ""))
    lignes.append(ligne("Paul Vert", "50%", lambda d, js: "Rendez-vous chez le dentiste à 14 h" if d == 3 else ("malade" if d == 4 else "")))
    lignes.append("Total\t\t" + "\t".join("2" for _ in range(28)))
    return "\n".join(lignes)


def test_coller_son_planning(client):
    m = client.post("/api/maisons", json={"nom": "Maison du Lac"}).json()
    assert m["questionnaire_etape"] == 0                      # d'abord le choix : créer, ou j'ai déjà mon planning
    mid = m["id"]
    corps = {"annee": 2027, "mois": 2, "texte": grille_collee()}
    a = client.post(f"/api/maisons/{mid}/coller", json={**corps, "essai": True}).json()
    assert [l["nom"] for l in a["lignes"]] == ["Lina Favre", "Omar Rey", "Nina Blanc", "Yves Noir", "Intérim", "Paul Vert"]
    assert next(l for l in a["lignes"] if l["nom"] == "Intérim")["genre"] == "interim"
    genres = {x["symbole"]: x["genre"] for x in a["symboles"]}
    assert genres == {"J": "poste", "S": "poste", "vac": "vacances", "malade": "absence"}
    assert any("texte long" in x for x in a["avertissements"])
    assert client.get(f"/api/maisons/{mid}").json()["personnes"] == []        # l'essai n'écrit rien

    r = client.post(f"/api/maisons/{mid}/coller", json={**corps, "essai": False})
    assert r.status_code == 200, r.text
    m = r.json()["maison"]
    assert m["questionnaire_etape"] == 1 and m["premier_mois"] == "2027-02"
    postes = {p["symbole"]: p for p in m["postes"]}
    assert set(postes) == {"J", "S"}
    assert postes["J"]["besoin"] == [1, 1, 1, 1, 1, 1, 1]
    assert postes["S"]["besoin"] == [1, 1, 1, 1, 1, 1, 0]                     # le samedi : tenu par la ligne d'intérim
    gens = {p["prenom"]: p for p in m["personnes"]}
    assert set(gens) == {"Lina", "Omar", "Nina", "Yves", "Paul"}
    assert gens["Lina"]["taux"] == 80 and gens["Nina"]["taux"] == 100
    assert sorted(gens["Nina"]["postes"]) == sorted([postes["J"]["id"], postes["S"]["id"]])
    e = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    assert e["mois"]["a_un_plan"]
    assert len([c for c in e["cases"] if c["personne"] == gens["Omar"]["id"]]) == 12
    lina = next(x for x in e["lignes"] if x["id"] == gens["Lina"]["id"])
    assert not [c for c in e["cases"] if c["personne"] == gens["Paul"]["id"]]
    s_ = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    # les vacances collées sont reprises, l'absence n'a pas de motif, le texte long n'est gardé nulle part
    brut = json.dumps(s_, ensure_ascii=False)
    assert "dentiste" not in brut and "malade" not in brut
    assert lina
    # le samedi, le poste S est « à remplacer » (ligne d'intérim), pas une faute de saisie
    assert any(x["poste"] == postes["S"]["id"] for x in e["manques"])
    # un mois collé compte ses heures dans le suivi de l'année (avant : 0 heure)
    suivi = client.get(f"/api/maisons/{mid}/suivi/2027").json()
    omar = next(x for x in suivi["personnes"] if x["id"] == gens["Omar"]["id"])
    fev = next(x for x in omar["mois"] if x["mois"] == 2)
    assert fev["minutes"] and fev["minutes"] > 0
    # coller une deuxième fois ne crée pas de doublon
    r = client.post(f"/api/maisons/{mid}/coller", json={**corps, "essai": False}).json()
    assert len(r["maison"]["personnes"]) == 5 and len(r["maison"]["postes"]) == 2


def test_coller_autre_chose_qu_un_planning(client):
    mid = client.post("/api/maisons", json={"nom": "Maison du Pré"}).json()["id"]
    r = client.post(f"/api/maisons/{mid}/coller", json={"annee": 2027, "mois": 2, "texte": "Bonjour,\nvoici mes notes du jour."})
    assert r.status_code == 400 and "planning" in r.json()["detail"]


def test_plusieurs_mois_d_un_coup(client, maison):
    """Trois mois à la suite : un mois déjà fait est gardé, les autres sont créés, sans faute."""
    mid = maison["id"]
    avant = client.get(f"/api/maisons/{mid}/mois/2027/2").json()
    tid = client.post(f"/api/maisons/{mid}/mois/2027/2/generer_suite", json={"nombre": 3}).json()["travail"]
    t = attendre(client, tid, 180)
    assert t["etat"] == "fini", t
    r = t["resultat"]
    assert r["statut"] == "OK", r
    assert sorted(r["faits"] + r["gardes"]) == sorted(["février 2027", "mars 2027", "avril 2027"])
    if avant["cases"]:
        assert "février 2027" in r["gardes"]
        assert client.get(f"/api/maisons/{mid}/mois/2027/2").json()["cases"] == avant["cases"]
    for mo in (3, 4):
        e = client.get(f"/api/maisons/{mid}/mois/2027/{mo}").json()
        assert e["cases"] and e["fautes"] == [], (mo, e["fautes"][:3])
    # relancé : tout est déjà fait, rien n'est touché
    tid = client.post(f"/api/maisons/{mid}/mois/2027/2/generer_suite", json={"nombre": 3}).json()["travail"]
    t = attendre(client, tid, 60)
    assert t["resultat"]["faits"] == [] and len(t["resultat"]["gardes"]) == 3


def test_lien_pour_la_personne_qui_planifie(client, maison):
    """Un lien d'invitation : la personne invitée fait le planning, mais ne change pas les réglages."""
    from appli.api import app
    mid = maison["id"]
    assert client.get(f"/api/maisons/{mid}").json()["peut_regler"] is True
    r = client.post(f"/api/maisons/{mid}/invitations").json()
    chemin = r["chemin"]
    jeton = chemin.rsplit("/", 1)[1]
    assert len(r["invitations"]) == 1 and jeton not in json.dumps(r["invitations"])

    autre = TestClient(app)
    assert autre.get(f"/api/invitations/{jeton}").json() == {"maison": "Maison des Tilleuls"}      # sans compte
    assert autre.get("/api/invitations/nimporte-quoi").status_code == 404
    assert autre.post(f"/api/invitations/{jeton}/accepter").status_code == 401                    # il faut un compte
    r = autre.post("/api/compte", json={"email": "coordo@exemple.ch", "nom": "Coordo", "invitation": jeton,
                                        "mot_de_passe": "un autre mot de passe"})
    assert r.status_code == 200, r.text
    assert autre.get(f"/api/maisons/{mid}").status_code == 404                                    # pas encore acceptée
    assert autre.post(f"/api/invitations/{jeton}/accepter").json() == {"maison": mid}
    assert [(m["id"], m["peut_regler"]) for m in autre.get("/api/moi").json()["maisons"]] == [(mid, False)]
    m = autre.get(f"/api/maisons/{mid}").json()
    assert m["peut_regler"] is False and len(m["personnes"]) == 12
    # le planning : oui
    assert autre.get(f"/api/maisons/{mid}/mois/2027/2").status_code == 200
    assert autre.get(f"/api/maisons/{mid}/suivi/2027").status_code == 200
    # les réglages : non
    assert autre.put(f"/api/maisons/{mid}", json={"nom": "Autre nom"}).status_code == 403
    assert autre.put(f"/api/maisons/{mid}/postes", json=m["postes"]).status_code == 403
    assert autre.put(f"/api/maisons/{mid}/personnes", json=m["personnes"]).status_code == 403
    assert autre.post(f"/api/maisons/{mid}/coller", json={"texte": "x", "essai": True}).status_code == 403
    assert autre.get(f"/api/maisons/{mid}/acces").status_code == 403
    assert autre.post(f"/api/maisons/{mid}/invitations").status_code == 403
    assert client.get(f"/api/maisons/{mid}").json()["nom"] == "Maison des Tilleuls"
    # le lien a servi : il ne marche plus pour quelqu'un d'autre
    trois = TestClient(app)
    assert trois.get(f"/api/invitations/{jeton}").status_code == 404
    # la personne qui a réglé la maison voit qui a accès, et peut retirer l'accès
    v = client.get(f"/api/maisons/{mid}/acces").json()
    assert [(p["email"], p["peut_regler"]) for p in v["personnes"]] == [("test@exemple.ch", True), ("coordo@exemple.ch", False)]
    assert v["invitations"] == []
    inv = next(p for p in v["personnes"] if not p["peut_regler"])
    moi_id = next(p for p in v["personnes"] if p["moi"])["id"]
    assert len(client.delete(f"/api/maisons/{mid}/acces/{moi_id}").json()["personnes"]) == 2      # jamais soi-même
    assert len(client.delete(f"/api/maisons/{mid}/acces/{inv['id']}").json()["personnes"]) == 1
    assert autre.get(f"/api/maisons/{mid}").status_code == 404


def test_la_page_d_entree_n_est_pas_gardee_par_le_navigateur(client):
    r = client.get("/")
    if r.status_code == 200:                    # les pages sont construites
        assert "no-cache" in r.headers.get("cache-control", "")
        assert "no-cache" in client.get("/m/1/mois/2027/2").headers.get("cache-control", "")


def test_colloque_seulement_les_jours_choisis(client):
    """Le colloque a lieu les jours choisis sur l'année : un mercredi enlevé n'a ni poste de colloque ni présence exigée."""
    m = client.post("/api/maisons", json={"nom": "Maison du Colloque"}).json()
    mid = m["id"]
    client.put(f"/api/maisons/{mid}", json={"premier_mois": "2027-03", "jour_employeur": "2027-01-04"})
    postes = POSTES + [{"symbole": "Col", "description": "Colloque", "debut": 13 * 60, "fin": 16 * 60, "pause": 0,
                        "type": "court", "besoin": [0, 0, 9, 0, 0, 0, 0], "interim": "vide_permis"}]
    m = client.put(f"/api/maisons/{mid}/postes", json=postes).json()
    ids = {p["symbole"]: p["id"] for p in m["postes"]}
    gens = equipe(ids)
    for g in gens:
        if g["statut"] == "fixe":
            g["postes"] = g["postes"] + [ids["Col"]]
    m = client.put(f"/api/maisons/{mid}/personnes", json=gens).json()
    regl = {**m["reglages"], "colloque": {**m["reglages"]["colloque"], "actif": True, "jour_semaine": 2,
                                          "postes": [ids["Col"]], "sans_dates": ["2027-03-10", "2027-03-24", "2027-04-07"]}}
    m = client.put(f"/api/maisons/{mid}", json={"reglages": regl}).json()
    assert m["reglages"]["colloque"]["sans_dates"] == ["2027-03-10", "2027-03-24", "2027-04-07"]
    t = attendre(client, client.post(f"/api/maisons/{mid}/mois/2027/3/generer", json={}).json()["travail"])
    assert t["etat"] == "fini", t
    e = client.get(f"/api/maisons/{mid}/mois/2027/3").json()
    jours = sorted({c["jour"] for c in e["cases"] if c.get("poste") == ids["Col"]})
    assert jours and set(jours) <= {3, 17, 31}, jours           # mercredis de mars 2027 : 3, 10, 17, 24, 31
    assert not e["fautes"], e["fautes"]
    # On change les jours après coup : le mois déjà fait suit tout seul (le 17 part, le 10 revient si c'est sans faute).
    regl["colloque"] = {**regl["colloque"], "sans_dates": ["2027-03-17", "2027-03-24", "2027-04-07"]}
    m = client.put(f"/api/maisons/{mid}", json={"reglages": regl}).json()
    suivi = m["colloque_suivi"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/3").json()
    jours = {c["jour"] for c in e["cases"] if c.get("poste") == ids["Col"]}
    if suivi["suivis"]:
        assert 17 not in jours and 10 in jours and not e["fautes"], (jours, e["fautes"])
    else:                                   # le mois ne peut pas suivre sans faute : rien n'est touché, on le dit
        assert suivi["a_refaire"] == ["mars 2027"] and 17 in jours and 10 not in jours
    # Enlever seulement un jour : toujours suivi, sans faute de plus.
    regl["colloque"] = {**regl["colloque"], "sans_dates": ["2027-03-10", "2027-03-17", "2027-03-24", "2027-03-31", "2027-04-07"]}
    m = client.put(f"/api/maisons/{mid}", json={"reglages": regl}).json()
    assert m["colloque_suivi"]["suivis"] == ["mars 2027"]
    e = client.get(f"/api/maisons/{mid}/mois/2027/3").json()
    assert {c["jour"] for c in e["cases"] if c.get("poste") == ids["Col"]} <= {3} and not e["fautes"]


def test_rendez_vous(client, maison):
    """Un rendez-vous : l'accompagnement est tenu ce jour-là par une des personnes choisies, sans aucun motif."""
    mid = maison["id"]
    base = f"/api/maisons/{mid}/mois/2027/2"
    e = client.get(base).json()
    ab = next(p["id"] for p in maison["postes"] if p["symbole"] == "AB")
    peuvent = [p["id"] for p in maison["personnes"] if ab in p["postes"]]
    jour, tenu = next((c["jour"], c["personne"]) for c in e["cases"] if c.get("poste") == ab and c["jour"] > 8)
    absents = {l["id"] for l in e["lignes"] if jour in l.get("absences", [])}
    choix = [i for i in peuvent if i != tenu and i not in absents][:2]
    t = attendre(client, client.post(f"{base}/proposer", json={"genre": "rdv", "donnees": {
        "jours": [jour], "poste": ab, "personnes": choix, "heure": "11:00"}}).json()["travail"])
    assert t["etat"] == "fini", t
    assert t["resultat"]["solutions"], "aucune solution pour le rendez-vous"
    assert "Rendez-vous" in t["resultat"]["titre"] and "11 h" in t["resultat"]["titre"]
    s1 = t["resultat"]["solutions"][0]
    assert len(s1["phrases"]) == 1 and "tient le AB" in s1["phrases"][0], s1["phrases"]
    cles = [(tuple(x["phrases"]), x["interim_plus"]) for x in t["resultat"]["solutions"]]
    assert len(cles) == len(set(cles)), "deux solutions disent la même chose"
    e = client.post(f"{base}/appliquer", json={"travail": t["id"], "rang": 1}).json()
    sur = [c["personne"] for c in e["cases"] if c["jour"] == jour and c.get("poste") == ab]
    assert sur and sur[0] in choix
    rdv = [r for r in e["rendez_vous"] if r["jour"] == jour]
    assert rdv and rdv[0]["ok"] and rdv[0]["heure"] == "11:00" and len(rdv[0]["personnes"]) == 2
    assert not e["fautes"], e["fautes"]
    # La personne est déjà sur le poste : une seule réponse, « rien ne change », sans solutions parasites.
    t = attendre(client, client.post(f"{base}/proposer", json={"genre": "rdv", "donnees": {
        "jours": [jour], "poste": ab, "personnes": [sur[0]] + [i for i in peuvent if i != sur[0]][:3]}}).json()["travail"])
    sols = t["resultat"]["solutions"]
    assert len(sols) == 1 and not sols[0]["changements"] and "Rien ne change" in sols[0]["phrases"][0], sols
    e = client.delete(f"{base}/rdv", params={"jour": jour, "poste": ab}).json()
    assert not [r for r in e["rendez_vous"] if r["jour"] == jour]
    # Avant que le mois soit fait : le rendez-vous est gardé pour la génération.
    e = client.post(f"/api/maisons/{mid}/mois/2027/11/rdv", json={"jours": [9], "poste": ab, "personnes": choix, "tous": True}).json()
    assert e["rendez_vous"][0]["tous"] and not e["rendez_vous"][0]["ok"]


def test_colloque_le_premier_du_mois_ne_bloque_pas():
    """Qui finit le mois d'avant sur son maximum de jours à la suite est dispensé du colloque du 1er."""
    from appli.traduction import Traducteur
    au_bout = {"max_affilee": 3, "avant": {"jours": [{"j": -2}, {"j": -1}, {"j": 0}]}}
    assert Traducteur._deja_au_bout(au_bout, 1) and not Traducteur._deja_au_bout(au_bout, 2)
    assert not Traducteur._deja_au_bout({"max_affilee": 3, "avant": {"jours": [{"j": -3}, {"j": -1}, {"j": 0}]}}, 1)
    assert not Traducteur._deja_au_bout({"max_affilee": 3}, 1)


def test_mode_econome(client, maison):
    """« Le moins d'intérim possible » : plus d'heures permises un mois, et l'avance se rend les mois suivants."""
    from appli.traduction import H
    mid = maison["id"]
    m0 = client.get(f"/api/maisons/{mid}").json()
    e = client.get(f"/api/maisons/{mid}/mois/2027/3").json()
    fixe = next(x for x in e["lignes"] if x["statut"] == "fixe")
    remp = next(x for x in e["lignes"] if x["statut"] == "remplacant")
    assert fixe["maximum"] <= max(fixe["du"], fixe["cible"])                 # équilibre : jamais au-dessus du dû
    m = client.put(f"/api/maisons/{mid}", json={"reglages": {**m0["reglages"], "mode_cout": "econome"}}).json()
    assert m["reglages"]["mode_cout"] == "econome"
    e2 = client.get(f"/api/maisons/{mid}/mois/2027/3").json()
    fixe2 = next(x for x in e2["lignes"] if x["id"] == fixe["id"])
    remp2 = next(x for x in e2["lignes"] if x["id"] == remp["id"])
    assert max(fixe2["du"], fixe2["cible"]) < fixe2["maximum"] <= fixe2["du"] + 40 * H
    assert remp2["maximum"] >= remp["maximum"]
    assert any("éviter l'intérim" in x for x in fixe2["objectif_detail"])
    assert client.get(f"/api/maisons/{mid}/mois/2027/2").status_code == 200
    client.put(f"/api/maisons/{mid}", json={"reglages": m0["reglages"]})


def test_resident_absent(client, maison):
    """Un résident absent : son accompagnement n'est pas à couvrir ces jours-là, les cases déjà posées sont enlevées."""
    mid = maison["id"]
    ab = next(p["id"] for p in maison["postes"] if p["symbole"] == "AB")
    base = f"/api/maisons/{mid}/mois/2027/2"
    e = client.get(base).json()
    if not e["mois"]["a_un_plan"]:
        t = attendre(client, client.post(f"{base}/generer", json={}).json()["travail"])
        assert t["etat"] == "fini", t
        e = client.get(base).json()
    avant = [c for c in e["cases"] if c.get("poste") == ab and 15 <= c["jour"] <= 17]
    r = client.post(f"/api/maisons/{mid}/vacances", json={"poste": ab, "du": "2027-02-15", "au": "2027-02-17"}).json()
    assert r["resident"] and r["jours"] == 3 and "motif" not in str(r).lower()
    assert sum(c["cases"] for c in r["cases_enlevees"]) == len(avant)
    assert any(p.get("poste") == ab and p["du"] == "2027-02-15" and p["au"] == "2027-02-17" for p in r["periodes"])
    e = client.get(base).json()
    assert not [c for c in e["cases"] if c.get("poste") == ab and 15 <= c["jour"] <= 17]
    assert not [x for x in e.get("manques", []) if x.get("poste") == ab and 15 <= x["jour"] <= 17]     # pas d'intérim demandé
    r = client.post(f"/api/maisons/{mid}/vacances", json={"poste": ab, "du": "2027-02-15", "au": "2027-02-17", "retirer": True}).json()
    assert not any(p.get("poste") == ab for p in r["periodes"])


def test_journee_observation(client, maison):
    """Une journée d'observation se voit dans le mois et ne change aucun calcul."""
    base = f"/api/maisons/{maison['id']}/mois/2027/2"
    avant = client.get(base).json()
    e = client.post(f"{base}/observation", json={"jour": 12, "nom": "  Camille ", "heure": "09:00"}).json()
    assert e["observations"] == [{"jour": 12, "nom": "Camille", "heure": "09:00"}]
    assert [l["prevu"] for l in e["lignes"]] == [l["prevu"] for l in avant["lignes"]] and e["fautes"] == avant["fautes"]
    assert client.post(f"{base}/observation", json={"jour": 12, "nom": ""}).status_code == 400
    e = client.delete(f"{base}/observation?jour=12&nom=Camille").json()
    assert e["observations"] == []


def test_absences_et_mail_du_besoin(client, maison):
    """Une absence appliquée donne le mail du besoin (sans motif), et la page Absences compte les jours."""
    mid = maison["id"]
    base = f"/api/maisons/{mid}/mois/2027/2"
    r = client.put(f"/api/maisons/{mid}", json={"reglages": {"destinataires_absence": {"interim": "interim@exemple.ch", "coordinateur": "", "responsable": "resp@exemple.ch"}}})
    assert r.status_code == 200, r.text
    e = client.get(base).json()
    c = next(x for x in e["cases"] if x["jour"] > 20)
    tid = client.post(f"{base}/proposer", json={"genre": "absent", "donnees": {"personne": c["personne"], "jours": [c["jour"]]}}).json()["travail"]
    t = attendre(client, tid)
    assert t["etat"] == "fini", t
    e = client.post(f"{base}/appliquer", json={"travail": tid, "rang": 1}).json()
    mail = e["tipee"]["mail"]
    assert mail["destinataires"] == ["interim@exemple.ch", "resp@exemple.ch"] and mail["manquent"] == ["coordinateur"]
    assert "est absent(e)" in mail["texte"] and "malad" not in mail["texte"].lower()
    v = client.get(f"/api/maisons/{mid}/absences/2027").json()
    assert v["totaux"][1] >= 1 and any(p["id"] == c["personne"] and p["mois"][1] >= 1 for p in v["personnes"])


def test_colloque_resident_ne_bouge_rien(client, maison):
    """Le colloque d'un résident se note sans toucher au planning : y viennent ceux de son équipe qui travaillent ce jour-là."""
    base = f"/api/maisons/{maison['id']}/mois/2027/2"
    ab = next(p["id"] for p in maison["postes"] if p["symbole"] == "AB")
    avant = client.get(base).json()
    e = client.post(f"{base}/colloque_resident", json={"poste": ab, "jour": 24, "heure": "14:00"}).json()
    assert e["cases"] == avant["cases"] and e["fautes"] == avant["fautes"]
    r = next(x for x in e["rendez_vous"] if x.get("leger"))
    la = {c["personne"] for c in e["cases"] if c["jour"] == 24}
    assert r["jour"] == 24 and r["heure"] == "14:00" and set(r["accompagnent"]) == set(r["personnes_ids"]) & la
    e = client.delete(f"{base}/rdv?jour=24&poste={ab}").json()
    assert not [x for x in e["rendez_vous"] if x.get("leger")]


def test_ce_qui_a_change(client, maison):
    """« Ce qui a changé » donne les changements de tous les mois, avec le détail case par case."""
    mid = maison["id"]
    base = f"/api/maisons/{mid}/mois/2027/2"
    e = client.get(base).json()
    c = next(x for x in e["cases"] if x["jour"] > 10)
    r = client.post(f"{base}/case", json={"personne": c["personne"], "jour": c["jour"], "poste": None})
    assert r.status_code == 200, r.text
    liste = client.get(f"/api/maisons/{mid}/changements").json()
    h = liste[0]
    assert h["mois"] == 2 and h["cases"] == 1 and h["detail"][0]["jour"] == c["jour"] and h["detail"][0]["apres"] is None
    assert {x["mois"] for x in liste} >= {2}


def test_rendez_vous_simple(client, maison):
    """Le rendez-vous simple : noté sans toucher au planning ; c'est la personne sur le poste ce jour-là qui accompagne."""
    base = f"/api/maisons/{maison['id']}/mois/2027/2"
    ab = next(p["id"] for p in maison["postes"] if p["symbole"] == "AB")
    avant = client.get(base).json()
    c = next(x for x in avant["cases"] if x.get("poste") == ab)
    e = client.post(f"{base}/colloque_resident", json={"poste": ab, "jour": c["jour"], "heure": "10:30", "sorte": "rdv"}).json()
    assert e["cases"] == avant["cases"]
    r = next(x for x in e["rendez_vous"] if x.get("leger") and x["jour"] == c["jour"])
    assert r["sorte"] == "rdv" and c["personne"] in r["accompagnent"] and r["tient"]
    client.delete(f"{base}/rdv?jour={c['jour']}&poste={ab}")


def test_personne_partie_n_est_plus_planifiee():
    """Après la fin de son contrat, une personne est absente pour le moteur et ses jours ne sont pas à faire."""
    from types import SimpleNamespace
    from appli.traduction import jours_partis
    p = SimpleNamespace(fin_contrat="2027-03-15")
    assert jours_partis(p, 2027, 2) == []
    assert jours_partis(p, 2027, 3) == list(range(16, 32))
    assert jours_partis(p, 2027, 4) == list(range(1, 31))
    assert jours_partis(SimpleNamespace(fin_contrat=None), 2027, 4) == []
    assert jours_partis(SimpleNamespace(fin_contrat="pas une date"), 2027, 4) == []


def test_personne_partie_dans_le_planning(client, maison):
    mid = maison["id"]
    gens = client.get(f"/api/maisons/{mid}").json()["personnes"]
    qui = gens[0]
    envoi = [dict(g, fin_contrat="2027-09-10") if g["id"] == qui["id"] else g for g in gens]
    assert client.put(f"/api/maisons/{mid}/personnes", json=envoi).status_code == 200
    tid = client.post(f"/api/maisons/{mid}/mois/2027/9/generer", json={}).json()["travail"]
    attendre(client, tid)
    e = client.get(f"/api/maisons/{mid}/mois/2027/9").json()
    assert e["mois"]["a_un_plan"]
    assert not [c for c in e["cases"] if c["personne"] == qui["id"] and c["jour"] > 10]
    client.put(f"/api/maisons/{mid}/personnes", json=gens)
