# -*- coding: utf-8 -*-
"""Les calculs longs tournent en arrière-plan ; la page interroge leur état toutes les secondes."""
from __future__ import annotations

import logging
import traceback
from concurrent.futures import ThreadPoolExecutor

from .base import Travail, session

journal = logging.getLogger("planning.travaux")
_pool = ThreadPoolExecutor(max_workers=2)

INATTENDU = "Le calcul a rencontré un problème inattendu. Réessayez."
INTERROMPU = "Le calcul a été interrompu parce que l'appli a redémarré. Relancez-le."
TROP_LONG = "Le calcul a pris beaucoup trop de temps, il a été arrêté. Réessayez."
ARRETE = "Calcul arrêté."


def _etat(tid: int) -> str | None:
    with session() as s:
        t = s.get(Travail, tid)
        return t.etat if t else None


def en_cours(tid: int) -> bool:
    """Le calcul n'a pas été arrêté (à regarder entre deux étapes d'un long calcul)."""
    return _etat(tid) == "en_cours"


def avancer(tid: int, info: dict) -> None:
    """Note où en est un long calcul (lu par la page pendant qu'elle attend)."""
    with session() as s:
        t = s.get(Travail, tid)
        if t and t.etat == "en_cours":
            t.resultat = info
            s.commit()


def _finir(s, tid: int, erreur: str) -> None:
    t = s.get(Travail, tid)
    if t and t.etat == "en_cours":
        t.etat, t.erreur = "erreur", erreur


def reprendre_au_demarrage() -> None:
    """Un calcul vit dans le programme : après un redémarrage, ceux restés « en cours » ne finiront jamais."""
    with session() as s:
        for t in s.query(Travail).filter(Travail.etat == "en_cours"):
            t.etat, t.erreur = "erreur", INTERROMPU
        s.commit()


def arreter(s, t: Travail, erreur: str = ARRETE) -> None:
    """La page n'attend plus ; le calcul finira tout seul dans son coin et son résultat sera jeté."""
    if t.etat == "en_cours":
        t.etat, t.erreur = "erreur", erreur
        s.commit()


def trop_long(t: Travail, ecoule: float) -> bool:
    return t.etat == "en_cours" and ecoule > 3 * t.duree_prevue + 120


def lancer(maison_id: int, mois_id: int | None, genre: str, duree: int, fonction, avec_numero: bool = False) -> int:
    """
    `fonction(s)` reçoit une session et rend le résultat (un dict) ; elle peut lever ErreurMetier.
    Avec `avec_numero`, elle reçoit aussi le numéro du calcul : `fonction(s, tid)` (pour `avancer` et `en_cours`).
    """
    with session() as s:
        t = Travail(maison_id=maison_id, mois_id=mois_id, genre=genre, duree_prevue=duree)
        s.add(t)
        s.commit()
        tid = t.id

    def tourner():
        from .service import ErreurMetier
        with session() as s:
            try:
                res = fonction(s, tid) if avec_numero else fonction(s)
                if _etat(tid) != "en_cours":    # arrêté pendant le calcul : on ne garde rien
                    s.rollback()
                    return
                s.commit()
                t = s.get(Travail, tid)
                t.etat, t.resultat = "fini", res
            except ErreurMetier as e:
                s.rollback()
                _finir(s, tid, str(e))
            except Exception:                   # noqa: BLE001
                s.rollback()
                journal.error("Calcul %s en erreur :\n%s", tid, traceback.format_exc())
                _finir(s, tid, INATTENDU)
            s.commit()

    _pool.submit(tourner)
    return tid
