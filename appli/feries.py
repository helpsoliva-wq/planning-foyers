# -*- coding: utf-8 -*-
"""Jours fériés du canton de Vaud selon la CCT sociale vaudoise (art. 3.14), calculés par programme."""
from __future__ import annotations

import datetime as dt


def paques(annee: int) -> dt.date:
    """Dimanche de Pâques (calendrier grégorien, méthode de Meeus / Jones / Butcher)."""
    a, b, c = annee % 19, annee // 100, annee % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mois = (h + l_ - 7 * m + 114) // 31
    jour = (h + l_ - 7 * m + 114) % 31 + 1
    return dt.date(annee, mois, jour)


def jeune_federal(annee: int) -> dt.date:
    """Lundi du Jeûne fédéral : le lendemain du 3e dimanche de septembre."""
    premier = dt.date(annee, 9, 1)
    premier_dimanche = premier + dt.timedelta(days=(6 - premier.weekday()) % 7)
    return premier_dimanche + dt.timedelta(days=14 + 1)


def feries_vaud(annee: int, jour_employeur: dt.date | None = None) -> dict[dt.date, str]:
    """Les fériés de l'année, avec leur nom. `jour_employeur` : le jour fixé par l'employeur (20 déc. – 6 janv.)."""
    p = paques(annee)
    j = {
        dt.date(annee, 1, 1): "Nouvel An",
        dt.date(annee, 1, 2): "2 janvier",
        p - dt.timedelta(days=2): "Vendredi-Saint",
        p + dt.timedelta(days=1): "Lundi de Pâques",
        p + dt.timedelta(days=39): "Ascension",
        p + dt.timedelta(days=50): "Lundi de Pentecôte",
        dt.date(annee, 8, 1): "Fête nationale",
        jeune_federal(annee): "Lundi du Jeûne fédéral",
        dt.date(annee, 12, 25): "Noël",
    }
    if jour_employeur and jour_employeur.year == annee:
        j.setdefault(jour_employeur, "Jour fixé par l'employeur")
    return dict(sorted(j.items()))


def feries_du_mois(annee: int, mois: int, jour_employeur: dt.date | None = None) -> dict[int, str]:
    """Les fériés d'un mois : {jour: nom}."""
    return {d.day: nom for d, nom in feries_vaud(annee, jour_employeur).items() if d.month == mois}
