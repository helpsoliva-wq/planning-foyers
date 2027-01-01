# -*- coding: utf-8 -*-
"""
Essais de sécurité : ce qu'un visiteur sans compte, une autre maison ou une personne invitée ne doit JAMAIS pouvoir faire.
Chaque route de l'appli est essayée automatiquement : une route ajoutée plus tard est donc couverte sans y penser.
"""
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool

from appli import base, config
from exemples.maison_inventee import POSTES, equipe

# Les seules portes ouvertes sans être connecté.
PUBLIQUES = {("POST", "/api/compte"), ("POST", "/api/connexion"), ("POST", "/api/connexion/code"),
             ("POST", "/api/deconnexion"), ("GET", "/api/invitations/{jeton_clair}")}
MDP = "un mot de passe long"


@pytest.fixture(scope="module")
def appli():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    moteur = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    base.Base.metadata.create_all(moteur)
    base._fabrique = sessionmaker(bind=moteur, expire_on_commit=False)
    from appli.api import app
    return app


def nouveau(appli, email=None):
    c = TestClient(appli)
    if email:
        r = c.post("/api/compte", json={"email": email, "nom": "Essai", "mot_de_passe": MDP})
        assert r.status_code == 200, r.text
    return c


@pytest.fixture(scope="module")
def maison(appli):
    """Une maison réglée par Alice, avec Inès invitée ; Bob a un compte mais aucun accès à cette maison."""
    alice = nouveau(appli, "alice@exemple.ch")
    m = alice.post("/api/maisons", json={"nom": "Maison d'Alice"}).json()
    m = alice.put(f"/api/maisons/{m['id']}/postes", json=POSTES).json()
    ids = {p["symbole"]: p["id"] for p in m["postes"]}
    alice.put(f"/api/maisons/{m['id']}/personnes", json=equipe(ids)).raise_for_status()
    lien = alice.post(f"/api/maisons/{m['id']}/invitations", json={}).json()["chemin"]
    ines = nouveau(appli, "ines@exemple.ch")
    assert ines.post(f"/api/invitations/{lien.rsplit('/', 1)[1]}/accepter").status_code == 200
    bob = nouveau(appli, "bob@exemple.ch")
    return {"id": m["id"], "alice": alice, "ines": ines, "bob": bob}


def routes_api(appli):
    for r in appli.routes:
        chemin = getattr(r, "path", "")
        if chemin.startswith("/api/"):
            for methode in sorted(getattr(r, "methods", set()) - {"HEAD", "OPTIONS"}):
                yield methode, chemin


def remplir(chemin: str, mid: int) -> str:
    valeurs = {"mid": mid, "an": 2027, "mo": 3, "tid": 1, "hid": 1, "iid": 1, "uid": 1, "jeton": "x" * 20}
    return re.sub(r"\{(\w+)\}", lambda k: str(valeurs.get(k.group(1), 1)), chemin) + "?jour=1&poste=1"


def appeler(client, methode: str, chemin: str):
    """Appelle une route avec un corps vide ; si la route attend une liste, on réessaie avec une liste vide."""
    if methode not in ("POST", "PUT"):
        return client.request(methode, chemin)
    r = client.request(methode, chemin, json={})
    return client.request(methode, chemin, json=[]) if r.status_code == 422 else r


def test_rien_sans_etre_connecte(appli, maison):
    """Toutes les routes, sauf les 5 portes d'entrée, répondent 401 à un visiteur sans compte."""
    visiteur = nouveau(appli)
    essayees = 0
    for methode, chemin in routes_api(appli):
        if (methode, chemin) in PUBLIQUES:
            continue
        r = appeler(visiteur, methode, remplir(chemin, maison["id"]))
        assert r.status_code == 401, f"{methode} {chemin} répond {r.status_code} sans connexion"
        essayees += 1
    assert essayees > 30


def test_une_maison_ne_voit_jamais_une_autre(appli, maison):
    """Bob est connecté, mais n'a pas accès à la maison d'Alice : chaque route de cette maison lui répond 404."""
    essayees = 0
    for methode, chemin in routes_api(appli):
        if "{mid}" not in chemin:
            continue
        r = appeler(maison["bob"], methode, remplir(chemin, maison["id"]))
        assert r.status_code == 404, f"{methode} {chemin} répond {r.status_code} à une autre maison"
        assert "Berger" not in r.text and "Costa" not in r.text
        essayees += 1
    assert essayees > 30
    assert all(x["id"] != maison["id"] for x in maison["bob"].get("/api/moi").json()["maisons"])


