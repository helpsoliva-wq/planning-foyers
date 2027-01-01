# -*- coding: utf-8 -*-
"""
Le travail de l'appli sur un mois : générer, contrôler, modifier, expliquer, revenir en arrière.
Tout passe par le Traducteur (noms ↔ numéros) et par la porte du calcul (anonymat vérifié).
"""
from __future__ import annotations

import calendar
import contextvars
import copy
import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import calcul, config
from .base import Historique, Maison, Mois, Personne, maintenant
from .phrases import JOURS, JOURS_COURTS, MOIS, Phrases
from .traduction import H, Traducteur, comptes_postes, minutes_personne, a_faire, a_faire_calcule, hm, objectif, reglages, saisie


class ErreurMetier(Exception):
    """Une demande impossible, expliquée en une phrase pour la personne qui planifie."""


# ---------------------------------------------------------------------------------------- contexte
def plans_de_l_annee(s: Session, maison: Maison, annee: int) -> dict:
    rows = s.scalars(select(Mois).where(Mois.maison_id == maison.id, Mois.annee == annee)).all()
    return {(r.annee, r.mois): r.plan for r in rows if r.plan}


def mois_precedent(s: Session, maison: Maison, m: Mois) -> Mois | None:
    an, mo = (m.annee, m.mois - 1) if m.mois > 1 else (m.annee - 1, 12)
    return s.scalar(select(Mois).where(Mois.maison_id == maison.id, Mois.annee == an, Mois.mois == mo))


def saisies_de_l_annee(s: Session, maison: Maison, annee: int) -> dict:
    """{mois: saisies} de l'année : sert à voir les vacances posées d'avance dans les mois qui viennent."""
    rows = s.scalars(select(Mois).where(Mois.maison_id == maison.id, Mois.annee == annee)).all()
    return {r.mois: (r.saisies or {}) for r in rows}


def traducteur(s: Session, maison: Maison, m: Mois) -> Traducteur:
    return Traducteur(maison, m, plans_de_l_annee(s, maison, m.annee), mois_precedent(s, maison, m),
                      saisies_de_l_annee(s, maison, m.annee))


def appeler(maison: Maison, action: str, message: dict, delai: float = 300):
    return calcul.appeler(action, message, delai)


# ---------------------------------------------------------------------------------------- historique
def instantane(m: Mois) -> dict:
    return copy.deepcopy({"plan": m.plan, "saisies": m.saisies, "exceptions": m.exceptions,
                          "verrous": m.verrous, "etat": m.etat})


def noter(s: Session, m: Mois, qui: str, libelle: str, avant: dict, changements: list | None = None):
    s.add(Historique(mois_id=m.id, qui=qui, libelle=libelle, etat_avant=avant, changements=changements or []))


def annuler(s: Session, m: Mois, h: Historique):
    e = h.etat_avant
    m.plan, m.saisies, m.exceptions, m.verrous = e["plan"], e["saisies"], e["exceptions"], e["verrous"]
    m.etat = e.get("etat", "brouillon")
    if m.etat != "valide":
        m.valide_le = None


# ---------------------------------------------------------------------------------------- état d'un mois
def jours_du_mois(t: Traducteur) -> list[dict]:
    sortie = []
    for d in range(1, t.nd + 1):
        js = calendar.weekday(t.m.annee, t.m.mois, d)
        sortie.append({"jour": d, "js": js, "court": JOURS_COURTS[js], "weekend": js >= 5,
                       "ferie": t.feries.get(d)})
    return sortie


def controle(t: Traducteur, plan_db: dict) -> tuple[dict, dict]:
    """Contrôle indépendant du plan (en numéros), et le problème utilisé."""
    pb = t.probleme(plan_db)
    plan = t.plan_vers_moteur({**plan_db, "manques": t.manques_calcules(plan_db)})
    res = appeler(t.maison, "controler", {"probleme": pb, "plan": plan})
    return res, pb


def minutes_cases(maison: Maison, plan_db: dict, personne_id: int) -> int:
    """Minutes des cases d'une personne (sans les crédits), un mois collé compris."""
    return minutes_personne({"cases": plan_db.get("cases", [])}, personne_id, comptes_postes(maison))


# Vrai pendant une demande faite par une personne invitée : elle voit le planning, pas les remarques ni les soldes.
INVITE: contextvars.ContextVar = contextvars.ContextVar("invite", default=False)


def etat(s: Session, maison: Maison, m: Mois) -> dict:
    t = traducteur(s, maison, m)
    ph = Phrases(t)
    plan_db = m.plan or {"cases": [], "manques": []}
    plan_db = {**plan_db, "manques": t.manques_calcules(plan_db)}
    res, pb = controle(t, plan_db)
    compteurs = res["compteurs"]
    lignes = []
    for p in t.personnes:
        n = t.num_pers[p.id]
        o = t.objectifs[p.id]
        c = compteurs.get(n, compteurs.get(str(n), {})) or {}
        prevu = c.get("minutes", o.credit)
        sa = saisie(m, p)
        cases = sorted((x for x in plan_db["cases"] if x["personne"] == p.id), key=lambda x: x["jour"])
        detail_cases: dict = {}
        for x in cases:
            nom = next((po.symbole for po in t.postes if po.id == x.get("poste")), "Autre")
            detail_cases.setdefault((nom, x.get("compte", 0)), 0)
            detail_cases[(nom, x.get("compte", 0))] += 1
        detail = " + ".join(f"{k} × {nom} {hm(cpt)}" for (nom, cpt), k in detail_cases.items())
        if o.credit or sa.get("credit_absent"):
            detail += (" + " if detail else "") + f"{hm(o.credit + int(sa.get('credit_absent', 0)))} déjà comptées"
        solde = sa.get("solde", p.solde) or 0
        ligne = {
            "id": p.id, "nom": p.nom_complet, "prenom": p.prenom, "statut": p.statut, "taux": p.taux,
            "prevu": prevu, "detail": detail or "rien de prévu",
            "du": o.du, "cible": o.cible, "maximum": o.maximum, "fenetre": list(o.fenetre),
            "objectif_detail": [] if INVITE.get() else o.detail, "weekends": c.get("weekends", 0), "jours": c.get("jours", 0),
            "semaines": c.get("minutes_semaine", {}),
            "vacances": sa.get("vacances", []), "absences": sa.get("absences", []), "arrets": sa.get("arrets", []),
            "requis": sa.get("requis", []), "remarques": "" if INVITE.get() else p.remarques, "postes": list(p.postes or []),
            "referent": list(p.referent or []),
        }
        if p.statut == "fixe":
            ligne["ecart"] = prevu - (o.du or 0)
            if not INVITE.get():
                ligne["solde"] = solde
                ligne["solde_fin"] = solde + prevu - (o.du or 0)
        else:
            ligne["volume"] = p.volume_mois
            ligne["quota_reste"] = o.quota_reste
            ligne["quota_annuel"] = reglages(maison)["quota_annuel_remplacant"]
            ligne["quota_apres"] = (o.quota_reste or 0) - prevu
            ligne["rythme"] = o.plafond_rythme
            ligne["message_rythme"] = o.message_rythme
        lignes.append(ligne)
    fautes = [ph.faute(f) for f in res["fautes"]]
    alertes = [ph.faute(f) for f in res.get("alertes", [])]
    alertes += alertes_metier(t, lignes, ph)
    manques = [{**x, "symbole": next(po.symbole for po in t.postes if po.id == x["poste"])} for x in plan_db["manques"]]
    r = reglages(maison)
    limite = date_limite(m, r["delai_communication_jours"])
    return {
        "mois": {"id": m.id, "annee": m.annee, "mois": m.mois, "nom": f"{MOIS[m.mois - 1]} {m.annee}",
                 "etat": m.etat, "valide_le": m.valide_le.isoformat() if m.valide_le else None,
                 "a_faire_100": a_faire(maison, m), "a_faire_calcule": a_faire_calcule(maison, m.annee, m.mois),
                 "a_faire_saisi": m.a_faire_100 is not None, "date_limite": limite.isoformat(),
                 "a_un_plan": m.plan is not None, "infos": m.infos or {}},
        "jours": jours_du_mois(t),
        "feries": [{"jour": d, "nom": n} for d, n in sorted(t.feries.items())],
        "postes": [{"id": po.id, "symbole": po.symbole, "couleur": po.couleur, "debut": po.debut, "fin": po.fin,
                    "compte": po.compte, "type": po.type, "interim": po.interim,
                    "se_remplace": po.se_remplace} for po in t.postes],
        "besoins": {str(po.id): {str(d): t.nombre_voulu(po, d) for d in range(1, t.nd + 1)} for po in t.postes},
        "lignes": lignes,
        "cases": plan_db["cases"],
        "verrous": m.verrous or [],
        "manques": manques,
        "exceptions": m.exceptions or [],
        "rendez_vous": rendez_vous(t, m, plan_db),
        "observations": sorted((m.infos or {}).get("observations", []), key=lambda o: (o["jour"], o.get("nom", ""))),
        "fautes": fautes,
        "alertes": alertes,
        "mesures": res.get("mesures", {}),
        "mail_interim": mail_interim(t, manques),
    }


