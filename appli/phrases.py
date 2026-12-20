# -*- coding: utf-8 -*-
"""Les codes de règles rendus par le contrôle et le moteur, traduits en phrases claires, avec les noms."""
from __future__ import annotations

import calendar
import re

from .traduction import Traducteur, hm

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
JOURS_COURTS = ["lu", "ma", "me", "je", "ve", "sa", "di"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]

# Nom de chaque règle, avec son article quand c'est la loi.
REGLES = {
    "L7": ("11 h de repos entre deux journées", "CCT 3.12"),
    "L10a": ("Au plus 5 jours de travail par semaine", "CCT 3.12"),
    "L10b": ("48 h de congé de suite chaque semaine", "CCT 3.12"),
    "L11": ("Jamais 3 week-ends travaillés de suite", "CCT 3.12"),
    "H_MAX": ("Heures du mois au-dessus du maximum", "Dû du mois"),
    "H_MIN": ("Heures du mois sous le minimum", "Dû du mois"),
    "M3_QUOTA": ("Quota de l'année du remplaçant dépassé", "155 h × 12"),
    "M3_SEMAINE": ("Plus de 50 h dans la semaine", "Remplaçants"),
    "M3_RYTHME": ("Rythme de l'année dépassé", "Quota 155 h × 12"),
    "M1": ("Besoin du poste mal tenu", "Maison"),
    "M1_OBLIGATOIRE": ("Poste obligatoire vide", "Maison"),
    "M5": ("Présence commune non tenue (colloque)", "Maison"),
    "M7a": ("Trop de week-ends dans le mois", "Maison"),
    "M7b": ("Pas assez de week-ends dans le mois", "Maison"),
    "M7c": ("Week-end travaillé à moitié", "Maison"),
    "M8a": ("Trop de jours d'affilée", "Maison"),
    "M8b": ("Trop de longues journées d'affilée", "Maison"),
    "M12": ("Poste réservé à d'autres personnes ce jour-là", "Maison"),
    "P1": ("Poste que la personne ne fait pas", "Personne"),
    "P5": ("Bloc de jours sans les jours de repos prévus", "Personne"),
    "P8": ("Répartition entre ses postes", "Personne"),
    "P9": ("Même poste deux jours de suite", "Personne"),
    "P10": ("Jour impossible pour la personne", "Personne"),
    "P12": ("Bloc de jours libres manquant", "Personne"),
    "P13": ("Case déjà posée retirée ou changée", "Personne"),
    "QUOTA_MAX": ("Trop de fois ce poste", "Personne"),
    "QUOTA_MIN": ("Pas assez de fois ce poste", "Personne"),
    "REQUIS": ("Présence requise non tenue", "Personne"),
    "ABSENT": ("La personne est absente", "Personne"),
    "POSTE_FERME": ("Le poste n'existe pas ce jour-là", "Maison"),
    "DOUBLE": ("Deux cases le même jour", "Saisie"),
    "FORMAT": ("Case illisible", "Saisie"),
    "DEJA_EN_POSTE": ("Déjà sur un autre poste ce jour-là", ""),
}