def test_un_calcul_d_une_autre_maison_est_invisible(appli, maison):
    tid = maison["alice"].post(f"/api/maisons/{maison['id']}/mois/2027/3/generer", json={}).json()["travail"]
    assert maison["bob"].get(f"/api/travaux/{tid}").status_code in (403, 404)
    maison["alice"].post(f"/api/travaux/{tid}/arreter")


def test_la_personne_invitee_ne_regle_rien(maison):
    mid, ines = maison["id"], maison["ines"]
    assert ines.get(f"/api/maisons/{mid}").status_code == 200                      # elle voit le planning
    for methode, chemin in (("PUT", ""), ("PUT", "/postes"), ("PUT", "/personnes"), ("POST", "/invitations"),
                            ("GET", "/acces"), ("GET", "/journal_acces"), ("DELETE", "/acces/1")):
        r = appeler(ines, methode, f"/api/maisons/{mid}{chemin}")
        assert r.status_code == 403, f"{methode} {chemin} : {r.status_code}"


def test_la_personne_invitee_ne_voit_ni_remarques_ni_soldes(maison):
    mid, ines, alice = maison["id"], maison["ines"], maison["alice"]
    gens = alice.get(f"/api/maisons/{mid}").json()["personnes"]
    envoi = [dict(g, remarques="remarque privee", solde=600) for g in gens]
    assert alice.put(f"/api/maisons/{mid}/personnes", json=envoi).status_code == 200
    for chemin in ("", "/mois/2027/3", "/suivi/2027"):
        assert "remarque privee" in alice.get(f"/api/maisons/{mid}{chemin}").text or chemin == "/suivi/2027"
        r = ines.get(f"/api/maisons/{mid}{chemin}")
        assert r.status_code == 200 and "remarque privee" not in r.text, chemin
    vu = ines.get(f"/api/maisons/{mid}/mois/2027/3").json()
    assert all("solde" not in l and "solde_fin" not in l and l["remarques"] == "" for l in vu["lignes"])
    assert all(p["solde"] == 0 for p in ines.get(f"/api/maisons/{mid}").json()["personnes"])
    assert all(p["solde"] == 0 for p in ines.get(f"/api/maisons/{mid}/suivi/2027").json()["personnes"])
    assert any(l.get("solde") == 600 for l in alice.get(f"/api/maisons/{mid}/mois/2027/3").json()["lignes"])


def test_blocage_apres_cinq_mauvais_mots_de_passe(appli, maison):
    c = nouveau(appli, "carla@exemple.ch")
    c.post("/api/deconnexion")
    for _ in range(config.ESSAIS_MAX):
        r = c.post("/api/connexion", json={"email": "carla@exemple.ch", "mot_de_passe": "pas le bon"})
        assert r.status_code == 400
    r = c.post("/api/connexion", json={"email": "carla@exemple.ch", "mot_de_passe": MDP})     # même le bon est refusé
    assert r.status_code == 429 and "Trop d'essais" in r.json()["detail"]
    # Une adresse inconnue reçoit exactement la même réponse qu'une adresse connue : on ne dit pas si un compte existe.
    a = c.post("/api/connexion", json={"email": "personne@exemple.ch", "mot_de_passe": "x"})
    b = c.post("/api/connexion", json={"email": "alice@exemple.ch", "mot_de_passe": "x"})
    assert (a.status_code, a.json()) == (b.status_code, b.json())


def test_le_journal_des_acces(maison):
    lignes = maison["alice"].get(f"/api/maisons/{maison['id']}/journal_acces").json()
    assert {x["email"] for x in lignes} <= {"alice@exemple.ch", "ines@exemple.ch"}      # jamais les autres comptes
    assert any(x["evenement"] == "compte" for x in lignes)
    assert all(set(x) == {"quand", "email", "evenement"} for x in lignes)