def suivre_colloque(s: Session, maison: Maison, qui: str, enleves: set, remis: set) -> dict:
    """
    Les jours de colloque ont changé dans les règles : les mois déjà faits (pas encore validés) suivent tout seuls.
    Un jour enlevé : les cases du colloque de ce jour partent. Un jour remis : chaque fixe libre ce jour-là reçoit
    le colloque, sauf si cela crée une faute (alors rien n'est touché et le mois est signalé « à refaire »).
    """
    suivis, a_refaire = [], []
    par_mois: dict = {}
    for iso, sens in [(x, "enleve") for x in enleves] + [(x, "remis") for x in remis]:
        par_mois.setdefault((int(iso[:4]), int(iso[5:7])), []).append((int(iso[8:10]), sens))
    for (an, mo), jours in sorted(par_mois.items()):
        m = s.scalar(select(Mois).where(Mois.maison_id == maison.id, Mois.annee == an, Mois.mois == mo))
        if m is None or not m.plan:
            continue
        nom = f"{MOIS[mo - 1]} {an}"
        if m.etat == "valide":
            a_refaire.append(nom + " (déjà validé)")
            continue
        t = traducteur(s, maison, m)
        if not t.postes_colloque:
            continue
        avant = instantane(m)
        fautes_avant = len(controle(t, m.plan)[0]["fautes"])
        cases = [dict(c) for c in m.plan["cases"]]
        poste = next(x for x in t.postes if x.id in t.postes_colloque)
        # Tout jour sans colloque de ce mois perd ses cases de colloque (même un jour resté en retard avant).
        cases = [c for c in cases if not (c["jour"] in t.sans_colloque and c.get("poste") in t.postes_colloque)]
        for jour, sens in jours:
            if sens == "remis":
                pris = {c["personne"] for c in cases if c["jour"] == jour}
                for p in t.personnes:
                    sa = (m.saisies or {}).get(str(p.id), {})
                    absent = jour in set(sa.get("vacances", [])) | set(sa.get("absences", [])) | set(sa.get("arrets", []))
                    if p.statut == "fixe" and poste.id in (p.postes or []) and p.id not in pris and not absent:
                        cases.append({"jour": jour, "personne": p.id, "poste": poste.id, "compte": poste.compte})
        nouveau = {**m.plan, "cases": cases}
        fautes_apres = len(controle(t, nouveau)[0]["fautes"])
        # Un jour remis n'est suivi que si le mois reste sans aucune faute ; sinon il faut le refaire.
        if fautes_apres > fautes_avant or (fautes_apres and any(sens == "remis" for _, sens in jours)):
            a_refaire.append(nom)
            continue
        m.plan = nouveau
        noter(s, m, qui, "Jours de colloque changés dans les règles : " + ", ".join(
            f"{'enlevé' if sens == 'enleve' else 'remis'} le {j}" for j, sens in sorted(jours)), avant)
        suivis.append(nom)
    return {"suivis": suivis, "a_refaire": a_refaire}


def rendez_vous(t: Traducteur, m: Mois, plan_db: dict) -> list[dict]:
    """Les rendez-vous du mois, pour la bande au-dessus de la grille : jour, heure, poste, qui peut, qui y est."""
    sortie = []
    for e in sorted((x for x in (m.exceptions or []) if x.get("rdv")), key=lambda x: (x["jour"], x.get("heure", ""))):
        po = next((x for x in t.postes if x.id == e["poste"]), None)
        if po is None:
            continue
        la = {c["personne"] for c in plan_db["cases"] if c["jour"] == e["jour"]}
        if e.get("leger"):
            # Colloque d'un résident, à la façon des équipes : quelques heures, personne n'est déplacé. Y viennent ceux
            # de son équipe qui travaillent ce jour-là ; une personne « libre » (journée courte) reprend l'accompagnement.
            equipe = [x for x in t.personnes if po.id in (x.postes or [])]
            relais_postes = {q.id: q.symbole for q in t.postes if q.type == "court" and q.remplace is True}
            relais = [f"{next(x.prenom for x in t.personnes if x.id == c['personne'])} ({relais_postes[c['poste']]})"
                      for c in plan_db["cases"] if c["jour"] == e["jour"] and c.get("poste") in relais_postes
                      and any(x.id == c["personne"] for x in t.personnes)]
            sorte = e.get("sorte", "colloque")
            sur_poste = {c["personne"] for c in plan_db["cases"] if c["jour"] == e["jour"] and c.get("poste") == po.id}
            sortie.append({"jour": e["jour"], "heure": e.get("heure", ""), "poste": po.id, "symbole": po.symbole,
                           "couleur": po.couleur, "personnes": [x.prenom for x in equipe], "tous": False,
                           "sorte": sorte, "leger": True, "personnes_ids": [x.id for x in equipe],
                           # Rendez-vous : c'est la personne qui est avec le résident ce jour-là qui y va.
                           "tient": [x.prenom for x in t.personnes if x.id in sur_poste],
                           "accompagnent": [x.id for x in equipe if x.id in la] if sorte == "colloque"
                           else [x.id for x in t.personnes if x.id in sur_poste],
                           "presents": [x.prenom for x in equipe if x.id in la],
                           "absents": [x.prenom for x in equipe if x.id not in la], "relais": relais,
                           "ok": any(x.id in la for x in equipe)})
            continue
        qui = [x for x in t.personnes if x.id in (e.get("personnes") or [])]
        sur = {c["personne"] for c in plan_db["cases"] if c["jour"] == e["jour"] and c.get("poste") == po.id}
        presents = [x.prenom for x in qui if x.id in (la if e.get("tous") else sur)]
        ok = len(presents) == len(qui) and any(x.id in sur for x in qui) if e.get("tous") else bool(presents)
        sortie.append({"jour": e["jour"], "heure": e.get("heure", ""), "poste": po.id, "symbole": po.symbole,
                       "couleur": po.couleur, "personnes": [x.prenom for x in qui], "tous": bool(e.get("tous")),
                       "sorte": e.get("sorte", "rdv"),
                       "personnes_ids": [x.id for x in qui],
                       "accompagnent": [x.id for x in qui if x.id in (la if e.get("tous") else sur)],
                       "presents": presents, "ok": ok})
    return sortie


