# -*- coding: utf-8 -*-
"""Les calculs longs tournent en arrière-plan ; la page interroge leur état toutes les secondes."""
from __future__ import annotations

import logging
import traceback
from concurrent.futures import ThreadPoolExecutor

from .base import Travail, session

journal = logging.getLogger("planning.travaux")
_pool = ThreadPoolExecutor(max_workers=2)


def lancer(maison_id: int, mois_id: int | None, genre: str, duree: int, fonction) -> int:
    """`fonction(s)` reçoit une session et rend le résultat (un dict) ; elle peut lever ErreurMetier."""
    with session() as s:
        t = Travail(maison_id=maison_id, mois_id=mois_id, genre=genre, duree_prevue=duree)
        s.add(t)
        s.commit()
        tid = t.id

    def tourner():
        from .service import ErreurMetier
        with session() as s:
            try:
                res = fonction(s)
                s.commit()
                t = s.get(Travail, tid)
                t.etat, t.resultat = "fini", res
            except ErreurMetier as e:
                s.rollback()
                t = s.get(Travail, tid)
                t.etat, t.erreur = "erreur", str(e)
            except Exception:                   # noqa: BLE001
                s.rollback()
                journal.error("Calcul %s en erreur :\n%s", tid, traceback.format_exc())
                t = s.get(Travail, tid)
                t.etat, t.erreur = "erreur", "Le calcul a rencontré un problème inattendu."
            s.commit()

    _pool.submit(tourner)
    return tid
