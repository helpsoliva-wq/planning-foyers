# -*- coding: utf-8 -*-
"""
Le rythme d'un remplaçant sur l'année.

Le quota se compte sur l'année (par exemple 155 h × 12 = 1 860 h). Une semaine ou un mois chargé
est permis, tant que l'année tient. Si la personne va trop vite, l'appli baisse le plafond des mois
qui restent, pour qu'elle arrive au 31 décembre sans devoir s'arrêter avant.

Tout est en minutes entières.
"""
from __future__ import annotations


def plafond_du_mois(quota_annee: int, deja_fait: int, mois_restants, volume_voulu: int | None = None) -> dict:
    """
    quota_annee   : minutes permises sur l'année ;
    deja_fait     : minutes déjà faites depuis le 1er janvier (mois en cours non compris) ;
    mois_restants : mois que la personne compte encore travailler cette année, mois en cours compris
                    (9 si elle prévoit 3 mois sans travailler ; une fraction est permise, par exemple
                    8,5 si un des mois est à moitié en vacances) ;
    volume_voulu  : ce qu'elle aimerait faire ce mois.

    Rend le plafond du mois, et un message à afficher : "ok", "attention" ou "plafonne".
    """
    if mois_restants < 1:
        raise ValueError("il faut au moins un mois restant")
    reste = max(0, quota_annee - deja_fait)
    rythme = reste // mois_restants                      # ce qui permet de tenir jusqu'à la fin de l'année
    plafond = rythme if volume_voulu is None else min(volume_voulu, rythme)
    if volume_voulu is not None and volume_voulu > rythme:
        message = "plafonne"                             # elle voulait plus : on lui impose le rythme
    elif reste < quota_annee * mois_restants // 12:
        message = "attention"                            # en avance sur le quota, mais son volume tient encore
    else:
        message = "ok"
    return {"plafond": plafond, "rythme": rythme, "reste_annee": reste, "message": message}
