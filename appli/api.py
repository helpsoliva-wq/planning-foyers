# -*- coding: utf-8 -*-
"""
Le serveur de l'appli : les pages web et les routes /api.

Lancer en local : uvicorn appli.api:app --port 8000   (puis ouvrir http://localhost:8000)
"""
from __future__ import annotations

import calendar
import copy
import datetime as dt
import hashlib
import logging
import os
import re
import traceback
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import Body, Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import coller, config, service, travaux
from .anonymat import FuiteDeNom
from .base import Acces, Connexion, Historique, Invitation, JournalAcces, Maison, Mois, Personne, Poste, Travail, Utilisateur, maintenant, session
from .feries import feries_vaud
from .phrases import JOURS_COURTS, MOIS
from .securite import (DUREE_CODE, DUREE_SESSION, code, empreinte, empreinte_code, envoyer_code, jeton, lien_double,
                       pas_du_code, secret_double,
                       verifier_mot_de_passe)
from .traduction import PRIORITES_DEFAUT, REGLAGES_DEFAUT, a_faire_calcule, parts_des_mois, reglages, valeur_jour
from .traduction import feries as feries_du_mois_maison

journal = logging.getLogger("planning.api")


@asynccontextmanager
async def _vie(_: FastAPI):
    travaux.reprendre_au_demarrage()
    yield


app = FastAPI(title="Planning des foyers", docs_url=None, redoc_url=None, openapi_url=None, lifespan=_vie)
INSCRIPTION_OUVERTE = os.environ.get("PF_INSCRIPTION_OUVERTE", "1") == "1"
coller_a_verifier = "Horaire à vérifier"
COULEURS = ["#2563eb", "#059669", "#d97706", "#7c3aed", "#db2777", "#0891b2", "#65a30d", "#dc2626",
            "#4f46e5", "#0d9488", "#ca8a04", "#9333ea"]


EN_TETES = {
    "X-Content-Type-Options": "nosniff",                      # le navigateur ne devine pas le type d'un fichier
    "X-Frame-Options": "DENY",                                # BDM ne s'affiche jamais dans la page d'un autre site
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                "font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"),
}


@app.middleware("http")
async def _en_tetes_de_securite(requete: Request, suite):
    reponse = await suite(requete)
    for k, v in EN_TETES.items():
        reponse.headers.setdefault(k, v)
    if config.COOKIE_SECURISE:                                # en ligne : toujours en connexion chiffrée
        reponse.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if requete.url.path.startswith("/api/"):
        reponse.headers.setdefault("Cache-Control", "no-store")
    return reponse


@app.exception_handler(service.ErreurMetier)
def _erreur_metier(_, e: service.ErreurMetier):
    return JSONResponse({"detail": str(e)}, status_code=400)


@app.exception_handler(FuiteDeNom)
def _fuite(_, e: FuiteDeNom):
    journal.error("Envoi au calcul bloqué : %s", e)
    return JSONResponse({"detail": "Envoi au calcul bloqué : le message contenait autre chose que des numéros."},
                        status_code=500)


@app.exception_handler(Exception)
def _inattendu(requete: Request, e: Exception):
    journal.error("Erreur sur %s %s :\n%s", requete.method, requete.url.path,
                  "".join(traceback.format_exception(type(e), e, e.__traceback__)))
    return JSONResponse({"detail": "Un problème inattendu est arrivé. Réessayez dans un instant."}, status_code=500)


# ---------------------------------------------------------------------------------------- sessions
def db():
    with session() as s:
        yield s


# Ce qu'on peut faire avant d'avoir réglé sa double connexion, quand elle est obligatoire.
SANS_DOUBLE = ("/api/moi", "/api/deconnexion")


def utilisateur(requete: Request, pf_session: Optional[str] = Cookie(default=None), s: Session = Depends(db)) -> Utilisateur:
    if not pf_session:
        raise HTTPException(401, "Connectez-vous.")
    c = s.scalar(select(Connexion).where(Connexion.jeton == _empreinte_lien(pf_session)))
    if not c or not c.confirmee or c.expire_le < maintenant():
        raise HTTPException(401, "Connectez-vous.")
    u = s.get(Utilisateur, c.utilisateur_id)
    if not u:
        raise HTTPException(401, "Connectez-vous.")
    # Déconnexion automatique après un long moment sans rien faire.
    ici = maintenant()
    if c.vue_le and ici - c.vue_le > dt.timedelta(minutes=config.INACTIVITE_MINUTES):
        s.delete(c)
        noter_acces(s, u.email, "inactif")
        s.commit()
        raise HTTPException(401, "Vous avez été déconnecté après un long moment sans activité.")
    if not c.vue_le or ici - c.vue_le > dt.timedelta(minutes=1):
        c.vue_le = ici
        s.commit()
    if config.DOUBLE_OBLIGATOIRE and not u.double_secret and not requete.url.path.startswith(SANS_DOUBLE):
        raise HTTPException(403, "Réglez d'abord votre double connexion.")
    return u


def noter_acces(s: Session, email: str, evenement: str, requete: Optional[Request] = None):
    adresse = requete.client.host if requete is not None and requete.client else ""
    s.add(JournalAcces(email=email[:200], evenement=evenement, adresse=adresse[:60]))


def bloque(s: Session, email: str) -> bool:
    """Trop de mauvais mots de passe pour cette adresse dans les dernières minutes (depuis la dernière réussite)."""
    depuis = maintenant() - dt.timedelta(minutes=config.BLOCAGE_MINUTES)
    lignes = s.scalars(select(JournalAcces).where(JournalAcces.email == email, JournalAcces.quand >= depuis,
                                                  JournalAcces.evenement.in_(("refus", "connexion")))
                       .order_by(JournalAcces.id.desc()).limit(config.ESSAIS_MAX)).all()
    refus = 0
    for x in lignes:
        if x.evenement != "refus":
            break
        refus += 1
    return refus >= config.ESSAIS_MAX


REGLER_REFUSE = "Seule la personne qui a réglé cette maison peut changer ça."


def peut_regler(s: Session, u: Utilisateur, maison_id: int) -> bool:
    a = s.scalar(select(Acces).where(Acces.utilisateur_id == u.id, Acces.maison_id == maison_id))
    return bool(a) and a.role != "invite"


def maison_de(s: Session, u: Utilisateur, maison_id: int, regler: bool = False) -> Maison:
    """`regler` : pour changer les réglages (maison, postes, équipe, accès). Une personne invitée fait le planning seulement."""
    a = s.scalar(select(Acces).where(Acces.utilisateur_id == u.id, Acces.maison_id == maison_id))
    if not a:
        raise HTTPException(404, "Maison introuvable.")
    if regler and a.role == "invite":
        raise HTTPException(403, REGLER_REFUSE)
    service.INVITE.set(a.role == "invite")
    return s.get(Maison, maison_id)


def _cookie(reponse: Response, valeur: str, duree: dt.timedelta):
    reponse.set_cookie("pf_session", valeur, max_age=int(duree.total_seconds()), httponly=True,
                       samesite="strict", secure=config.COOKIE_SECURISE)


def _ouvrir(s: Session, u: Utilisateur, reponse: Response) -> dict:
    j = jeton()
    if u.double_secret:                 # le code de l'appli d'authentification
        s.add(Connexion(utilisateur_id=u.id, jeton=_empreinte_lien(j), code="appli", confirmee=False, expire_le=maintenant() + DUREE_CODE))
        s.commit()
        _cookie(reponse, j, DUREE_CODE)
        return {"code_requis": True, "par": "appli"}
    if config.CODE_PAR_EMAIL:
        c = code()
        s.add(Connexion(utilisateur_id=u.id, jeton=_empreinte_lien(j), code=empreinte_code(c), confirmee=False,
                        expire_le=maintenant() + DUREE_CODE))
        s.commit()
        envoyer_code(u.email, c)
        _cookie(reponse, j, DUREE_CODE)
        return {"code_requis": True, "par": "email"}
    s.add(Connexion(utilisateur_id=u.id, jeton=_empreinte_lien(j), confirmee=True, expire_le=maintenant() + DUREE_SESSION))
    s.commit()
    _cookie(reponse, j, DUREE_SESSION)
    return {"code_requis": False}