def retirer_rendez_vous(s: Session, maison: Maison, m: Mois, qui: str, jour: int, poste_id: int) -> dict:
    """Enlève un rendez-vous : le planning ne bouge pas, seule l'obligation disparaît."""
    avant = instantane(m)
    trouve = [e for e in (m.exceptions or []) if e.get("rdv") and e["jour"] == jour and e["poste"] == poste_id]
    if not trouve:
        raise ErreurMetier("Ce rendez-vous n'existe plus.")
    m.exceptions = [e for e in (m.exceptions or []) if e not in trouve]
    saisies = {}
    for k, sa in (m.saisies or {}).items():
        sa = dict(sa)
        if "requis" in sa:
            sa["requis"] = [r for r in sa["requis"] if not (r.get("rdv") and int(r["jour"]) == jour)]
        saisies[k] = sa
    m.saisies = saisies
    t = traducteur(s, maison, m)
    po = next((x for x in t.postes if x.id == poste_id), None)
    noter(s, m, qui, f"Rendez-vous enlevé : {po.symbole if po else ''}, {Phrases(t).date(jour)}", avant)
    s.commit()
    return etat(s, maison, m)


def date_limite(m: Mois, delai: int) -> dt.date:
    return dt.date(m.annee, m.mois, 1) - dt.timedelta(days=delai)


def alertes_metier(t: Traducteur, lignes: list[dict], ph: Phrases) -> list[dict]:
    sortie = []
    for li in lignes:
        if li["statut"] == "remplacant" and li.get("quota_reste") is not None:
            apres = li["quota_apres"]
            if apres < 70 * H:
                sortie.append({"code": "QUOTA_PROCHE", "regle": "Quota de l'année", "source": "Remplaçants",
                               "texte": f"{li['nom']} (remplaçant) : il lui restera {hm(apres)} sur son quota "
                                        f"jusqu'au 31 décembre.", "personne": li["id"], "jour": None})
        if li["statut"] == "remplacant" and li.get("message_rythme") in ("attention", "plafonne"):
            sortie.append({"code": "RYTHME", "regle": "Rythme de l'année", "source": "Remplaçants",
                           "texte": f"{li['nom']} : au rythme actuel, le quota de l'année serait dépassé avant le 31 décembre. "
                                    f"Plafond ce mois : {hm(li['rythme'])}." if li["message_rythme"] == "plafonne" else
                                    f"{li['nom']} : en avance sur son quota de l'année ({hm(li['quota_reste'])} restantes avant ce mois).",
                           "personne": li["id"], "jour": None})
        if li["statut"] == "fixe" and li.get("solde_fin", 0) >= 20 * H:
            sortie.append({"code": "SOLDE", "regle": "Heures sup", "source": "CCT 3.10",
                           "texte": f"{li['nom']} : solde prévu {hm(li['solde_fin'], signe=True)} à la fin du mois.",
                           "personne": li["id"], "jour": None})
        if li["remarques"]:
            sortie.append({"code": "REMARQUE", "regle": "Remarque", "source": "À appliquer à la main",
                           "texte": f"{li['nom']} : {li['remarques']}", "personne": li["id"], "jour": None})
    return sortie


def mail_interim(t: Traducteur, manques: list[dict]) -> str:
    if not manques:
        return ""
    lignes = []
    for x in sorted(manques, key=lambda x: (x["jour"], x["symbole"])):
        po = next(p for p in t.postes if p.id == x["poste"])
        js = calendar.weekday(t.m.annee, t.m.mois, x["jour"])
        nb = f" ({x['nombre']} personnes)" if x["nombre"] > 1 else ""
        lignes.append(f"{JOURS[js].capitalize()} {x['jour']:02d}.{t.m.mois:02d}.{t.m.annee} {po.symbole} "
                      f"({horaire(po.debut)}-{horaire(po.fin)}){nb}")
    return (f"Bonjour,\n\nPour {t.maison.nom}, nous aurions besoin d'intérim pour {MOIS[t.m.mois - 1]} {t.m.annee} :\n\n"
            + "\n".join(lignes) + "\n\nMerci d'avance et belle journée.")


def horaire(minutes: int) -> str:
    m = minutes % 1440
    return f"{m // 60}h{m % 60:02d}" if m % 60 else f"{m // 60}h"


# ---------------------------------------------------------------------------------------- générer
def duree_calcul(t: Traducteur, mois: Mois | None = None) -> int:
    n = len(t.personnes)
    d = int(min(config.TEMPS_MAX, max(min(25, config.TEMPS_MAX), 15 + 3.5 * n)))
    if mois is not None and not mois.plan and t.r.get("mode_cout") == "econome":
        d *= 2                                   # un mois vide en mode économe se calcule en deux passages
    return d


def generer(s: Session, maison: Maison, m: Mois, qui: str, garder_verrous: bool = True) -> dict:
    t = traducteur(s, maison, m)
    if not t.postes or not t.personnes:
        raise ErreurMetier("Il faut au moins un poste et une personne pour générer le planning.")
    verrous = m.verrous if garder_verrous else []
    pb = t.probleme(m.plan, verrous)
    depart = t.plan_vers_moteur(m.plan) if m.plan else None
    if depart is None and t.r.get("mode_cout") == "econome":
        # Partir de rien avec les limites larges du mode économe est trop lent (mesuré : délai dépassé).
        # Premier passage avec les limites habituelles ; son planning sert de point de départ au second.
        t0 = traducteur(s, maison, m)
        t0.r = {**t0.r, "mode_cout": "equilibre"}
        t0.objectifs = {p.id: objectif(maison, m, p, t0.plans_annee, t0.saisies_annee, mode="equilibre")
                        for p in t0.personnes}
        r0 = appeler(maison, "creer", {"probleme": t0.probleme(m.plan, verrous), "temps": duree_calcul(t)})
        if r0.get("statut") == "OK":
            depart = t.plan_vers_moteur(t0.plan_vers_db(r0))
    res = appeler(maison, "creer", {"probleme": pb, "temps": duree_calcul(t), **({"depart": depart} if depart else {})})
    if res.get("statut") != "OK":
        return {"statut": res.get("statut"), "blocages": [blocage(b) for b in res.get("blocages", [])],
                "avertissements": res.get("avertissements", [])}
    avant = instantane(m)
    plan_db = t.fusionner_details(t.plan_vers_db(res), m.plan)
    m.plan = plan_db
    m.etat = "brouillon"
    m.valide_le = None
    m.infos = {**(m.infos or {}), "duree": res.get("duree"), "niveaux": res.get("niveaux", []),
               "genere_le": maintenant().isoformat(timespec="seconds"), "origine": "genere"}
    noter(s, m, qui, "Planning généré", avant)
    return {"statut": "OK", "duree": res.get("duree"), "suite": recoller_suivant(s, maison, m, qui)}


