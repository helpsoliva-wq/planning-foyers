# -*- coding: utf-8 -*-
"""
« J'ai déjà mon planning » : la personne colle sa grille (copiée depuis Excel ou un tableau),
une ligne par personne, une colonne par jour. On y lit l'équipe, les symboles et les cases.

On ne garde que des noms et des codes courts. Une case trop longue n'est pas un code (une note,
un rendez-vous) : elle est ignorée, jamais enregistrée.
"""
from __future__ import annotations

import calendar
import re
import unicodedata
from collections import Counter

LONGUEUR_CODE = 12          # au-delà, ce n'est pas un symbole de poste
LIGNES_MAX, COLONNES_MAX, TAILLE_MAX = 200, 80, 300_000

VACANCES = {"vac", "vacances", "vacance", "va", "ferien"}
ABSENCES = {"abs", "absent", "absente", "absence", "conge", "off", "libre", "repos", "rh", "mal", "maladie",
            "malade", "acc", "accident", "ferie", "x", "-", "–", "—", "/", "0", "."}
PAS_UNE_PERSONNE = re.compile(r"^(total|totaux|somme|jour|jours|date|nom|prenom|personne|semaine|effectif)\b")
INTERIM = re.compile(r"interim|a remplacer|remplacement")
TAUX = re.compile(r"^(\d{1,3})\s*%$")
JOUR_ENTETE = re.compile(r"^(?:[a-z]{1,4}\.?\s*)?(\d{1,2})(?:\s*[./-]\s*\d{1,2}(?:\s*[./-]\s*\d{2,4})?)?\.?$")


class CollageIllisible(ValueError):
    """Le texte collé ne ressemble pas à une grille de planning."""


def sans_accent(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower().strip()


def _cellules(ligne: str, sep: str | None) -> list[str]:
    if sep:
        return [c.strip() for c in ligne.split(sep)]
    return [c.strip() for c in re.split(r"\s{2,}", ligne.strip())]


def _jour_entete(c: str) -> int | None:
    m = JOUR_ENTETE.match(sans_accent(c))
    if not m:
        return None
    d = int(m.group(1))
    return d if 1 <= d <= 31 else None


def _code(c: str) -> str:
    return re.sub(r"\s+", " ", c.strip().rstrip("*").strip())


def genre_par_defaut(symbole: str) -> str:
    s = sans_accent(symbole)
    if s in VACANCES:
        return "vacances"
    if s in ABSENCES:
        return "absence"
    return "poste"


def lire(texte: str, annee: int, mois: int) -> dict:
    """Rend {"lignes": [{"nom", "taux", "genre", "jours": {jour: symbole}}], "symboles": [...], "avertissements": [...]}."""
    if len(texte) > TAILLE_MAX:
        raise CollageIllisible("Le texte collé est trop long. Collez seulement la grille d'un mois.")
    nd = calendar.monthrange(annee, mois)[1]
    brut = [l for l in texte.replace("\r\n", "\n").replace("\r", "\n").split("\n") if l.strip()]
    if len(brut) < 1:
        raise CollageIllisible("Rien à lire : collez la grille de votre planning.")
    sep = "\t" if any("\t" in l for l in brut) else (";" if sum(l.count(";") for l in brut) >= 5 * len(brut) else None)
    lignes = [_cellules(l, sep) for l in brut[:LIGNES_MAX]]
    avertissements = []
    if len(brut) > LIGNES_MAX:
        avertissements.append(f"Seules les {LIGNES_MAX} premières lignes ont été lues.")

    # L'en-tête des jours, s'il y en a un : la ligne qui contient le plus de numéros de jour.
    colonnes: dict[int, int] = {}            # colonne -> jour
    entete = None
    for i, l in enumerate(lignes[:6]):
        trouve = {k: _jour_entete(c) for k, c in enumerate(l) if k > 0 and c and _jour_entete(c)}
        if len(trouve) >= 5 and len(trouve) > len(colonnes) and len(set(trouve.values())) == len(trouve):
            colonnes, entete = trouve, i
    if entete is not None:
        donnees = lignes[entete + 1:]
        premiere = min(colonnes)
    else:
        donnees = lignes
        # Sans en-tête : le nom, peut-être le taux, puis le jour 1, le jour 2…
        avec_taux = sum(1 for l in donnees if len(l) > 1 and TAUX.match(l[1])) > len(donnees) / 2
        premiere = 2 if avec_taux else 1
        colonnes = {premiere + k: k + 1 for k in range(min(nd, COLONNES_MAX))}
    colonnes = {k: d for k, d in colonnes.items() if d <= nd}

    sortie, textes_longs = [], 0
    for l in donnees:
        infos = [c for c in l[:premiere] if c]
        nom = next((c for c in infos if not TAUX.match(c)), "")
        nom = re.sub(r"\s+", " ", nom)[:100]
        if not nom or PAS_UNE_PERSONNE.match(sans_accent(nom)) or _jour_entete(nom):
            continue
        taux = next((int(TAUX.match(c).group(1)) for c in infos if TAUX.match(c)), None)
        jours = {}
        for k, d in colonnes.items():
            if k < len(l) and l[k]:
                code = _code(l[k])
                if len(code) > LONGUEUR_CODE:
                    textes_longs += 1
                elif code:
                    jours[d] = code
        sortie.append({"nom": nom, "taux": taux if taux and 1 <= taux <= 100 else None,
                       "genre": "interim" if INTERIM.search(sans_accent(nom)) else "personne", "jours": jours})
    if not sortie or not any(x["jours"] for x in sortie):
        raise CollageIllisible("Je ne reconnais pas de planning. Il faut une ligne par personne : son nom, "
                               "puis une case par jour du mois.")
    if textes_longs:
        avertissements.append(f"{textes_longs} case(s) contenaient un texte long, pas un symbole : elles sont ignorées.")
    if entete is None:
        avertissements.append("Pas de ligne avec les numéros des jours : la première case après le nom est lue comme le 1er du mois.")

    # Les symboles, en gardant la première écriture rencontrée (« ab » et « AB » = le même).
    ecriture: dict[str, str] = {}
    fois: Counter = Counter()
    for x in sortie:
        for d, code in list(x["jours"].items()):
            cle = code.lower()
            ecriture.setdefault(cle, code)
            x["jours"][d] = ecriture[cle]
            fois[ecriture[cle]] += 1
    symboles = [{"symbole": s, "fois": n, "genre": genre_par_defaut(s)} for s, n in fois.most_common()]
    return {"lignes": sortie, "symboles": symboles, "avertissements": avertissements, "jours": nd}


def besoin_habituel(lignes: list[dict], symbole: str, annee: int, mois: int, feries: set[int]) -> list[int]:
    """Combien de personnes tiennent ce symbole chaque jour de la semaine : le nombre le plus fréquent du mois."""
    nd = calendar.monthrange(annee, mois)[1]
    par_jour = Counter(d for x in lignes if x["genre"] != "ignore" for d, s in x["jours"].items() if s == symbole)
    besoin = []
    for js in range(7):
        comptes = [par_jour.get(d, 0) for d in range(1, nd + 1)
                   if calendar.weekday(annee, mois, d) == js and d not in feries]
        if not comptes:
            besoin.append(0)
            continue
        c = Counter(comptes)
        haut = max(c.values())
        besoin.append(max(k for k, v in c.items() if v == haut))
    return besoin


def prenom_nom(texte: str) -> tuple[str, str]:
    morceaux = texte.split(" ", 1)
    return morceaux[0], (morceaux[1] if len(morceaux) > 1 else "")