@app.post("/api/compte")
def creer_compte(reponse: Response, requete: Request, d: dict = Body(...), s: Session = Depends(db)):
    if not INSCRIPTION_OUVERTE and _invitation(s, d.get("invitation")) is None:
        raise HTTPException(403, "Les comptes sont ouverts par l'administrateur.")
    email = (d.get("email") or "").strip().lower()
    mdp = d.get("mot_de_passe") or ""
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise service.ErreurMetier("Cette adresse e-mail n'est pas valable.")
    if len(mdp) < 10:
        raise service.ErreurMetier("Le mot de passe doit avoir au moins 10 caractères.")
    if s.scalar(select(Utilisateur).where(Utilisateur.email == email)):
        raise service.ErreurMetier("Un compte existe déjà avec cette adresse.")
    premier = s.scalar(select(Utilisateur).limit(1)) is None
    u = Utilisateur(email=email, nom=(d.get("nom") or "").strip(), mot_de_passe=empreinte(mdp), administrateur=premier)
    s.add(u)
    noter_acces(s, email, "compte", requete)
    s.commit()
    return _ouvrir(s, u, reponse)


@app.post("/api/connexion")
def connexion(reponse: Response, requete: Request, d: dict = Body(...), s: Session = Depends(db)):
    email = (d.get("email") or "").strip().lower()[:200]
    # Le blocage vaut pour toute adresse, connue ou non : on ne dit jamais si un compte existe.
    if bloque(s, email):
        noter_acces(s, email, "bloque", requete)
        s.commit()
        raise HTTPException(429, f"Trop d'essais. Par sécurité, attendez {config.BLOCAGE_MINUTES} minutes avant de réessayer.")
    u = s.scalar(select(Utilisateur).where(Utilisateur.email == email))
    if not u or not verifier_mot_de_passe(d.get("mot_de_passe") or "", u.mot_de_passe):
        noter_acces(s, email, "refus", requete)
        s.commit()
        raise service.ErreurMetier("Adresse ou mot de passe incorrect.")
    noter_acces(s, email, "connexion", requete)
    return _ouvrir(s, u, reponse)


@app.post("/api/connexion/code")
def connexion_code(reponse: Response, d: dict = Body(...), pf_session: Optional[str] = Cookie(default=None),
                   s: Session = Depends(db)):
    c = s.scalar(select(Connexion).where(Connexion.jeton == _empreinte_lien(pf_session or "")))
    if not c or c.confirmee or c.expire_le < maintenant() or c.essais >= 5:
        raise service.ErreurMetier("Ce code a expiré. Reconnectez-vous.")
    c.essais += 1
    if c.code == "appli":
        u = s.get(Utilisateur, c.utilisateur_id)
        pas = pas_du_code(u.double_secret or "", d.get("code") or "") if u else None
        if pas is None or (u.double_pas is not None and pas <= u.double_pas):
            s.commit()
            raise service.ErreurMetier("Code incorrect.")
        u.double_pas = pas
    elif empreinte_code((d.get("code") or "").strip()) != c.code:
        s.commit()
        raise service.ErreurMetier("Code incorrect.")
    c.confirmee, c.code, c.expire_le = True, "", maintenant() + DUREE_SESSION
    s.commit()
    _cookie(reponse, pf_session, DUREE_SESSION)
    return {"ok": True}


@app.post("/api/deconnexion")
def deconnexion(reponse: Response, pf_session: Optional[str] = Cookie(default=None), s: Session = Depends(db)):
    c = s.scalar(select(Connexion).where(Connexion.jeton == _empreinte_lien(pf_session or "")))
    if c:
        u = s.get(Utilisateur, c.utilisateur_id)
        if u:
            noter_acces(s, u.email, "deconnexion")
        s.delete(c)
        s.commit()
    reponse.delete_cookie("pf_session")
    return {"ok": True}