def recoller_suivant(s: Session, maison: Maison, m: Mois, qui: str) -> dict | None:
    """
    Un mois vient d'être refait : le mois d'après, s'il est déjà fait, peut avoir des fautes à la jonction (3 week-ends
    de suite, jours d'affilée, repos). On le répare tout seul, en changeant le moins de cases possible.
    """
    an, mo = (m.annee + 1, 1) if m.mois == 12 else (m.annee, m.mois + 1)
    # Sans envoi anticipé à la base : le mois recalculé est déjà à jour en mémoire (même objet), et un envoi avant la
    # fin du calcul peut être perdu quand la base n'a qu'une connexion (essais).
    with s.no_autoflush:
        x = s.scalar(select(Mois).where(Mois.maison_id == maison.id, Mois.annee == an, Mois.mois == mo))
        if x is None or not (x.plan or {}).get("cases"):
            return None
        t = traducteur(s, maison, x)
    nom = f"{MOIS[mo - 1]} {an}"
    res, _ = controle(t, x.plan)
    n = len(res["fautes"])
    if not n:
        return None
    if x.etat == "valide":
        return {"mois": nom, "annee": an, "numero": mo, "fautes": n, "corrige": False, "valide": True}
    try:
        sols = appeler(maison, "reparer", {"probleme": t.probleme(x.plan, x.verrous), "plan": t.plan_vers_moteur(x.plan),
                                           "solutions": 1, "temps": 15, "max_changements": 10}, delai=60)
    except Exception:                            # la réparation est un plus : le mois recalculé reste acquis
        sols = []
    for sol in sols or []:
        plan_db = t.fusionner_details(t.plan_vers_db(sol), x.plan)
        r2, _ = controle(t, plan_db)
        if not r2["fautes"]:
            avant = instantane(x)
            ancien = x.plan
            x.plan = plan_db
            with s.no_autoflush:
                liste = liste_tipee(s, maison, x, ancien, plan_db)
            noter(s, x, qui, f"Ajusté tout seul après le recalcul de {MOIS[m.mois - 1]}", avant, liste["changements"])
            return {"mois": nom, "annee": an, "numero": mo, "fautes": n, "corrige": True, "cases": len(liste["changements"])}
    return {"mois": nom, "annee": an, "numero": mo, "fautes": n, "corrige": False}


FAMILLES = {
    "L7": "le repos de 11 h", "L10": "5 jours par semaine et 2 jours libres de suite",
    "L11": "jamais 3 week-ends de suite", "M1": "les postes obligatoires", "M5": "le colloque",
    "M7": "les week-ends par mois", "M8": "les jours d'affilée", "QUOTAS": "les répartitions entre postes",
    "HEURES": "les heures maximum du mois", "SEMAINE": "les 50 h par semaine des remplaçants",
    "PERSONNES": "les particularités des personnes",
}


def blocage(code: str) -> str:
    return f"En relâchant « {FAMILLES.get(code, code)} », un planning devient possible."


# ---------------------------------------------------------------------------------------- cases à la main
def changer_case(s: Session, maison: Maison, m: Mois, qui: str, personne_id: int, jour: int,
                 poste_id: int | None, debut: int | None = None, fin: int | None = None,
                 pause: int | None = None, verrouiller: bool | None = None) -> dict:
    """Met une case à la main (ou la vide). Le plan est gardé même avec une faute, qu'on affiche ; la validation reste bloquée."""
    t = traducteur(s, maison, m)
    plan = copy.deepcopy(m.plan or {"cases": [], "manques": []})
    avant = instantane(m)
    ancienne = next((c for c in plan["cases"] if c["personne"] == personne_id and c["jour"] == jour), None)
    plan["cases"] = [c for c in plan["cases"] if not (c["personne"] == personne_id and c["jour"] == jour)]
    libelle = ""
    p = next(x for x in t.personnes if x.id == personne_id)
    if poste_id is not None or (debut is not None and fin is not None):
        po = next((x for x in t.postes if x.id == poste_id), None)
        c = {"jour": jour, "personne": personne_id, "poste": poste_id}
        if po:
            c["compte"] = po.compte
        if debut is not None and fin is not None:
            fin_ = fin if fin > debut else fin + 1440
            c.update({"debut": debut, "fin": fin_, "compte": max(0, fin_ - debut - (pause or 0))})
            if po and (debut, fin_, c["compte"]) == (po.debut, po.fin, po.compte):
                c = {"jour": jour, "personne": personne_id, "poste": poste_id, "compte": po.compte}
        plan["cases"].append(c)
        libelle = f"{p.nom_complet} : {po.symbole if po else 'horaire spécial'} le {jour}"
    else:
        libelle = f"{p.nom_complet} : jour libre le {jour}"
    plan["cases"].sort(key=lambda c: (c["jour"], c["personne"]))
    plan["manques"] = t.manques_calcules(plan)
    m.plan = plan
    if verrouiller is not None:
        vs = [v for v in (m.verrous or []) if not (v["personne"] == personne_id and v["jour"] == jour)]
        if verrouiller:
            vs.append({"personne": personne_id, "jour": jour})
        m.verrous = vs
    if m.etat == "valide":
        m.etat = "brouillon"
        m.valide_le = None
    changement = {"personne": personne_id, "jour": jour, "avant": ancienne.get("poste") if ancienne else None,
                  "apres": poste_id}
    noter(s, m, qui, libelle, avant, [changement] if (changement["avant"] != changement["apres"]) else [])
    return changement


def verrouiller(m: Mois, cles: list[dict], valeur: bool):
    vs = {(v["personne"], v["jour"]) for v in (m.verrous or [])}
    for c in cles:
        k = (c["personne"], c["jour"])
        if valeur:
            vs.add(k)
        else:
            vs.discard(k)
    m.verrous = [{"personne": a, "jour": b} for a, b in sorted(vs)]


def essayer_case(s: Session, maison: Maison, m: Mois, personne_id: int, jour: int, poste_id: int | None) -> dict:
    """Dit tout de suite si un changement est permis, et sinon quelle règle bloque, sans rien enregistrer."""
    t = traducteur(s, maison, m)
    ph = Phrases(t)
    plan = copy.deepcopy(m.plan or {"cases": [], "manques": []})
    res_avant, _ = controle(t, plan)
    plan["cases"] = [c for c in plan["cases"] if not (c["personne"] == personne_id and c["jour"] == jour)]
    if poste_id is not None:
        po = next(x for x in t.postes if x.id == poste_id)
        plan["cases"].append({"jour": jour, "personne": personne_id, "poste": poste_id, "compte": po.compte})
    res, _ = controle(t, plan)
    cle = lambda f: (f["code"], f.get("personne"), f.get("jour"), f.get("detail"))      # noqa: E731
    deja = {cle(f) for f in res_avant["fautes"]}
    nouvelles = [ph.faute(f) for f in res["fautes"] if cle(f) not in deja and f["code"] != "M1"]
    return {"permis": not nouvelles, "fautes": nouvelles}