def test_mot_de_passe_jamais_en_clair(appli, maison):
    with base.session() as s:
        for u in s.query(base.Utilisateur).all():
            assert MDP not in u.mot_de_passe and u.mot_de_passe.split("$")[0] in ("scrypt", "pbkdf2")
    assert "mot_de_passe" not in maison["alice"].get("/api/moi").text
    r = nouveau(appli).post("/api/compte", json={"email": "court@exemple.ch", "mot_de_passe": "court"})
    assert r.status_code == 400


def test_cookie_et_en_tetes(appli):
    c = TestClient(appli)
    r = c.post("/api/compte", json={"email": "dora@exemple.ch", "nom": "D", "mot_de_passe": MDP})
    biscuit = r.headers["set-cookie"].lower()
    assert "httponly" in biscuit and "samesite=strict" in biscuit
    r = c.get("/api/moi")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert c.get("/openapi.json").status_code != 200 or "paths" not in c.get("/openapi.json").text


def test_textes_pieges(maison):
    """Du texte piégé dans un champ est rangé comme du texte : rien ne casse, rien n'est exécuté côté serveur."""
    alice, mid = maison["alice"], maison["id"]
    piege = "Robert'); DROP TABLE personnes;-- <script>alert(1)</script>"
    r = alice.post("/api/connexion", json={"email": "' OR 1=1 --", "mot_de_passe": "' OR '1'='1"})
    assert r.status_code == 400
    m = alice.put(f"/api/maisons/{mid}", json={"nom": piege}).json()
    assert m["nom"] == piege[:len(m["nom"])]
    r = alice.get(f"/api/maisons/{mid}")
    assert r.headers["content-type"].startswith("application/json") and len(r.json()["personnes"]) == 12


def test_deconnexion_automatique(appli, monkeypatch):
    c = nouveau(appli, "elio@exemple.ch")
    assert c.get("/api/moi").status_code == 200
    monkeypatch.setattr(config, "INACTIVITE_MINUTES", -1)
    assert c.get("/api/moi").status_code == 401
    monkeypatch.undo()
    assert c.get("/api/moi").status_code == 401                 # la session a bien été détruite


def test_double_connexion_par_appli(appli):
    """Le code de l'appli d'authentification : réglage, connexion en deux temps, un code ne sert qu'une fois."""
    import time
    from appli import securite
    # Vecteur officiel (RFC 6238, SHA-1, secret « 12345678901234567890 ») : à 59 s, le code à 8 chiffres finit par 287082.
    import base64
    secret_rfc = base64.b32encode(b"12345678901234567890").decode()
    assert securite._code_du_pas(secret_rfc, 59 // 30) == "287082"
    c = nouveau(appli, "totp1@exemple.ch")
    assert c.get("/api/moi").json()["double"] is False
    secret = c.post("/api/moi/double/preparer").json()["secret"]
    assert c.post("/api/moi/double/activer", json={"code": "000000"}).status_code == 400
    pas = int(time.time() // 30)
    assert c.post("/api/moi/double/activer", json={"code": securite._code_du_pas(secret, pas - 1)}).status_code == 200
    assert c.get("/api/moi").json()["double"] is True
    c.post("/api/deconnexion")
    r = c.post("/api/connexion", json={"email": "totp1@exemple.ch", "mot_de_passe": MDP}).json()
    assert r == {"code_requis": True, "par": "appli"}
    assert c.get("/api/moi").status_code == 401                                   # le mot de passe seul ne suffit plus
    assert c.post("/api/connexion/code", json={"code": securite._code_du_pas(secret, pas - 1)}).status_code == 400   # déjà servi
    assert c.post("/api/connexion/code", json={"code": securite._code_du_pas(secret, pas)}).status_code == 200
    assert c.get("/api/moi").status_code == 200
    assert c.post("/api/moi/double/retirer", json={"mot_de_passe": "faux"}).status_code == 400
    assert c.post("/api/moi/double/retirer", json={"mot_de_passe": MDP}).status_code == 200


def test_double_connexion_obligatoire(appli, monkeypatch):
    c = nouveau(appli, "totp2@exemple.ch")
    monkeypatch.setattr(config, "DOUBLE_OBLIGATOIRE", True)
    assert c.get("/api/moi").json()["double_obligatoire"] is True
    assert c.post("/api/maisons", json={"nom": "Essai"}).status_code == 403       # rien d'autre avant le réglage
    assert c.post("/api/moi/double/preparer").status_code == 200