@app.get("/api/maisons/{mid}/journal_acces")
def journal_acces(mid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """Les dernières connexions des personnes qui ont accès à cette maison (pour la personne qui la règle)."""
    maison_de(s, u, mid, regler=True)
    emails = [a.utilisateur.email for a in s.scalars(select(Acces).where(Acces.maison_id == mid)).all()]
    lignes = s.scalars(select(JournalAcces).where(JournalAcces.email.in_(emails))
                       .order_by(JournalAcces.id.desc()).limit(60)).all()
    return [{"quand": x.quand.isoformat() + "Z", "email": x.email, "evenement": x.evenement} for x in lignes]


@app.get("/api/moi")
def moi(u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    maisons = [{"id": a.maison.id, "nom": a.maison.nom, "questionnaire_etape": a.maison.questionnaire_etape,
                "peut_regler": a.role != "invite"}
               for a in s.scalars(select(Acces).where(Acces.utilisateur_id == u.id)).all()]
    return {"email": u.email, "nom": u.nom, "maisons": maisons, "inscription_ouverte": INSCRIPTION_OUVERTE,
            "double": bool(u.double_secret), "double_obligatoire": config.DOUBLE_OBLIGATOIRE}


@app.post("/api/moi/double/preparer")
def double_preparer(u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """Donne le secret à entrer dans l'appli d'authentification. Rien n'est activé avant le premier bon code."""
    if u.double_secret:
        raise service.ErreurMetier("La double connexion est déjà activée.")
    if not u.double_attente:            # demandé deux fois : la même clé, pour que l'écran et la base soient d'accord
        u.double_attente = secret_double()
        s.commit()
    return {"secret": u.double_attente, "lien": lien_double(u.double_attente, u.email)}


@app.post("/api/moi/double/activer")
def double_activer(d: dict = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    pas = pas_du_code(u.double_attente or "", d.get("code") or "")
    if pas is None:
        raise service.ErreurMetier("Code incorrect. Regardez le code à 6 chiffres affiché maintenant dans votre appli.")
    u.double_secret, u.double_attente, u.double_pas = u.double_attente, None, pas
    noter_acces(s, u.email, "double_on")
    s.commit()
    return {"ok": True}


@app.post("/api/moi/double/retirer")
def double_retirer(d: dict = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    if config.DOUBLE_OBLIGATOIRE:
        raise service.ErreurMetier("La double connexion est obligatoire ici.")
    if not verifier_mot_de_passe(d.get("mot_de_passe") or "", u.mot_de_passe):
        raise service.ErreurMetier("Mot de passe incorrect.")
    u.double_secret, u.double_attente, u.double_pas = None, None, None
    noter_acces(s, u.email, "double_off")
    s.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------------------- maison
def vue_maison(m: Maison, regler: bool = True) -> dict:
    an = int(m.premier_mois[:4]) if m.premier_mois else dt.date.today().year
    je = None
    try:
        je = dt.date.fromisoformat(m.jour_employeur) if m.jour_employeur else None
    except ValueError:
        pass
    fer = []
    for y in (an, an + 1):
        fer += [{"date": d.isoformat(), "nom": n} for d, n in feries_vaud(y, je).items()]
    return {
        "id": m.id, "nom": m.nom, "canton": m.canton, "semaine_minutes": m.semaine_minutes,
        "valeur_jour": valeur_jour(m), "jour_employeur": m.jour_employeur, "premier_mois": m.premier_mois,
        "espace_equipe": m.espace_equipe, "questionnaire_etape": m.questionnaire_etape, "peut_regler": regler,
        "reglages": reglages(m), "reglages_defaut": REGLAGES_DEFAUT,
        "priorites": m.priorites or PRIORITES_DEFAUT, "feries": fer,
        "postes": [vue_poste(p) for p in m.postes if p.actif],
        "personnes": [vue_personne(p) for p in m.personnes if p.actif],
    }


def vue_poste(p: Poste) -> dict:
    return {"id": p.id, "symbole": p.symbole, "description": p.description, "debut": p.debut, "fin": p.fin,
            "pause": p.pause, "compte": p.compte, "type": p.type, "besoin": p.besoin, "besoin_ferie": p.besoin_ferie,
            "interim": p.interim, "couleur": p.couleur, "remplace": p.remplace}


def vue_personne(p: Personne) -> dict:
    if service.INVITE.get():        # une personne invitée fait le planning : ni soldes, ni remarques, ni souhaits
        return {"id": p.id, "prenom": p.prenom, "nom": p.nom, "statut": p.statut, "taux": p.taux,
                "volume_mois": p.volume_mois, "postes": p.postes, "referent": p.referent, "solde": 0,
                "heures_annee": 0, "heures_annee_au": "", "fin_contrat": p.fin_contrat,
                "jours_impossibles": p.jours_impossibles, "preferences": {}, "remarques": ""}
    return {"id": p.id, "prenom": p.prenom, "nom": p.nom, "statut": p.statut, "taux": p.taux,
            "volume_mois": p.volume_mois, "postes": p.postes, "referent": p.referent, "solde": p.solde,
            "heures_annee": p.heures_annee, "heures_annee_au": p.heures_annee_au, "fin_contrat": p.fin_contrat,
            "jours_impossibles": p.jours_impossibles, "preferences": p.preferences, "remarques": p.remarques}


@app.post("/api/maisons")
def creer_maison(d: dict = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    nom = (d.get("nom") or "").strip()
    if not nom:
        raise service.ErreurMetier("Donnez un nom à la maison.")
    aujourd_hui = dt.date.today()
    an, mo = (aujourd_hui.year, aujourd_hui.month + 1) if aujourd_hui.month < 12 else (aujourd_hui.year + 1, 1)
    m = Maison(nom=nom, premier_mois=f"{an}-{mo:02d}", reglages={}, priorites=list(PRIORITES_DEFAUT),
               jour_employeur=None, questionnaire_etape=0)      # 0 = le choix du départ (créer / j'ai déjà mon planning)
    s.add(m)
    s.flush()
    s.add(Acces(utilisateur_id=u.id, maison_id=m.id, role="planifie"))
    s.commit()
    return vue_maison(m)


@app.get("/api/maisons/{mid}")
def lire_maison(mid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    return vue_maison(maison_de(s, u, mid), peut_regler(s, u, mid))


@app.put("/api/maisons/{mid}")
def changer_maison(mid: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid, regler=True)
    for k in ("nom", "semaine_minutes", "jour_employeur", "premier_mois", "espace_equipe", "questionnaire_etape"):
        if k in d:
            setattr(m, k, d[k])
    colloque = None
    if "reglages" in d:
        r = {k: v for k, v in d["reglages"].items() if k in REGLAGES_DEFAUT}
        avant = set(reglages(m)["colloque"].get("sans_dates") or [])
        m.reglages = {**(m.reglages or {}), **r}
        apres = set(reglages(m)["colloque"].get("sans_dates") or [])
        if avant != apres and reglages(m)["colloque"].get("actif"):
            s.flush()
            colloque = service.suivre_colloque(s, m, u.email, apres - avant, avant - apres)
    if "priorites" in d:
        if sorted(d["priorites"]) != sorted(PRIORITES_DEFAUT):
            raise service.ErreurMetier("Ordre des priorités incomplet.")
        m.priorites = d["priorites"]
    s.commit()
    return {**vue_maison(m), **({"colloque_suivi": colloque} if colloque else {})}


def _entier(v, defaut=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return defaut


@app.put("/api/maisons/{mid}/postes")
def changer_postes(mid: int, d: list[dict] = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid, regler=True)
    existants = {p.id: p for p in m.postes}
    gardes = set()
    symboles = set()
    for i, x in enumerate(d):
        sym = (x.get("symbole") or "").strip()
        if not sym:
            raise service.ErreurMetier(f"Le poste n° {i + 1} n'a pas de symbole.")
        if sym.lower() in symboles:
            raise service.ErreurMetier(f"Le symbole « {sym} » est utilisé deux fois.")
        symboles.add(sym.lower())
        debut, fin = _entier(x.get("debut")), _entier(x.get("fin"))
        if fin <= debut:
            fin += 1440                       # finit le lendemain
        besoin = [max(0, _entier(v)) for v in (x.get("besoin") or [1] * 7)][:7]
        if len(besoin) < 7:
            besoin += [0] * (7 - len(besoin))
        p = existants.get(x.get("id")) or Poste(maison_id=m.id)
        p.ordre, p.symbole, p.description = i, sym, (x.get("description") or "").strip()
        p.debut, p.fin, p.pause = debut, fin, max(0, _entier(x.get("pause")))
        if p.fin - p.debut - p.pause <= 0:
            raise service.ErreurMetier(f"Le poste {sym} ne compte aucune heure : vérifiez l'horaire et la pause.")
        p.type = x.get("type") if x.get("type") in ("accompagnement", "court", "nuit") else "accompagnement"
        p.besoin = besoin
        p.besoin_ferie = None if x.get("besoin_ferie") in (None, "") else max(0, _entier(x.get("besoin_ferie")))
        p.interim = x.get("interim") if x.get("interim") in ("permis", "jamais", "vide_permis") else "permis"
        p.couleur = x.get("couleur") or COULEURS[i % len(COULEURS)]
        p.remplace = x.get("remplace") if isinstance(x.get("remplace"), bool) else None     # vide = selon le type
        p.actif = True
        if p.id is None:
            s.add(p)
            s.flush()
        gardes.add(p.id)
    for pid, p in existants.items():
        if pid not in gardes:
            p.actif = False
    s.commit()
    s.refresh(m)
    return vue_maison(m)


@app.put("/api/maisons/{mid}/personnes")
def changer_personnes(mid: int, d: list[dict] = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid, regler=True)
    existants = {p.id: p for p in m.personnes}
    postes_ok = {p.id for p in m.postes if p.actif}
    gardes = set()
    for i, x in enumerate(d):
        prenom, nom = (x.get("prenom") or "").strip(), (x.get("nom") or "").strip()
        if not prenom and not nom:
            continue
        p = existants.get(x.get("id")) or Personne(maison_id=m.id)
        p.ordre, p.prenom, p.nom = i, prenom, nom
        p.statut = "remplacant" if x.get("statut") == "remplacant" else "fixe"
        p.taux = min(100, max(1, _entier(x.get("taux"), 100)))
        p.volume_mois = max(0, _entier(x.get("volume_mois"), 155 * 60))
        p.postes = [v for v in (x.get("postes") or []) if v in postes_ok]
        p.referent = [v for v in (x.get("referent") or []) if v in postes_ok]
        p.solde = _entier(x.get("solde"))
        p.heures_annee = max(0, _entier(x.get("heures_annee")))
        p.heures_annee_au = x.get("heures_annee_au") or ""
        p.fin_contrat = x.get("fin_contrat") or None
        p.jours_impossibles = sorted({_entier(v) for v in (x.get("jours_impossibles") or []) if 0 <= _entier(v) <= 6})
        p.preferences = x.get("preferences") or {}
        p.remarques = (x.get("remarques") or "").strip()
        p.actif = True
        if p.id is None:
            s.add(p)
            s.flush()
        gardes.add(p.id)
    for pid, p in existants.items():
        if pid not in gardes:
            p.actif = False
    s.commit()
    s.refresh(m)
    return vue_maison(m)


# ---------------------------------------------------------------------------------------- accueil
@app.get("/api/maisons/{mid}/accueil")
def accueil(mid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    tous = s.scalars(select(Mois).where(Mois.maison_id == m.id).order_by(Mois.annee, Mois.mois)).all()
    aujourd_hui = dt.date.today()
    courant = next((x for x in tous if (x.annee, x.mois) == (aujourd_hui.year, aujourd_hui.month)), None)
    a_venir = [x for x in tous if (x.annee, x.mois) > (aujourd_hui.year, aujourd_hui.month)]
    cible = courant or (a_venir[0] if a_venir else (tous[-1] if tous else None))
    resume = None
    if cible and cible.plan and m.postes and m.personnes:
        e = service.etat(s, m, cible)
        resume = {"annee": cible.annee, "mois": cible.mois, "nom": e["mois"]["nom"], "etat": cible.etat,
                  "fautes": len(e["fautes"]), "interim": sum(x["nombre"] for x in e["manques"]),
                  "alertes": e["alertes"][:8], "date_limite": e["mois"]["date_limite"]}
    mois_liste = [{"annee": x.annee, "mois": x.mois, "nom": f"{MOIS[x.mois - 1]} {x.annee}", "etat": x.etat,
                   "a_un_plan": x.plan is not None} for x in tous]
    an, mo = (int(m.premier_mois[:4]), int(m.premier_mois[5:7])) if m.premier_mois else (aujourd_hui.year, aujourd_hui.month)
    return {"resume": resume, "mois": mois_liste, "premier_mois": {"annee": an, "mois": mo},
            "equipe": len([p for p in m.personnes if p.actif]), "postes": len([p for p in m.postes if p.actif])}


# ---------------------------------------------------------------------------------------- accès et invitations
DUREE_INVITATION = dt.timedelta(days=14)


def _empreinte_lien(jeton_clair: str) -> str:
    return hashlib.sha256(jeton_clair.encode()).hexdigest()       # le jeton est long et tiré au hasard : pas besoin de sel


def _invitation(s: Session, jeton_clair) -> Optional[Invitation]:
    """L'invitation encore valable pour ce jeton, sinon rien."""
    if not jeton_clair or not isinstance(jeton_clair, str):
        return None
    i = s.scalar(select(Invitation).where(Invitation.jeton == _empreinte_lien(jeton_clair)))
    if i is None or i.utilisee_par is not None or i.expire_le < maintenant():
        return None
    return i


def vue_acces(s: Session, m: Maison, u: Utilisateur) -> dict:
    acces = s.scalars(select(Acces).where(Acces.maison_id == m.id)).all()
    attente = [i for i in s.scalars(select(Invitation).where(Invitation.maison_id == m.id)).all()
               if i.utilisee_par is None and i.expire_le >= maintenant()]
    return {"personnes": [{"id": a.utilisateur.id, "nom": a.utilisateur.nom or a.utilisateur.email,
                           "email": a.utilisateur.email, "peut_regler": a.role != "invite",
                           "moi": a.utilisateur.id == u.id} for a in acces],
            "invitations": [{"id": i.id, "expire_le": i.expire_le.date().isoformat()} for i in attente]}


@app.get("/api/maisons/{mid}/acces")
def lire_acces(mid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    return vue_acces(s, maison_de(s, u, mid, regler=True), u)


@app.post("/api/maisons/{mid}/invitations")
def creer_invitation(mid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """Crée un lien pour la personne qui fera le planning. Le lien n'est montré qu'ici, une seule fois."""
    m = maison_de(s, u, mid, regler=True)
    clair = jeton()
    s.add(Invitation(maison_id=m.id, jeton=_empreinte_lien(clair), cree_par=u.id, expire_le=maintenant() + DUREE_INVITATION))
    s.commit()
    return {**vue_acces(s, m, u), "chemin": f"/invitation/{clair}"}


@app.delete("/api/maisons/{mid}/invitations/{iid}")
def retirer_invitation(mid: int, iid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid, regler=True)
    i = s.get(Invitation, iid)
    if i and i.maison_id == m.id:
        s.delete(i)
        s.commit()
    return vue_acces(s, m, u)


@app.delete("/api/maisons/{mid}/acces/{uid}")
def retirer_acces(mid: int, uid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid, regler=True)
    a = s.scalar(select(Acces).where(Acces.maison_id == m.id, Acces.utilisateur_id == uid))
    if a and a.role == "invite":                 # on ne retire jamais la personne qui a réglé la maison
        s.delete(a)
        s.commit()
    return vue_acces(s, m, u)


@app.get("/api/invitations/{jeton_clair}")
def lire_invitation(jeton_clair: str, s: Session = Depends(db)):
    i = _invitation(s, jeton_clair)
    if i is None:
        raise HTTPException(404, "Ce lien n'est plus valable. Demandez-en un nouveau.")
    return {"maison": s.get(Maison, i.maison_id).nom}


@app.post("/api/invitations/{jeton_clair}/accepter")
def accepter_invitation(jeton_clair: str, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    i = _invitation(s, jeton_clair)
    if i is None:
        raise HTTPException(404, "Ce lien n'est plus valable. Demandez-en un nouveau.")
    if not s.scalar(select(Acces).where(Acces.utilisateur_id == u.id, Acces.maison_id == i.maison_id)):
        s.add(Acces(utilisateur_id=u.id, maison_id=i.maison_id, role="invite"))
        i.utilisee_par = u.id                    # le lien a servi : il ne marche plus pour quelqu'un d'autre
    s.commit()
    return {"maison": i.maison_id}


# ---------------------------------------------------------------------------------------- mois
def mois_de(s: Session, m: Maison, annee: int, mois: int, creer: bool = True) -> Mois:
    if not (1 <= mois <= 12 and 2000 <= annee <= 2100):
        raise HTTPException(404)
    x = s.scalar(select(Mois).where(Mois.maison_id == m.id, Mois.annee == annee, Mois.mois == mois))
    if x is None:
        if not creer:
            raise HTTPException(404)
        x = Mois(maison_id=m.id, annee=annee, mois=mois, saisies={}, exceptions=[], verrous=[], infos={})
        s.add(x)
        s.commit()
    return x


@app.get("/api/maisons/{mid}/mois/{an}/{mo}")
def lire_mois(mid: int, an: int, mo: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    return service.etat(s, m, mois_de(s, m, an, mo))


@app.put("/api/maisons/{mid}/mois/{an}/{mo}/saisies")
def changer_saisies(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
                    s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    nd = calendar.monthrange(an, mo)[1]
    avant = service.instantane(x)
    if "a_faire_100" in d:
        x.a_faire_100 = None if d["a_faire_100"] in (None, "") else max(0, _entier(d["a_faire_100"]))
    if "saisies" in d:
        ids = {p.id for p in m.personnes}
        nouv = copy.deepcopy(x.saisies or {})
        for pid, v in d["saisies"].items():
            if _entier(pid) not in ids:
                continue
            cur = dict(nouv.get(str(pid), {}))
            for k in ("vacances", "absences"):
                if k in v:
                    cur[k] = sorted({_entier(j) for j in v[k] if 1 <= _entier(j) <= nd})
            if "requis" in v:
                cur["requis"] = [{"jour": _entier(r["jour"]), "postes": [_entier(p) for p in r.get("postes", [])],
                                  **({"rdv": True} if r.get("rdv") else {})}
                                 for r in v["requis"] if 1 <= _entier(r.get("jour")) <= nd]
            for k in ("solde", "heures_annee"):
                if k in v:
                    cur[k] = None if v[k] in (None, "") else _entier(v[k])
                    if cur[k] is None:
                        cur.pop(k)
            nouv[str(pid)] = cur
        x.saisies = nouv
    service.noter(s, x, u.email, "Saisies du mois mises à jour", avant)
    s.commit()
    return service.etat(s, m, x)


def _travail(t: Travail) -> dict:
    ecoule = (maintenant() - t.cree_le).total_seconds()
    return {"id": t.id, "genre": t.genre, "etat": t.etat, "resultat": t.resultat, "erreur": t.erreur,
            "duree_prevue": t.duree_prevue, "ecoule": round(ecoule, 1)}


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/generer")
def generer(mid: int, an: int, mo: int, d: dict = Body(default={}), u: Utilisateur = Depends(utilisateur),
            s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    t = service.traducteur(s, m, x)
    if not t.postes or not t.personnes:
        raise service.ErreurMetier("Il faut au moins un poste et une personne pour générer le planning.")
    duree = service.duree_calcul(t, x)
    garder = bool(d.get("garder_verrous", True))
    email = u.email

    def faire(s2: Session):
        m2, x2 = s2.get(Maison, mid), s2.get(Mois, x.id)
        return service.generer(s2, m2, x2, email, garder)

    return {"travail": travaux.lancer(m.id, x.id, "generer", duree, faire)}


@app.get("/api/travaux/{tid}")
def lire_travail(tid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    t = s.get(Travail, tid)
    if not t:
        raise HTTPException(404)
    maison_de(s, u, t.maison_id)
    if travaux.trop_long(t, (maintenant() - t.cree_le).total_seconds()):
        travaux.arreter(s, t, travaux.TROP_LONG)
    return _travail(t)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/generer_suite")
def generer_suite(mid: int, an: int, mo: int, d: dict = Body(default={}), u: Utilisateur = Depends(utilisateur),
                  s: Session = Depends(db)):
    """
    Plusieurs mois d'un coup, l'un après l'autre (chaque mois part de la fin du précédent).
    Un mois qui a déjà un planning est gardé tel quel. Chaque mois fini est enregistré tout de suite :
    si on arrête, ou si un mois bloque, les mois déjà faits restent.
    """
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    t = service.traducteur(s, m, x)
    if not t.postes or not t.personnes:
        raise service.ErreurMetier("Il faut au moins un poste et une personne pour générer le planning.")
    nombre = min(12, max(1, _entier(d.get("nombre"), 3)))        # jusqu'à une année entière
    liste = [((an * 12 + mo - 1 + k) // 12, (an * 12 + mo - 1 + k) % 12 + 1) for k in range(nombre)]
    email = u.email

    def faire(s2: Session, tid: int):
        m2 = s2.get(Maison, mid)
        faits, gardes = [], []
        for k, (a, b) in enumerate(liste):
            if not travaux.en_cours(tid):
                break
            x2 = mois_de(s2, m2, a, b)
            nom = f"{MOIS[b - 1]} {a}"
            if (x2.plan or {}).get("cases"):
                gardes.append(nom)
                continue
            travaux.avancer(tid, {"en_cours": nom, "rang": k + 1, "nombre": nombre})
            r = service.generer(s2, m2, x2, email, True)
            if r.get("statut") != "OK":
                s2.rollback()
                return {"statut": r.get("statut"), "blocages": r.get("blocages", []), "bloque": nom,
                        "faits": faits, "gardes": gardes}
            s2.commit()
            faits.append(nom)
        return {"statut": "OK", "faits": faits, "gardes": gardes}

    return {"travail": travaux.lancer(m.id, x.id, "generer_suite", service.duree_calcul(t) * nombre * (2 if t.r.get("mode_cout") == "econome" else 1), faire, avec_numero=True)}


@app.post("/api/travaux/{tid}/arreter")
def arreter_travail(tid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    t = s.get(Travail, tid)
    if not t:
        raise HTTPException(404)
    maison_de(s, u, t.maison_id)
    travaux.arreter(s, t)
    return _travail(t)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/case")
def poser_case(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
               s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    service.changer_case(s, m, x, u.email, _entier(d["personne"]), _entier(d["jour"]),
                         None if d.get("poste") in (None, "") else _entier(d["poste"]),
                         d.get("debut"), d.get("fin"), d.get("pause"), d.get("verrouiller"))
    s.commit()
    return service.etat(s, m, x)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/essayer")
def essayer(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
            s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    return service.essayer_case(s, m, x, _entier(d["personne"]), _entier(d["jour"]),
                                None if d.get("poste") in (None, "") else _entier(d["poste"]))


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/echange")
def echange(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
            s: Session = Depends(db)):
    """Deux personnes échangent leurs cases (le même jour ou deux jours différents)."""
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    pa, pb_ = _entier(d["a"]["personne"]), _entier(d["b"]["personne"])
    jours = {_entier(d["a"]["jour"]), _entier(d["b"]["jour"])}
    if pa == pb_:
        raise service.ErreurMetier("Choisissez deux personnes différentes.")
    avant = service.instantane(x)
    avant_plan = copy.deepcopy(x.plan or {"cases": []})
    plan = copy.deepcopy(x.plan or {"cases": [], "manques": []})
    nouvelles = []
    for c in plan["cases"]:
        if c["jour"] in jours and c["personne"] in (pa, pb_):
            nouvelles.append({**c, "personne": pb_ if c["personne"] == pa else pa})
        else:
            nouvelles.append(c)
    plan["cases"] = sorted(nouvelles, key=lambda c: (c["jour"], c["personne"]))
    t = service.traducteur(s, m, x)
    plan["manques"] = t.manques_calcules(plan)
    x.plan = plan
    x.verrous = [v for v in (x.verrous or []) if not (v["jour"] in jours and v["personne"] in (pa, pb_))]
    if x.etat == "valide":
        x.etat, x.valide_le = "brouillon", None
    noms = {p.id: p.nom_complet for p in m.personnes}
    service.noter(s, x, u.email, f"Échange : {noms.get(pa)} et {noms.get(pb_)}, jour(s) {', '.join(map(str, sorted(jours)))}", avant)
    s.commit()
    e = service.etat(s, m, x)
    e["tipee"] = service.liste_tipee(s, m, x, avant_plan, x.plan)
    return e


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/verrous")
def verrous(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
            s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    service.verrouiller(x, d.get("cles", []), bool(d.get("valeur", True)))
    s.commit()
    return {"verrous": x.verrous}


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/vider")
def vider(mid: int, an: int, mo: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """Commence un planning vide, à remplir à la main (« J'ai déjà mon planning »)."""
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    avant = service.instantane(x)
    x.plan, x.verrous, x.etat, x.valide_le = {"cases": [], "manques": []}, [], "brouillon", None
    x.infos = {**(x.infos or {}), "origine": "saisi"}
    service.noter(s, x, u.email, "Planning vidé pour une saisie à la main", avant)
    s.commit()
    return service.etat(s, m, x)


@app.post("/api/maisons/{mid}/coller")
def coller_planning(mid: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """« J'ai déjà mon planning » : lit la grille collée. Avec `essai`, rend seulement ce qui a été compris ;
    sinon crée les postes et les personnes qui manquent, puis pose les cases du mois."""
    m = maison_de(s, u, mid, regler=True)
    an, mo = _entier(d.get("annee")), _entier(d.get("mois"))
    if not (1 <= mo <= 12 and 2000 <= an <= 2100):
        raise service.ErreurMetier("Choisissez le mois de ce planning.")
    try:
        lu = coller.lire(str(d.get("texte") or ""), an, mo)
    except coller.CollageIllisible as e:
        raise service.ErreurMetier(str(e))
    genres = {str(k).lower(): v for k, v in (d.get("symboles") or {}).items() if v in ("poste", "vacances", "absence", "ignore")}
    for sy in lu["symboles"]:
        sy["genre"] = genres.get(sy["symbole"].lower(), sy["genre"])
    choix_lignes = d.get("lignes") or {}
    for i, x in enumerate(lu["lignes"]):
        if choix_lignes.get(str(i)) in ("personne", "interim", "ignore"):
            x["genre"] = choix_lignes[str(i)]
    postes_connus = {p.symbole.lower(): p for p in m.postes if p.actif}
    connues = {}
    for p in m.personnes:
        if p.actif:
            connues[coller.sans_accent(p.nom_complet)] = p
            connues[coller.sans_accent(f"{p.nom} {p.prenom}")] = p
    if d.get("essai", True):
        return {"lignes": [{"nom": x["nom"], "taux": x["taux"], "genre": x["genre"], "cases": len(x["jours"]),
                            "connue": coller.sans_accent(x["nom"]) in connues} for x in lu["lignes"]],
                "symboles": [{**sy, "connu": sy["symbole"].lower() in postes_connus} for sy in lu["symboles"]],
                "avertissements": lu["avertissements"]}

    x = mois_de(s, m, an, mo)
    avant = service.instantane(x)
    fe = set(feries_du_mois_maison(m, an, mo))
    genre_de = {sy["symbole"]: sy["genre"] for sy in lu["symboles"]}
    gardees = [l for l in lu["lignes"] if l["genre"] != "ignore"]
    # Les postes : ceux de la maison, plus les symboles nouveaux (horaire à vérifier par la personne).
    ordre = len(m.postes)
    for sy in lu["symboles"]:
        cle = sy["symbole"].lower()
        if sy["genre"] != "poste" or cle in postes_connus:
            continue
        p = Poste(maison_id=m.id, ordre=ordre, symbole=sy["symbole"][:20], description=coller_a_verifier,
                  debut=8 * 60, fin=17 * 60, pause=60, type="accompagnement",
                  besoin=coller.besoin_habituel(gardees, sy["symbole"], an, mo, fe), besoin_ferie=None,
                  interim="permis", couleur=COULEURS[ordre % len(COULEURS)], actif=True)
        s.add(p)
        s.flush()
        postes_connus[cle] = p
        ordre += 1
    # Les personnes : celles de la maison, plus les nouvelles lignes.
    rang = len(m.personnes)
    cases, saisies = [], copy.deepcopy(x.saisies or {})
    for l in lu["lignes"]:
        if l["genre"] != "personne":
            continue
        p = connues.get(coller.sans_accent(l["nom"]))
        if p is None:
            prenom, nom = coller.prenom_nom(l["nom"])
            p = Personne(maison_id=m.id, ordre=rang, prenom=prenom, nom=nom, statut="fixe", taux=l["taux"] or 100,
                         postes=[], referent=[], jours_impossibles=[], preferences={}, actif=True)
            s.add(p)
            s.flush()
            connues[coller.sans_accent(l["nom"])] = p
            rang += 1
        tient = set(p.postes or [])
        vac, absn = set(), set()
        for jour, sym in sorted(l["jours"].items()):
            g = genre_de.get(sym, "ignore")
            if g == "poste":
                po = postes_connus[sym.lower()]
                tient.add(po.id)
                cases.append({"personne": p.id, "jour": jour, "poste": po.id})
            elif g == "vacances":
                vac.add(jour)
            elif g == "absence":
                absn.add(jour)
        p.postes = sorted(tient)
        if vac or absn:
            sa = saisies.setdefault(str(p.id), {})
            sa["vacances"] = sorted(set(sa.get("vacances", [])) | vac)
            sa["absences"] = sorted(set(sa.get("absences", [])) | absn)
    x.saisies = saisies
    x.plan, x.verrous, x.etat, x.valide_le = {"cases": cases, "manques": []}, [], "brouillon", None
    x.infos = {**(x.infos or {}), "origine": "colle"}
    service.noter(s, x, u.email, "Planning collé", avant)
    if m.questionnaire_etape < 5:
        m.premier_mois = f"{an}-{mo:02d}"
        m.questionnaire_etape = max(1, m.questionnaire_etape)
    s.commit()
    s.refresh(m)
    return {"maison": vue_maison(m), "personnes": sum(1 for l in lu["lignes"] if l["genre"] == "personne"),
            "cases": len(cases)}


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/copier-semaine")
def copier_semaine(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
                   s: Session = Depends(db)):
    """Recopie les cases d'une semaine (ou d'une ligne) sur les semaines suivantes du mois."""
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    nd = calendar.monthrange(an, mo)[1]
    de = _entier(d["de"])                      # premier jour de la semaine modèle
    personnes = set(d.get("personnes") or [p.id for p in m.personnes])
    avant = service.instantane(x)
    plan = copy.deepcopy(x.plan or {"cases": [], "manques": []})
    modele = [c for c in plan["cases"] if de <= c["jour"] < de + 7 and c["personne"] in personnes]
    for decal in range(7, nd, 7):
        cibles = {(c["personne"], c["jour"] + decal) for c in modele if c["jour"] + decal <= nd}
        jours_cibles = {j + decal for j in range(de, de + 7) if j + decal <= nd}
        plan["cases"] = [c for c in plan["cases"] if not (c["personne"] in personnes and c["jour"] in jours_cibles)]
        for c in modele:
            if c["jour"] + decal <= nd and (c["personne"], c["jour"] + decal) in cibles:
                plan["cases"].append({**c, "jour": c["jour"] + decal})
    t = service.traducteur(s, m, x)
    plan["manques"] = t.manques_calcules(plan)
    x.plan = plan
    service.noter(s, x, u.email, f"Semaine du {de} recopiée", avant)
    s.commit()
    return service.etat(s, m, x)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/valider")
def valider(mid: int, an: int, mo: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    service.valider_mois(s, m, x, u.email)
    s.commit()
    return service.etat(s, m, x)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/proposer")
def proposer(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
             s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    if not x.plan:
        raise service.ErreurMetier("Ce mois n'a pas encore de planning : générez-le d'abord.")
    genre, donnees = d.get("genre"), d.get("donnees") or {}

    def faire(s2: Session):
        return service.proposer(s2, s2.get(Maison, mid), s2.get(Mois, x.id), genre, donnees)

    return {"travail": travaux.lancer(m.id, x.id, "proposer", 16, faire)}


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/rdv")
def poser_rdv(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
              s: Session = Depends(db)):
    """Un rendez-vous posé AVANT que le mois soit fait : le planning en tiendra compte quand il sera généré."""
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    if x.plan:
        raise service.ErreurMetier("Ce mois a déjà un planning : passez par « Rendez-vous » pour voir les solutions.")
    avant = service.instantane(x)
    libelle, _ = service.appliquer_modification(service.traducteur(s, m, x), x, "rdv", d)
    service.noter(s, x, u.email, libelle, avant)
    s.commit()
    return service.etat(s, m, x)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/colloque_resident")
def poser_colloque_resident(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
                            s: Session = Depends(db)):
    """
    Un colloque pour un résident, à la façon des équipes : quelques heures, souvent l'après-midi. Le planning ne bouge
    pas : y viennent ceux de son équipe qui travaillent ce jour-là. BDM le note et le montre, c'est tout.
    """
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    po = next((q for q in m.postes if q.id == _entier(d.get("poste"))), None)
    jour = _entier(d.get("jour"))
    if po is None:
        raise service.ErreurMetier("Choisissez l'accompagnement du résident.")
    if not 1 <= jour <= calendar.monthrange(an, mo)[1]:
        raise service.ErreurMetier("Choisissez le jour.")
    heure = str(d.get("heure") or "")[:5]
    heure = heure if len(heure) == 5 and heure[2] == ":" and heure.replace(":", "").isdigit() else ""
    avant = service.instantane(x)
    x.exceptions = [e for e in (x.exceptions or []) if not (e.get("rdv") and e.get("poste") == po.id and e.get("jour") == jour)]
    sorte = "rdv" if d.get("sorte") == "rdv" else "colloque"
    x.exceptions = x.exceptions + [{"genre": "note", "rdv": True, "sorte": sorte, "leger": True, "poste": po.id,
                                    "jour": jour, "heure": heure}]
    service.noter(s, x, u.email, f"{'Rendez-vous du' if sorte == 'rdv' else 'Colloque pour le'} résident de {po.symbole} le {jour}", avant)
    s.commit()
    return service.etat(s, m, x)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/observation")
def poser_observation(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
                      s: Session = Depends(db)):
    """Une journée d'observation : une personne en plus ce jour-là, vue dans le planning. Elle ne compte dans aucun calcul."""
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    jour, nom = _entier(d.get("jour")), " ".join(str(d.get("nom") or "").split())[:40]
    if not 1 <= jour <= calendar.monthrange(an, mo)[1]:
        raise service.ErreurMetier("Choisissez le jour.")
    if not nom:
        raise service.ErreurMetier("Écrivez le prénom de la personne qui vient.")
    heure = str(d.get("heure") or "")[:5]
    avant = service.instantane(x)
    obs = [o for o in (x.infos or {}).get("observations", []) if not (o["jour"] == jour and o["nom"].lower() == nom.lower())]
    x.infos = {**(x.infos or {}), "observations": obs + [{"jour": jour, "nom": nom, "heure": heure}]}
    service.noter(s, x, u.email, f"Journée d'observation le {jour} : {nom}", avant)
    s.commit()
    return service.etat(s, m, x)


@app.delete("/api/maisons/{mid}/mois/{an}/{mo}/observation")
def enlever_observation(mid: int, an: int, mo: int, jour: int, nom: str = "", u: Utilisateur = Depends(utilisateur),
                        s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    avant = service.instantane(x)
    x.infos = {**(x.infos or {}), "observations": [o for o in (x.infos or {}).get("observations", [])
                                                   if not (o["jour"] == jour and o["nom"] == nom)]}
    service.noter(s, x, u.email, f"Journée d'observation enlevée le {jour} : {nom}", avant)
    s.commit()
    return service.etat(s, m, x)


@app.delete("/api/maisons/{mid}/mois/{an}/{mo}/rdv")
def enlever_rdv(mid: int, an: int, mo: int, jour: int, poste: int, u: Utilisateur = Depends(utilisateur),
                s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    return service.retirer_rendez_vous(s, m, mois_de(s, m, an, mo), u.email, jour, poste)


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/appliquer")
def appliquer(mid: int, an: int, mo: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur),
              s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    t = s.get(Travail, _entier(d.get("travail")))
    if not t or t.maison_id != m.id or t.mois_id != x.id or t.genre != "proposer" or not t.resultat:
        raise service.ErreurMetier("Cette proposition n'existe plus : relancez la modification.")
    if t.resultat.get("utilisee"):
        raise service.ErreurMetier("Cette proposition a déjà été appliquée.")
    liste = service.valider_solution(s, m, x, u.email, t.resultat, _entier(d.get("rang"), 1))
    t.resultat = {**t.resultat, "utilisee": True}
    s.commit()
    e = service.etat(s, m, x)
    e["tipee"] = liste
    return e


@app.get("/api/maisons/{mid}/mois/{an}/{mo}/pourquoi")
def pourquoi(mid: int, an: int, mo: int, jour: int, personne: Optional[int] = None, poste: Optional[int] = None,
             u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    return service.pourquoi(s, m, mois_de(s, m, an, mo), jour, personne, poste)


@app.get("/api/maisons/{mid}/changements")
def changements(mid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """
    « Ce qui a changé » : les derniers changements de TOUS les mois de la maison, avec le détail case par case
    (qui, quel jour, avant, après). Le détail est recalculé en comparant le planning d'avant et celui d'après.
    """
    m = maison_de(s, u, mid)
    mois = {x.id: x for x in s.scalars(select(Mois).where(Mois.maison_id == m.id)).all()}
    if not mois:
        return []
    tous = list(reversed(s.scalars(select(Historique).where(Historique.mois_id.in_(list(mois)))
                                   .order_by(Historique.id.desc()).limit(80)).all()))
    suivant: dict[int, dict | None] = {}
    dernier: dict[int, Historique] = {}
    for h in tous:                                        # le planning d'après = celui d'avant le changement suivant
        if h.mois_id in dernier:
            suivant[dernier[h.mois_id].id] = (h.etat_avant or {}).get("plan")
        dernier[h.mois_id] = h
    for h in dernier.values():
        suivant[h.id] = mois[h.mois_id].plan
    noms = {p.id: p.nom_complet for p in m.personnes}
    syms = {p.id: p.symbole for p in m.postes}
    sortie = []
    for h in reversed(tous):
        x = mois[h.mois_id]
        a = {(c["personne"], c["jour"]): c for c in ((h.etat_avant or {}).get("plan") or {}).get("cases", [])}
        b = {(c["personne"], c["jour"]): c for c in (suivant.get(h.id) or {}).get("cases", [])}
        detail = []
        for (pid, jour) in sorted(set(a) | set(b), key=lambda k: (k[1], noms.get(k[0], ""))):
            ca, cb = a.get((pid, jour)), b.get((pid, jour))
            if ca and cb and ca.get("poste") == cb.get("poste") and ca.get("compte") == cb.get("compte"):
                continue
            if pid not in noms:
                continue
            nom_case = lambda c: (syms.get(c.get("poste"), "horaire spécial") if c else None)  # noqa: E731
            detail.append({"jour": jour, "js": JOURS_COURTS[calendar.weekday(x.annee, x.mois, jour)], "nom": noms[pid],
                           "avant": nom_case(ca), "apres": nom_case(cb)})
        sortie.append({"id": h.id, "quand": h.quand.isoformat(timespec="minutes") + "Z", "qui": h.qui, "libelle": h.libelle,
                       "annee": x.annee, "mois": x.mois, "nom_mois": f"{MOIS[x.mois - 1]} {x.annee}",
                       "premier": not a, "cases": len(detail), "detail": detail[:200]})
    return sortie


@app.get("/api/maisons/{mid}/mois/{an}/{mo}/historique")
def historique(mid: int, an: int, mo: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    hs = s.scalars(select(Historique).where(Historique.mois_id == x.id).order_by(Historique.id.desc()).limit(200)).all()
    return [{"id": h.id, "quand": h.quand.isoformat(timespec="minutes") + "Z", "qui": h.qui, "libelle": h.libelle,
             "changements": len(h.changements or [])} for h in hs]


@app.post("/api/maisons/{mid}/mois/{an}/{mo}/historique/{hid}/annuler")
def annuler(mid: int, an: int, mo: int, hid: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """Revient à l'état d'avant ce changement (et donc d'avant tous les changements qui l'ont suivi)."""
    m = maison_de(s, u, mid)
    x = mois_de(s, m, an, mo)
    h = s.get(Historique, hid)
    if not h or h.mois_id != x.id:
        raise HTTPException(404)
    avant = service.instantane(x)
    plan_avant = x.plan
    service.annuler(s, x, h)
    service.noter(s, x, u.email, f"Retour en arrière : avant « {h.libelle} »", avant)
    s.commit()
    e = service.etat(s, m, x)
    e["tipee"] = service.liste_tipee(s, m, x, plan_avant, x.plan or {"cases": []})
    return e


# ---------------------------------------------------------------------------------------- vacances posées d'avance
def _texte_periode(du: dt.date, au: dt.date) -> str:
    if du == au:
        return f"le {du.day} {MOIS[du.month - 1]} {du.year}"
    if (du.year, du.month) == (au.year, au.month):
        return f"du {du.day} au {au.day} {MOIS[au.month - 1]} {au.year}"
    if du.year == au.year:
        return f"du {du.day} {MOIS[du.month - 1]} au {au.day} {MOIS[au.month - 1]} {au.year}"
    return f"du {du.day} {MOIS[du.month - 1]} {du.year} au {au.day} {MOIS[au.month - 1]} {au.year}"


def periodes_de_vacances(s: Session, m: Maison, annee: int) -> list[dict]:
    """Les vacances de chacun, regroupées en périodes (du … au …), pour celles qui touchent l'année demandée."""
    rows = s.scalars(select(Mois).where(Mois.maison_id == m.id, Mois.annee.in_([annee - 1, annee, annee + 1]))).all()
    sortie = []
    for p in [p for p in m.personnes if p.actif]:
        jours = sorted({dt.date(x.annee, x.mois, int(j)) for x in rows
                        for j in (x.saisies or {}).get(str(p.id), {}).get("vacances", [])
                        if 1 <= int(j) <= calendar.monthrange(x.annee, x.mois)[1]})
        debut = fin = None
        for j in jours + [None]:
            if j is not None and fin is not None and j == fin + dt.timedelta(days=1):
                fin = j
                continue
            if debut is not None and (debut.year == annee or fin.year == annee):
                sortie.append({"personne": p.id, "nom": p.nom_complet, "statut": p.statut, "du": debut.isoformat(),
                               "au": fin.isoformat(), "jours": (fin - debut).days + 1, "texte": _texte_periode(debut, fin)})
            debut = fin = j
    for po in m.postes:                                  # résidents absents : l'accompagnement n'est pas à couvrir
        jours = sorted({dt.date(x.annee, x.mois, int(e["jour"])) for x in rows for e in (x.exceptions or [])
                        if e.get("resident") and e.get("poste") == po.id
                        and 1 <= int(e["jour"]) <= calendar.monthrange(x.annee, x.mois)[1]})
        debut = fin = None
        for j in jours + [None]:
            if j is not None and fin is not None and j == fin + dt.timedelta(days=1):
                fin = j
                continue
            if debut is not None and (debut.year == annee or fin.year == annee):
                sortie.append({"personne": 0, "poste": po.id, "nom": f"Résident de {po.symbole}", "statut": "resident",
                               "du": debut.isoformat(), "au": fin.isoformat(), "jours": (fin - debut).days + 1,
                               "texte": _texte_periode(debut, fin)})
            debut = fin = j
    sortie.sort(key=lambda x: (x["du"], x["nom"]))
    return sortie


def resident_absent(s: Session, m: Maison, u: Utilisateur, d: dict) -> dict:
    """Un résident n'est pas là (vacances, week-end) : son accompagnement n'est pas à couvrir ces jours-là. Jamais de motif."""
    po = next((x for x in m.postes if x.id == _entier(d.get("poste"))), None)
    if po is None:
        raise HTTPException(400, "Choisissez l'accompagnement du résident.")
    try:
        du, au = dt.date.fromisoformat(str(d.get("du"))), dt.date.fromisoformat(str(d.get("au") or d.get("du")))
    except ValueError:
        raise HTTPException(400, "Choisissez le premier et le dernier jour.")
    if au < du:
        raise HTTPException(400, "Le dernier jour est avant le premier.")
    if (au - du).days > 366:
        raise HTTPException(400, "Pas plus d'un an à la fois.")
    retirer = bool(d.get("retirer"))
    par_mois: dict[tuple[int, int], list[int]] = {}
    j = du
    while j <= au:
        par_mois.setdefault((j.year, j.month), []).append(j.day)
        j += dt.timedelta(days=1)
    change, enlevees, valides = 0, [], []
    for (an, mo), jours in par_mois.items():
        x = mois_de(s, m, an, mo)
        if x.etat == "valide":
            valides.append(f"{MOIS[mo - 1]} {an}")
            continue
        avant = service.instantane(x)
        ex = list(x.exceptions or [])
        garde = [e for e in ex if not (e.get("genre", "besoin") == "besoin" and e.get("poste") == po.id
                                       and int(e["jour"]) in jours and (e.get("resident") or not retirer))]
        if not retirer:
            garde += [{"genre": "besoin", "poste": po.id, "jour": jr, "nombre": 0, "resident": True} for jr in jours]
            cases = (x.plan or {}).get("cases", [])
            otees = [c for c in cases if c.get("poste") == po.id and c["jour"] in jours]
            if otees:                            # le planning est déjà fait : ces cases n'ont plus lieu d'être
                x.plan = {**x.plan, "cases": [c for c in cases if c not in otees]}
                enlevees.append({"mois": f"{MOIS[mo - 1]} {an}", "cases": len(otees)})
        if garde == ex:
            continue
        change += len(jours)
        x.exceptions = garde
        fait = "de retour" if retirer else "absent"
        service.noter(s, x, u.email, f"Résident de {po.symbole} {fait} : {_texte_periode(du, au)}", avant)
    s.commit()
    return {"nom": f"Le résident de {po.symbole}", "texte": _texte_periode(du, au), "retirer": retirer, "jours": change,
            "deja_planifies": [], "resident": True, "cases_enlevees": enlevees, "mois_valides": valides,
            "periodes": periodes_de_vacances(s, m, du.year)}


@app.get("/api/maisons/{mid}/vacances/{an}")
def lire_vacances(mid: int, an: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    return periodes_de_vacances(s, maison_de(s, u, mid), an)


@app.post("/api/maisons/{mid}/vacances")
def poser_vacances(mid: int, d: dict = Body(...), u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """
    Pose (ou retire) des vacances d'une date à une autre, même sur plusieurs mois et pour des mois pas encore faits.
    Un jour où la personne a déjà une case dans un planning n'est pas touché : il est rendu dans « deja_planifies ».
    """
    m = maison_de(s, u, mid)
    if d.get("poste"):
        return resident_absent(s, m, u, d)
    p = next((x for x in m.personnes if x.actif and x.id == _entier(d.get("personne"))), None)
    if p is None:
        raise HTTPException(400, "Choisissez une personne.")
    try:
        du, au = dt.date.fromisoformat(str(d.get("du"))), dt.date.fromisoformat(str(d.get("au") or d.get("du")))
    except ValueError:
        raise HTTPException(400, "Choisissez le premier et le dernier jour.")
    if au < du:
        raise HTTPException(400, "Le dernier jour est avant le premier.")
    if (au - du).days > 366:
        raise HTTPException(400, "Pas plus d'un an à la fois.")
    retirer = bool(d.get("retirer"))
    par_mois: dict[tuple[int, int], list[int]] = {}
    j = du
    while j <= au:
        par_mois.setdefault((j.year, j.month), []).append(j.day)
        j += dt.timedelta(days=1)
    symboles = {x.id: x.symbole for x in m.postes}
    change, deja = 0, []
    for (an, mo), jours in par_mois.items():
        x = mois_de(s, m, an, mo)
        avant = service.instantane(x)
        sa = dict((x.saisies or {}).get(str(p.id), {}))
        vac = set(sa.get("vacances", []))
        if retirer:
            nouv = vac - set(jours)
        else:
            pris = {c["jour"]: c for c in (x.plan or {}).get("cases", []) if c["personne"] == p.id}
            for jr in jours:
                if jr in pris:
                    deja.append({"date": dt.date(an, mo, jr).isoformat(), "annee": an, "mois": mo, "jour": jr,
                                 "nom_mois": MOIS[mo - 1], "symbole": symboles.get(pris[jr].get("poste"), "horaire spécial")})
            nouv = vac | {jr for jr in jours if jr not in pris}
        if nouv == vac:
            continue
        change += len(nouv ^ vac)
        sa["vacances"] = sorted(nouv)
        x.saisies = {**(x.saisies or {}), str(p.id): sa}
        fait = "retirées" if retirer else "posées"
        service.noter(s, x, u.email, f"Vacances {fait} : {p.nom_complet}, {_texte_periode(du, au)}", avant)
    s.commit()
    return {"nom": p.nom_complet, "texte": _texte_periode(du, au), "retirer": retirer, "jours": change,
            "deja_planifies": deja, "periodes": periodes_de_vacances(s, m, du.year)}


# ---------------------------------------------------------------------------------------- absences de l'année
@app.get("/api/maisons/{mid}/absences/{an}")
def absences(mid: int, an: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    """
    Les jours d'absence de chacun, mois par mois. Jamais de motif, jamais de justificatif : seulement des nombres de jours.
    Réservé à la personne qui règle la maison.
    """
    m = maison_de(s, u, mid, regler=True)
    rows = {x.mois: x for x in s.scalars(select(Mois).where(Mois.maison_id == m.id, Mois.annee == an)).all()}
    personnes = []
    for p in sorted((p for p in m.personnes if p.actif), key=lambda p: (p.statut != "fixe", p.nom_complet)):
        par_mois = []
        for mo in range(1, 13):
            sa = (rows[mo].saisies or {}).get(str(p.id), {}) if mo in rows else {}
            par_mois.append(len({int(j) for j in list(sa.get("absences", [])) + list(sa.get("arrets", []))}))
        personnes.append({"id": p.id, "nom": p.nom_complet, "statut": p.statut, "mois": par_mois, "total": sum(par_mois)})
    totaux = [sum(p["mois"][k] for p in personnes) for k in range(12)]
    return {"annee": an, "mois": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."], "personnes": personnes,
            "totaux": totaux, "total": sum(totaux), "absents": sum(1 for p in personnes if p["total"])}


# ---------------------------------------------------------------------------------------- suivi sur 12 mois
@app.get("/api/maisons/{mid}/suivi/{an}")
def suivi(mid: int, an: int, u: Utilisateur = Depends(utilisateur), s: Session = Depends(db)):
    m = maison_de(s, u, mid)
    r = reglages(m)
    rows = {x.mois: x for x in s.scalars(select(Mois).where(Mois.maison_id == m.id, Mois.annee == an)).all()}
    personnes = []
    for p in [p for p in m.personnes if p.actif]:
        mois_l = []
        for mo in range(1, 13):
            x = rows.get(mo)
            sa = (x.saisies or {}).get(str(p.id), {}) if x else {}
            minutes = service.minutes_cases(m, x.plan, p.id) if x and x.plan else None
            du = None
            if p.statut == "fixe":
                af = x.a_faire_100 if x and x.a_faire_100 is not None else a_faire_calcule(m, an, mo)
                du = af * p.taux // 100
            mois_l.append({"mois": mo, "minutes": minutes, "du": du, "etat": x.etat if x else None,
                           "vacances": len(sa.get("vacances", [])), "absences": len(sa.get("arrets", []) + sa.get("absences", []))})
        ligne = {"id": p.id, "nom": p.nom_complet, "statut": p.statut, "taux": p.taux, "mois": mois_l,
                 "fin_contrat": p.fin_contrat, "solde": 0 if service.INVITE.get() else p.solde}
        if p.statut == "remplacant":
            base = p.heures_annee if p.heures_annee_au[:4] == str(an) else 0
            depuis = int(p.heures_annee_au[5:7]) if p.heures_annee_au[:4] == str(an) else 0
            plan_total = sum(x["minutes"] or 0 for x in mois_l if x["mois"] > depuis)
            ligne.update({"quota": r["quota_annuel_remplacant"], "fait": base + plan_total, "volume": p.volume_mois,
                          "base_tipee": base, "base_tipee_au": p.heures_annee_au})
            # Le rythme possible pour les mois pas encore faits, vacances posées d'avance enlevées.
            prochain = next((x["mois"] for x in mois_l if x["mois"] > depuis and x["minutes"] is None), None)
            if prochain is not None:
                vac = {mo: (x.saisies or {}).get(str(p.id), {}).get("vacances", []) for mo, x in rows.items()}
                travailles = sum(parts_des_mois(an, prochain, p.fin_contrat, vac))
                reste = max(0, r["quota_annuel_remplacant"] - base - plan_total)
                ligne["mois_travailles"] = f"{float(travailles):.1f}".replace(".", ",").replace(",0", "")
                ligne["rythme"] = int(reste // travailles) // 60 * 60 if travailles > 0 else 0     # à l'heure entière
        personnes.append(ligne)
    # Semaines tendues : trop de monde en vacances la même semaine.
    tendues = []
    for mo, x in sorted(rows.items()):
        nd = calendar.monthrange(an, mo)[1]
        compte: dict[int, set] = {}
        for pid, sa in (x.saisies or {}).items():
            for j in sa.get("vacances", []):
                semaine = dt.date(an, mo, j).isocalendar()[1]
                compte.setdefault(semaine, set()).add(pid)
        for sem, qui in sorted(compte.items()):
            if len(qui) >= max(3, len(personnes) // 5):
                tendues.append({"mois": mo, "semaine": sem, "personnes": len(qui)})
        _ = nd
    return {"annee": an, "personnes": personnes, "tendues": tendues, "mois": [MOIS[i] for i in range(12)]}


# ---------------------------------------------------------------------------------------- pages web
if config.WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.WEB_DIST / "assets"), name="assets")


@app.get("/{chemin:path}", include_in_schema=False)
def page(chemin: str) -> Any:
    if chemin.startswith("api/"):
        raise HTTPException(404)
    fichier = config.WEB_DIST / chemin
    if chemin and fichier.is_file() and config.WEB_DIST in fichier.resolve().parents:
        return FileResponse(fichier)
    index = config.WEB_DIST / "index.html"
    if index.exists():
        # La page d'entrée n'est jamais gardée par le navigateur : après une mise à jour, on voit tout de suite la nouvelle.
        return FileResponse(index, headers={"Cache-Control": "no-cache, must-revalidate"})
    return JSONResponse({"detail": "Pages web non construites : cd web && npm install && npm run build"}, 503)