# ---------------------------------------------------------------------------------------- modifications
def _semaine_de(t: Traducteur, jour: int) -> int:
    wd1 = calendar.weekday(t.m.annee, t.m.mois, 1)
    return (wd1 + jour - 1) // 7


def proposer(s: Session, maison: Maison, m: Mois, genre: str, donnees: dict) -> dict:
    """
    Applique la modification à une copie du mois et cherche les 3 meilleures réparations.
    Rien n'est enregistré : la personne qui planifie choisit ensuite une solution.
    """
    if not m.plan:
        raise ErreurMetier("Ce mois n'a pas encore de planning : générez-le d'abord.")
    copie = Mois(id=m.id, maison_id=m.maison_id, annee=m.annee, mois=m.mois, a_faire_100=m.a_faire_100,
                 saisies=copy.deepcopy(m.saisies or {}), exceptions=copy.deepcopy(m.exceptions or []),
                 plan=copy.deepcopy(m.plan), verrous=copy.deepcopy(m.verrous or []), infos={}, etat=m.etat)
    t0 = traducteur(s, maison, m)
    titre, touchees = appliquer_modification(t0, copie, genre, donnees)
    t = traducteur(s, maison, copie)
    ph = Phrases(t)
    pb = t.probleme(copie.plan, copie.verrous)
    plan_avant = t.plan_vers_moteur(copie.plan)
    # Les remplaçants d'abord : un fixe n'est déplacé que si aucun remplaçant ne peut (demande de Momo, 20/12/2026).
    # Une absence sur un poste qu'on remplace mais « peut rester vide » (jamais d'intérim) : l'équipe d'abord.
    a_couvrir = []
    for x in donnees.get("_retirees", []):
        po = next((q for q in t.postes if q.id == x.get("poste")), None)
        if po is not None and x.get("remplace") is not False and po.interim == "vide_permis" and po.id in t.besoin_de_poste:
            a_couvrir.append([t.besoin_de_poste[po.id], int(x["jour"])])
    # On en demande 6 pour en garder 3 qui disent vraiment des choses différentes.
    solutions = appeler(maison, "reparer", {"probleme": pb, "plan": plan_avant, "solutions": 6, "temps": 12,
                                            "max_changements": donnees.get("max_changements", 6),
                                            "remplacants_dabord": True,
                                            **({"a_couvrir": a_couvrir} if a_couvrir else {})}, delai=60)
    res_avant, _ = controle(t0, m.plan)
    compteurs_avant = res_avant["compteurs"]
    interim_avant = sum(x["nombre"] for x in t0.manques_calcules(m.plan))
    sorties = []
    vus = set()
    for i, sol in enumerate(solutions):
        plan_db = t.fusionner_details(t.plan_vers_db(sol), copie.plan)
        res, _ = controle(t, plan_db)
        changements = []
        for ch in sol.get("changements", []):
            p = t.pers_de[ch["personne"]]
            changements.append({"personne": p.id, "nom": p.nom_complet, "jour": ch["jour"],
                                "date": ph.date(ch["jour"], court=True),
                                "avant": ph.poste(ch["avant"]) if ch["avant"] is not None else None,
                                "apres": ph.poste(ch["apres"]) if ch["apres"] is not None else None})
        # cases retirées d'office (absent) : elles sont dans le plan d'avant, pas dans le nouveau
        effets = effets_heures(t, compteurs_avant, res["compteurs"], {c["personne"] for c in changements})
        phrases = resume_solution(t, ph, genre, donnees, m.plan, plan_db)
        interim_plus = sum(x["nombre"] for x in plan_db["manques"]) - interim_avant
        # Deux solutions qui donnent le même résultat : on garde seulement celle qui change le moins de cases.
        cle = (tuple(phrases), interim_plus, len(res["fautes"]))
        if cle in vus:
            continue
        vus.add(cle)
        if len(sorties) == 3:
            break
        sorties.append({"rang": len(sorties) + 1, "source": i, "phrases": phrases, "interim_plus": interim_plus,
                        "changements": changements, "interim": sol.get("interim", 0),
                        "manques": [{**x, "symbole": ph.poste(t.num_poste[x["poste"]]), "date": ph.date(x["jour"], court=True)}
                                    for x in plan_db["manques"] if x["jour"] in touchees or not touchees],
                        "fautes": len(res["fautes"]), "effets": effets, "plan": plan_db,
                        "optimal": sol.get("optimal", False), "duree": sol.get("duree")})
    # Si rien n'a besoin de bouger, c'est la seule réponse utile.
    if sorties and not sorties[0]["changements"] and sorties[0]["fautes"] == 0 and sorties[0]["interim_plus"] <= 0:
        sorties = sorties[:1]
    return {"titre": titre, "genre": genre, "donnees": donnees, "solutions": sorties,
            "saisies": copie.saisies, "exceptions": copie.exceptions, "verrous": copie.verrous,
            "cases_retirees": donnees.get("_retirees", [])}


def resume_solution(t: Traducteur, ph: Phrases, genre: str, d: dict, plan_avant: dict, plan_apres: dict) -> list[str]:
    """Une solution dite en phrases simples : qui fait quoi, pour la demande elle-même (pas les cases à côté)."""
    def sur(plan, jour, poste_id):
        return [c["personne"] for c in plan["cases"] if c["jour"] == jour and c.get("poste") == poste_id]

    def nom(pid):
        return next((x.nom_complet for x in t.personnes if x.id == pid), "?")

    phrases = []
    if genre == "rdv":
        jour, poste_id = sorted(int(x) for x in d["jours"])[0], int(d["poste"])
        sym = next(x.symbole for x in t.postes if x.id == poste_id)
        choisis = [int(i) for i in d.get("personnes", [])]
        tient = [i for i in sur(plan_apres, jour, poste_id) if i in choisis]
        deja = [i for i in sur(plan_avant, jour, poste_id) if i in choisis]
        if tient and tient == deja:
            phrases.append(f"{nom(tient[0])} est déjà sur le {sym} le {ph.date(jour)}. Rien ne change.")
        elif tient:
            phrases.append(f"{nom(tient[0])} tient le {sym} le {ph.date(jour)}.")
        else:
            phrases.append(f"Aucune des personnes choisies ne peut tenir le {sym} le {ph.date(jour)}.")
        if d.get("tous") and len(choisis) > 1:
            la = {c["personne"] for c in plan_apres["cases"] if c["jour"] == jour}
            autres = [nom(i) for i in choisis if i in la and i not in tient]
            if autres:
                phrases.append(f"{' et '.join(autres)} {'travaille' if len(autres) == 1 else 'travaillent'} aussi ce jour-là.")
            manquent = [nom(i) for i in choisis if i not in la]
            if manquent:
                phrases.append(f"{' et '.join(manquent)} ne peut pas être là ce jour-là.")
    elif genre == "absent":
        for r in d.get("_retirees", []):
            if r.get("poste") is None:
                continue
            quoi = f"Le {r['symbole']} du {ph.date(r['jour'])}"
            if r.get("remplace") is False:
                phrases.append(f"{quoi} n'est pas remplacé, il reste vide (c'est votre réglage pour ce poste).")
                continue
            avant = set(sur(plan_avant, r["jour"], r["poste"]))
            nouveaux = [i for i in sur(plan_apres, r["jour"], r["poste"]) if i not in avant]
            if nouveaux:
                x = next(q for q in t.personnes if q.id == nouveaux[0])
                phrases.append(f"{quoi} : {x.nom_complet} le reprend ({'remplaçant' if x.statut != 'fixe' else 'fixe'}).")
            else:
                po = next((q for q in t.postes if q.id == r["poste"]), None)
                if po is not None and po.interim == "vide_permis":
                    phrases.append(f"{quoi} : personne de l'équipe ne peut, il reste vide (jamais d'intérim sur ce poste).")
                elif po is not None and po.interim == "jamais":
                    phrases.append(f"{quoi} : personne de l'équipe ne peut, et ce poste ne va jamais à l'intérim. À régler à la main.")
                else:
                    phrases.append(f"{quoi} : personne de l'équipe ne peut, il est à demander à l'intérim.")
    # Ce qui bouge autour : un poste qui n'a plus personne, ou qui n'a plus besoin d'intérim. Sans cela on ne sait pas
    # « qui reprend » le poste d'une personne déplacée.
    deja_dit = {(r.get("poste"), r.get("jour")) for r in d.get("_retirees", [])}
    avant = {(x["poste"], x["jour"]): x["nombre"] for x in t.manques_calcules(plan_avant)}
    apres = {(x["poste"], x["jour"]): x["nombre"] for x in t.manques_calcules(plan_apres)}
    for (pid, jour) in sorted(set(avant) | set(apres), key=lambda k: (k[1], k[0])):
        if (pid, jour) in deja_dit:
            continue
        sym = next((x.symbole for x in t.postes if x.id == pid), "?")
        if apres.get((pid, jour), 0) > avant.get((pid, jour), 0):
            phrases.append(f"Le {sym} du {ph.date(jour)} n'a plus personne de l'équipe : il est à demander à l'intérim.")
        elif apres.get((pid, jour), 0) < avant.get((pid, jour), 0):
            phrases.append(f"Le {sym} du {ph.date(jour)} n'a plus besoin de l'intérim : l'équipe le tient.")
    return phrases