class Phrases:
    def __init__(self, t: Traducteur):
        self.t = t
        self.an, self.mo = t.m.annee, t.m.mois

    def date(self, d: int | None, court: bool = False) -> str:
        if d is None:
            return ""
        if d < 1:                                             # jour du mois d'avant
            return "fin du mois d'avant"
        js = calendar.weekday(self.an, self.mo, d)
        return f"{JOURS_COURTS[js]} {d}" if court else f"{JOURS[js]} {d} {MOIS[self.mo - 1]}"

    def personne(self, n: int | None) -> str:
        if n is None:
            return ""
        p = self.t.pers_de.get(n)
        return p.nom_complet if p else f"personne {n}"

    def poste(self, i: int | str | None) -> str:
        if i is None:
            return "un poste"
        p = self.t.poste_de.get(int(i))
        return p.symbole if p else str(i)

    def poste_besoin(self, b: int) -> str:
        pid = self.t.poste_de_besoin.get(b)
        po = next((x for x in self.t.postes if x.id == pid), None)
        return po.symbole if po else f"besoin {b}"

    def faute(self, f: dict) -> dict:
        code, det, n, d = f["code"], f.get("detail", ""), f.get("personne"), f.get("jour")
        qui, quand = self.personne(n), self.date(d)
        nums = [int(x) for x in re.findall(r"-?\d+", det)]
        texte = REGLES.get(code, (code, ""))[0]
        try:
            if code == "L7":
                repos, a, b = nums[0], nums[1], nums[2]
                texte = f"{qui} n'a que {hm(repos)} de repos entre le {self.date(a)} et le {self.date(b)} (il faut 11 h)."
            elif code == "L10a":
                texte = f"{qui} travaille {nums[0]} jours dans la semaine du {quand} (5 au plus)."
            elif code == "L10b":
                texte = f"{qui} n'a pas 2 jours libres de suite dans la semaine du {quand}."
            elif code == "L11":
                texte = f"{qui} travaille {nums[0]} week-ends de suite (jamais 3)."
            elif code in ("H_MAX", "H_MIN"):
                texte = (f"{qui} : {hm(nums[0])} prévues, {'maximum' if code == 'H_MAX' else 'minimum'} {hm(nums[1])}.")
            elif code == "M3_QUOTA":
                texte = f"{qui} : {hm(nums[0])} prévues ce mois, il ne reste que {hm(nums[1])} sur son quota de l'année."
            elif code == "M3_SEMAINE" and "permis" in det:
                texte = f"{qui} : {hm(nums[0])} dans la semaine du {quand}, au-dessus du repère de {hm(nums[1])} (permis, à surveiller sur l'année)."
            elif code == "M3_SEMAINE":
                texte = f"{qui} : {hm(nums[0])} dans la semaine du {quand} (maximum {hm(nums[-1])})."
            elif code == "M3_RYTHME":
                texte = f"{qui} : {hm(nums[0])} prévues ce mois, au-dessus du plafond de {hm(nums[-1])} qui permet de tenir le quota jusqu'au 31 décembre."
            elif code == "M1":
                b = nums[0]
                texte = f"{self.poste_besoin(b)} le {quand} : {det.split(':', 1)[1].strip()}."
            elif code == "M1_OBLIGATOIRE":
                texte = f"{self.poste_besoin(nums[0])} le {quand} : poste obligatoire non tenu."
            elif code == "M7a":
                texte = f"{qui} : {nums[0]} week-ends travaillés (maximum {nums[1]})."
            elif code == "M7b":
                texte = f"{qui} : {nums[0]} week-end travaillé (minimum {nums[1]})."
            elif code == "M7c":
                texte = f"{qui} travaille la moitié du week-end du {quand}."
            elif code in ("M8a", "M8b"):
                quoi = "jours" if code == "M8a" else "longues journées"
                texte = f"{qui} : plus de {nums[0]} {quoi} d'affilée, du {self.date(nums[1])} au {self.date(nums[2])}."
            elif code == "P1":
                texte = f"{qui} ne fait pas le poste {self.poste(nums[0])} ({quand})."
            elif code == "ABSENT":
                texte = f"{qui} est absent(e) le {quand}."
            elif code == "P10":
                texte = f"{qui} ne travaille jamais ce jour de la semaine ({quand})."
            elif code == "POSTE_FERME":
                texte = f"Le poste {self.poste(nums[0])} n'existe pas le {quand}."
            elif code == "REQUIS":
                texte = f"{qui} doit être présent(e) le {quand}."
            elif code == "M5":
                texte = f"{qui} doit être au colloque le {quand}."
            elif code == "M12":
                texte = f"Le poste {self.poste(nums[0])} du {quand} est réservé aux personnes de référence ({qui} n'en est pas)."
            elif code in ("QUOTA_MAX", "QUOTA_MIN"):
                texte = f"{qui} : {det}."
            elif code == "P9":
                texte = f"{qui} : même poste deux jours de suite ({quand})."
            elif code == "P13":
                texte = f"{qui} : une case bloquée a été retirée ou changée ({quand})."
            elif code == "P8":
                texte = f"{qui} : la répartition voulue entre ses postes n'est pas respectée (voir sa fiche dans « L'équipe »)."
            elif code == "P12":
                texte = f"{qui} n'a pas son bloc de jours libres de suite ce mois (voir sa fiche dans « L'équipe »)."
            elif code == "P5":
                texte = f"{qui} n'a pas ses jours de repos après ses longues journées" + (f" ({quand})" if quand else "") + "."
            elif code == "DOUBLE":
                texte = f"{qui} a deux cases le {quand}."
            elif qui:
                texte = f"{qui} : {texte.lower()}" + (f" ({quand})" if quand else "") + "."
        except (IndexError, ValueError):
            texte = f"{REGLES.get(code, (code, ''))[0]} {('— ' + qui) if qui else ''} {quand}".strip()
        regle, source = REGLES.get(code, (code, ""))
        return {"code": code, "regle": regle, "source": source, "texte": texte,
                "personne": self.t.pers_de[n].id if n is not None and n in self.t.pers_de else None,
                "jour": d if d and d >= 1 else None, "impose": bool(f.get("impose"))}

    def raison_courte(self, code: str, details: list[str]) -> str:
        """Pour le « pourquoi » d'une case à remplacer : la règle qui bloque une personne, en quelques mots."""
        base = {
            "DEJA_EN_POSTE": "déjà sur un autre poste ce jour-là",
            "P1": "ne fait pas ce poste",
            "ABSENT": "absent(e) ce jour-là",
            "P10": "ne travaille jamais ce jour de la semaine",
            "L7": "n'aurait pas ses 11 h de repos",
            "L10a": "dépasserait 5 jours dans la semaine",
            "L10b": "n'aurait plus 2 jours libres de suite dans la semaine",
            "L11": "ferait 3 week-ends de suite",
            "H_MAX": "dépasserait ses heures du mois",
            "M3_QUOTA": "dépasserait son quota de l'année",
            "M3_SEMAINE": "dépasserait 50 h dans la semaine",
            "M3_RYTHME": "dépasserait son rythme pour tenir le quota de l'année",
            "M7a": "dépasserait son nombre de week-ends",
            "M7c": "ne ferait que la moitié du week-end",
            "M8a": "ferait trop de jours d'affilée",
            "M8b": "ferait trop de longues journées d'affilée",
            "P5": "n'aurait pas ses jours de repos après un bloc",
            "M12": "n'est pas une personne de référence",
            "QUOTA_MAX": "a déjà fait ce poste le nombre de fois permis",
            "P9": "aurait le même poste deux jours de suite",
            "M5": "doit être au colloque",
            "REQUIS": "a une présence requise ailleurs",
            "P13": "a une case bloquée ce jour-là",
        }
        return base.get(code, REGLES.get(code, (code, ""))[0].lower())
