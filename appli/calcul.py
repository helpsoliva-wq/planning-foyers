# -*- coding: utf-8 -*-
"""
La porte vers le calcul. Tout passe par ici : la garde de l'anonymat d'abord, puis le calcul,
soit sur le serveur de calcul séparé (PF_CALCUL_URL), soit dans le même programme (poste local).
"""
from __future__ import annotations

import httpx

from . import config
from .anonymat import verifier


def _local(action: str, message: dict) -> object:
    from planning_foyers import controle, moteur, pourquoi
    pb = message["probleme"]
    if action == "creer":
        return moteur.creer(pb, temps=message.get("temps", 60), coeurs=config.COEURS, depart=message.get("depart"))
    if action == "reparer":
        return moteur.reparer(pb, message["plan"], solutions=message.get("solutions", 3),
                              max_changements=message.get("max_changements", 6),
                              temps=message.get("temps", 9), coeurs=config.COEURS,
                              remplacants_dabord=bool(message.get("remplacants_dabord", False)),
                              a_couvrir=[tuple(x) for x in message.get("a_couvrir", [])])
    if action == "controler":
        return controle.controler(pb, message["plan"])
    if action == "pourquoi":
        return pourquoi.pourquoi_manque(pb, message["plan"], message["jour"], message["besoin"])
    if action == "declarer_absence":
        return moteur.declarer_absence(pb, message["plan"], message["personne"], message["jours"])
    raise ValueError(action)


def appeler(action: str, message: dict, delai: float = 300) -> object:
    verifier(message)
    if config.CALCUL_URL:
        r = httpx.post(f"{config.CALCUL_URL.rstrip('/')}/{action}", json=message, timeout=delai)
        r.raise_for_status()
        return r.json()
    return _local(action, message)