def effets_heures(t: Traducteur, avant: dict, apres: dict, ids: set[int]) -> list[dict]:
    sortie = []
    for pid in sorted(ids):
        n = t.num_pers[pid]
        p = t.pers_de[n]
        a = (avant.get(n) or avant.get(str(n)) or {}).get("minutes", 0)
        b = (apres.get(n) or apres.get(str(n)) or {}).get("minutes", 0)
        o = t.objectifs[pid]
        e = {"personne": pid, "nom": p.nom_complet, "statut": p.statut, "taux": p.taux, "avant": a, "apres": b,
             "du": o.du, "cible": o.cible}
        if p.statut == "remplacant":
            sem_b = (apres.get(n) or apres.get(str(n)) or {}).get("minutes_semaine", {})
            e["semaine_max"] = max(sem_b.values(), default=0)
            e["quota_apres"] = (o.quota_reste or 0) - b
            e["volume"] = p.volume_mois
        sortie.append(e)
    return sortie


def appliquer_modification(t: Traducteur, m: Mois, genre: str, d: dict) -> tuple[str, set[int]]:
    """Change la copie du mois selon la modification. Rend le titre et les jours touchés."""
    ph = Phrases(t)
    jours = sorted({int(x) for x in d.get("jours", [])})
    if not jours:
        raise ErreurMetier("Choisissez au moins un jour.")
    if genre == "absent":
        pid = int(d["personne"])
        p = next(x for x in t.personnes if x.id == pid)
        sa = dict((m.saisies or {}).get(str(pid), {}))
        credit = 0
        retirees = []
        gardees = []
        for c in m.plan["cases"]:
            if c["personne"] == pid and c["jour"] in jours:
                credit += c.get("compte", 0)
                retirees.append({"jour": c["jour"], "poste": c.get("poste")})
            else:
                gardees.append(c)
        m.plan = {**m.plan, "cases": gardees}
        # Un poste qui « ne se remplace pas » (VOD, admin, colloque) : ce jour-là il en faut un de moins,
        # donc personne n'est déplacé pour le tenir et il n'apparaît pas en intérim.
        par_id = {x.id: x for x in t.postes}
        exceptions = list(m.exceptions or [])
        for r in retirees:
            po = par_id.get(r["poste"])
            r["remplace"] = bool(po.se_remplace) if po is not None else True
            if po is None or r["remplace"]:
                continue
            voulu = t.nombre_voulu(po, r["jour"])
            if voulu > 0:
                exceptions = [e for e in exceptions if not (e.get("genre", "besoin") == "besoin"
                                                            and e.get("poste") == po.id and e.get("jour") == r["jour"])]
                exceptions.append({"genre": "besoin", "poste": po.id, "jour": r["jour"], "nombre": voulu - 1})
        m.exceptions = exceptions
        m.verrous = [v for v in (m.verrous or []) if not (v["personne"] == pid and v["jour"] in jours)]
        sa["arrets"] = sorted(set(sa.get("arrets", [])) | set(jours))
        sa["credit_absent"] = int(sa.get("credit_absent", 0)) + credit       # M13 : heures prévues comptées faites
        sa["requis"] = [r for r in sa.get("requis", []) if int(r["jour"]) not in jours]
        m.saisies = {**(m.saisies or {}), str(pid): sa}
        d["_retirees"] = [{**r, "symbole": next((x.symbole for x in t.postes if x.id == r["poste"]), "?"),
                           "date": ph.date(r["jour"], court=True)} for r in retirees]
        return f"Absent : {p.nom_complet}, {texte_jours(ph, jours)}", set(jours)
    if genre == "besoin":
        poste_id, nombre = int(d["poste"]), int(d["nombre"])
        po = next(x for x in t.postes if x.id == poste_id)
        ex = [e for e in (m.exceptions or []) if not (e.get("genre", "besoin") == "besoin" and e["poste"] == poste_id
                                                       and e["jour"] in jours)]
        for j in jours:
            ex.append({"genre": "besoin", "poste": poste_id, "jour": j, "nombre": nombre})
        m.exceptions = ex
        # Si le besoin baisse, les personnes en trop sur ce poste sont libérées (le moteur décide qui).
        for j in jours:
            sur = [c for c in m.plan["cases"] if c["jour"] == j and c.get("poste") == poste_id]
            for c in sur[nombre:]:
                m.plan["cases"].remove(c)
        quoi = "personne" if nombre == 0 else f"{nombre} personne{'s' if nombre > 1 else ''}"
        return f"Changement de besoin : {po.symbole}, {quoi}, {texte_jours(ph, jours)}", set(jours)
    if genre == "presence":
        jour = jours[0]
        if d.get("personne"):
            pid = int(d["personne"])
            p = next(x for x in t.personnes if x.id == pid)
            sa = dict((m.saisies or {}).get(str(pid), {}))
            postes = [int(x) for x in d.get("postes", [])]
            sa["requis"] = [r for r in sa.get("requis", []) if int(r["jour"]) != jour] + [{"jour": jour, "postes": postes}]
            m.saisies = {**(m.saisies or {}), str(pid): sa}
            return f"Présence requise : {p.nom_complet}, {ph.date(jour)}", {jour}
        poste_id = int(d["poste"])
        po = next(x for x in t.postes if x.id == poste_id)
        if not any(poste_id in (x.referent or []) for x in t.personnes):
            raise ErreurMetier(f"Personne n'est encore référent(e) de {po.symbole} : cochez-le dans la fiche de l'équipe.")
        m.exceptions = [e for e in (m.exceptions or []) if not (e.get("genre") == "reserve" and e["poste"] == poste_id
                                                                 and e["jour"] == jour)]
        m.exceptions.append({"genre": "reserve", "poste": poste_id, "jour": jour})
        return f"Présence requise : une personne de référence de {po.symbole}, {ph.date(jour)}", {jour}
    if genre == "rdv":
        # Un rendez-vous : ce jour-là, l'accompagnement est tenu par une des personnes choisies (ou elles sont toutes là).
        # Jamais de motif : seulement le jour, l'heure, le poste et les personnes.
        jour = jours[0]
        poste_id = int(d["poste"])
        po = next(x for x in t.postes if x.id == poste_id)
        qui = [x for x in t.personnes if x.id in {int(i) for i in d.get("personnes", [])}]
        if not qui:
            raise ErreurMetier("Choisissez au moins une personne qui peut accompagner.")
        pas = [x.prenom for x in qui if poste_id not in (x.postes or [])]
        if pas:
            raise ErreurMetier(f"{', '.join(pas)} ne fait pas le poste {po.symbole}. Cochez-le dans sa fiche, ou choisissez quelqu'un d'autre.")
        tous = bool(d.get("tous")) and len(qui) > 1
        sorte = "colloque" if d.get("sorte") == "colloque" else "rdv"     # colloque pour un seul résident, ou rendez-vous
        heure = str(d.get("heure") or "")[:5]
        heure = heure if len(heure) == 5 and heure[2] == ":" and heure.replace(":", "").isdigit() else ""
        m.exceptions = [e for e in (m.exceptions or []) if not (e.get("genre") == "reserve" and e["poste"] == poste_id
                                                                 and e["jour"] == jour)]
        m.exceptions.append({"genre": "reserve", "poste": poste_id, "jour": jour, "personnes": [x.id for x in qui],
                             "rdv": True, "tous": tous, "heure": heure, "sorte": sorte})
        if tous:
            saisies = dict(m.saisies or {})
            for x in qui:
                sa = dict(saisies.get(str(x.id), {}))
                if not any(int(r["jour"]) == jour for r in sa.get("requis", [])):
                    sa["requis"] = list(sa.get("requis", [])) + [{"jour": jour, "postes": [], "rdv": True}]
                saisies[str(x.id)] = sa
            m.saisies = saisies
        noms = (" et " if tous else " ou ").join(x.prenom for x in qui)
        return f"{'Colloque pour un résident' if sorte == 'colloque' else 'Rendez-vous'} : {po.symbole}, {ph.date(jour)}{', ' + (heure[:2].lstrip('0') or '0') + ' h' + ('' if heure[3:] == '00' else ' ' + heure[3:]) if heure else ''}, avec {noms}", {jour}
    raise ErreurMetier("Modification inconnue.")


def texte_jours(ph: Phrases, jours: list[int]) -> str:
    if len(jours) == 1:
        return ph.date(jours[0])
    if jours == list(range(jours[0], jours[-1] + 1)):
        return f"du {ph.date(jours[0])} au {ph.date(jours[-1])}"
    return ", ".join(ph.date(j, court=True) for j in jours)


def valider_solution(s: Session, maison: Maison, m: Mois, qui: str, proposition: dict, rang: int) -> dict:
    sol = next((x for x in proposition["solutions"] if x["rang"] == rang), None)
    if sol is None:
        raise ErreurMetier("Solution introuvable.")
    avant = instantane(m)
    ancien_plan = m.plan
    m.saisies, m.exceptions, m.verrous = proposition["saisies"], proposition["exceptions"], proposition["verrous"]
    m.plan = sol["plan"]
    if m.etat == "valide":
        m.etat = "brouillon"
        m.valide_le = None
    liste = liste_tipee(s, maison, m, ancien_plan, m.plan)
    if proposition.get("genre") == "absent":
        liste["mail"] = mail_absence(s, maison, m, proposition.get("donnees") or {}, ancien_plan)
    noter(s, m, qui, proposition["titre"], avant, liste["changements"])
    return liste


def mail_absence(s: Session, maison: Maison, m: Mois, donnees: dict, plan_avant: dict | None) -> dict:
    """
    Le mail du besoin, tout prêt, quand quelqu'un est absent : qui, quels jours, et ce qu'il faut demander à l'intérim
    (poste et horaire). Jamais de motif. BDM n'envoie rien : la personne qui planifie l'ouvre dans sa messagerie.
    """
    t = traducteur(s, maison, m)
    ph = Phrases(t)
    p = next((x for x in maison.personnes if x.id == donnees.get("personne")), None)
    jours = sorted(int(j) for j in donnees.get("jours") or [])
    avant = {(x["poste"], x["jour"]): x["nombre"] for x in t.manques_calcules(plan_avant or {"cases": []})}
    besoins = []
    for x in sorted(t.manques_calcules(m.plan or {"cases": []}), key=lambda x: (x["jour"], x["poste"])):
        plus = x["nombre"] - avant.get((x["poste"], x["jour"]), 0)
        po = next((q for q in t.postes if q.id == x["poste"]), None)
        if plus > 0 and po is not None:
            deb, fin, _ = t.horaire_case({"poste": po.id, "jour": x["jour"]})
            besoins.append({"jour": x["jour"], "date": ph.date(x["jour"]), "symbole": po.symbole, "nombre": plus,
                            "horaire": f"{horaire(deb)}-{horaire(fin)}"})
    if not jours:
        quand = ""
    elif jours == list(range(jours[0], jours[-1] + 1)) and len(jours) > 1:
        quand = f"du {jours[0]} au {ph.date(jours[-1])}"
    else:
        quand = "le " + ", ".join(str(j) for j in jours[:-1]) + (" et " if len(jours) > 1 else "") + ph.date(jours[-1])
    prenom = p.prenom if p else "Une personne"
    lignes = [f"Bonjour,", "", f"{prenom} est absent(e) {quand} ({maison.nom})."]
    if besoins:
        lignes += ["", "Nous avons besoin d'un remplacement :"]
        lignes += [f"- {b['date']} : {b['symbole']}, {b['horaire']}" + (f" ({b['nombre']} personnes)" if b["nombre"] > 1 else "")
                   for b in besoins]
        lignes += ["", "Merci de nous dire qui peut venir."]
    else:
        lignes += ["", "L'équipe couvre ces jours-là : il n'y a pas de remplacement à demander."]
    lignes += ["", "Meilleures salutations"]
    d = reglages(maison).get("destinataires_absence") or {}
    a = [str(d.get(k) or "").strip() for k in ("interim", "coordinateur", "responsable")]
    return {"destinataires": [x for x in a if x], "manquent": [n for n, x in zip(("intérim", "coordinateur", "responsable"), a) if not x],
            "sujet": f"{maison.nom} : absence {quand}" + (f", {sum(b['nombre'] for b in besoins)} remplacement(s) à trouver" if besoins else ""),
            "texte": "\n".join(lignes), "besoins": besoins}


# ---------------------------------------------------------------------------------------- tipee
def liste_tipee(s: Session, maison: Maison, m: Mois, plan_avant: dict | None, plan_apres: dict) -> dict:
    """Les cases à changer dans tipee, et seulement celles-là, avec un message prêt pour chaque personne."""
    t = traducteur(s, maison, m)
    ph = Phrases(t)
    a = {(c["personne"], c["jour"]): c for c in (plan_avant or {}).get("cases", [])}
    b = {(c["personne"], c["jour"]): c for c in plan_apres.get("cases", [])}
    changements = []
    for cle in sorted(set(a) | set(b), key=lambda k: (k[1], k[0])):
        ca, cb = a.get(cle), b.get(cle)
        if ca and cb and ca.get("poste") == cb.get("poste") and ca.get("compte") == cb.get("compte"):
            continue
        pid, jour = cle
        p = next((x for x in maison.personnes if x.id == pid), None)
        if p is None:
            continue
        sym = lambda c: next((x.symbole for x in t.postes if x.id == c.get("poste")), "horaire spécial") if c else None  # noqa: E731
        changements.append({"personne": pid, "nom": p.nom_complet, "prenom": p.prenom, "jour": jour,
                            "date": ph.date(jour, court=True), "avant": sym(ca), "apres": sym(cb),
                            "horaire": horaire_case(t, cb) if cb else None})
    messages = []
    for pid in sorted({c["personne"] for c in changements}):
        mes = [c for c in changements if c["personne"] == pid]
        p = next(x for x in maison.personnes if x.id == pid)
        demandes = [f"{c['apres']} le {ph.date(c['jour'])}, {c['horaire']}" for c in mes if c["apres"]]
        liberes = [ph.date(c["jour"]) for c in mes if not c["apres"]]
        texte = f"Bonjour {p.prenom},"
        if demandes:
            texte += " peux-tu faire " + " et ".join(demandes) + " ?"
        if liberes:
            texte += (" tu es libéré(e) le " if not demandes else " Tu es libéré(e) en échange le ") + " et le ".join(liberes) + "."
        texte += " Merci !"
        messages.append({"personne": pid, "nom": p.nom_complet, "texte": texte})
    return {"changements": changements, "messages": messages}


def horaire_case(t: Traducteur, c: dict) -> str:
    deb, fin, _ = t.horaire_case(c)
    return f"{horaire(deb)}-{horaire(fin)}"


# ---------------------------------------------------------------------------------------- valider le mois
def valider_mois(s: Session, maison: Maison, m: Mois, qui: str) -> dict:
    if not m.plan:
        raise ErreurMetier("Il n'y a pas encore de planning à valider.")
    t = traducteur(s, maison, m)
    res, _ = controle(t, m.plan)
    if res["fautes"]:
        raise ErreurMetier(f"Le planning a encore {len(res['fautes'])} faute(s) : il ne peut pas être validé.")
    avant = instantane(m)
    m.etat = "valide"
    m.valide_le = maintenant()
    noter(s, m, qui, "Planning validé", avant)
    return {"ok": True}


# ---------------------------------------------------------------------------------------- pourquoi
def pourquoi(s: Session, maison: Maison, m: Mois, jour: int, personne_id: int | None = None,
             poste_id: int | None = None) -> dict:
    t = traducteur(s, maison, m)
    ph = Phrases(t)
    plan = m.plan or {"cases": [], "manques": []}
    if personne_id is not None:
        p = next(x for x in t.personnes if x.id == personne_id)
        c = next((x for x in plan["cases"] if x["personne"] == personne_id and x["jour"] == jour), None)
        o = t.objectifs[personne_id]
        res, _ = controle(t, plan)
        n = t.num_pers[personne_id]
        minutes = (res["compteurs"].get(n) or res["compteurs"].get(str(n)) or {}).get("minutes", 0)
        sa = saisie(m, p)
        bloque = any(v["personne"] == personne_id and v["jour"] == jour for v in (m.verrous or []))
        if c is None:
            if jour in sa.get("vacances", []):
                return {"texte": f"{p.nom_complet} est en vacances le {ph.date(jour)}."}
            if jour in sa.get("arrets", []) or jour in sa.get("absences", []):
                return {"texte": f"{p.nom_complet} est absent(e) le {ph.date(jour)}."}
            raisons = []
            prec = next((x for x in plan["cases"] if x["personne"] == personne_id and x["jour"] == jour - 1), None)
            if minutes >= o.maximum - 8 * H:
                raisons.append(f"{hm(minutes)} prévues sur un maximum de {hm(o.maximum)}")
            if prec:
                raisons.append("la veille travaillée")
            return {"texte": f"{p.nom_complet} est libre le {ph.date(jour)}"
                             + (f" ({', '.join(raisons)})." if raisons else ".")}
        po = next((x for x in t.postes if x.id == c.get("poste")), None)
        morceaux = []
        if bloque:
            morceaux.append("la case est bloquée à la main")
        if po:
            morceaux.append(f"{p.prenom} sait faire {po.symbole}")
        if p.statut == "fixe" and o.du is not None:
            morceaux.append(f"{hm(minutes)} prévues pour un objectif de {hm(o.cible)} (dû {hm(o.du)})")
        else:
            morceaux.append(f"{hm(minutes)} prévues pour un volume habituel de {hm(p.volume_mois)}")
        prec = next((x for x in plan["cases"] if x["personne"] == personne_id and x["jour"] == jour - 1), None)
        if prec:
            _, fin_v, _ = t.horaire_case(prec)
            deb, _, _ = t.horaire_case(c)
            morceaux.append(f"{hm(1440 + deb - fin_v)} de repos depuis la veille")
        else:
            morceaux.append("repos la veille")
        if po and personne_id and po.id in (p.referent or []):
            morceaux.append(f"{p.prenom} est une personne de référence de {po.symbole}")
        return {"texte": f"{p.nom_complet} est sur {po.symbole if po else 'un horaire spécial'} le {ph.date(jour)} : "
                         + ", ".join(morceaux) + "."}
    # case à remplacer
    if poste_id not in t.besoin_de_poste:
        return {"texte": "Ce poste n'a pas de besoin ce jour-là."}
    pb = t.probleme(plan)
    plan_n = t.plan_vers_moteur({**plan, "manques": t.manques_calcules(plan)})
    res = appeler(maison, "pourquoi", {"probleme": pb, "plan": plan_n, "jour": jour, "besoin": t.besoin_de_poste[poste_id]})
    po = next(x for x in t.postes if x.id == poste_id)
    lignes = []
    for r in res:
        p = t.pers_de[r["personne"]]
        if po.id not in (p.postes or []):
            continue
        codes = r.get("raisons", [])
        if not codes:
            lignes.append({"personne": p.id, "nom": p.nom_complet, "raison": "pourrait le tenir (le moteur a préféré "
                           "garder une règle plus haute dans l'ordre des priorités)", "libre": True})
            continue
        if codes == ["DEJA_EN_POSTE"]:
            raison = f"déjà sur {ph.poste(r['poste_tenu'])} ce jour-là"
        else:
            raison = ", ".join(ph.raison_courte(c, r.get("details", [])) for c in codes)
        lignes.append({"personne": p.id, "nom": p.nom_complet, "raison": raison, "libre": False})
    texte = (f"{po.symbole} le {ph.date(jour)} est à remplacer : personne de disponible ne peut le tenir sans "
             f"enfreindre une règle." if not any(x["libre"] for x in lignes)
             else f"{po.symbole} le {ph.date(jour)} est à remplacer.")
    return {"texte": texte, "personnes": lignes}
