# -*- coding: utf-8 -*-
"""
La traduction entre l'appli (noms, symboles, identifiants de la base) et le moteur (numéros seulement).

Image simple : l'appli est le bureau avec l'armoire des dossiers ; le moteur est une calculatrice
dans une autre pièce. Ce fichier remplit la feuille de numéros qu'on passe à la calculatrice,
puis remet les noms sur la feuille qu'elle rend. La table de correspondance ne sort jamais d'ici.

Toutes les durées sont en minutes entières.
"""
from __future__ import annotations

import calendar
from fractions import Fraction
import datetime as dt
from dataclasses import dataclass, field

from planning_foyers.rythme import plafond_du_mois

from .base import Maison, Mois, Personne, Poste
from .feries import feries_du_mois

H = 60

# Règles de la maison par défaut (étage 2). Chaque maison peut les changer dans le questionnaire.
REGLAGES_DEFAUT: dict = {
    "weekends_max_fixe": 2,            # week-ends travaillés par mois, au plus (fixes)
    "weekends_max_remplacant": 3,
    "weekends_entiers": False,         # samedi et dimanche toujours ensemble
    "max_affilee_fixe": 4,             # jours de travail d'affilée
    "max_affilee_remplacant": 4,
    "max_longs_affilee": 3,            # longues journées (10 h et plus) d'affilée
    "interim_max_jour": None,          # cases d'intérim le même jour, au plus (souhaité)
    "fixes_max_weekend": None,         # fixes au travail le même week-end, au plus (souhaité)
    "meme_poste_weekend": True,        # même poste le samedi et le dimanche (souhaité)
    "variete": True,                   # tourner entre ses postes (souhaité)
    "variete_part_max": 60,            # au plus 60 % de ses accompagnements du mois sur le même poste (règle forte)
    "marge_basse": 6 * H,              # un fixe peut finir jusqu'à 6 h sous son objectif sans pénalité
    "tolerance_haute": 0,              # minutes permises au-dessus du dû (0 = jamais au-dessus de son « À faire »)
    "retour_solde": True,              # ramener le solde tipee vers zéro avant la fin d'année ou de contrat
    "quota_annuel_remplacant": 1860 * H,   # 155 h × 12
    "semaine_max_remplacant": 50 * H,
    "semaine_mode_remplacant": "alerte",   # alerte (permis, on prévient) | strict | moyenne2
    # Quand il manque du monde : "equilibre" = des heures bien égales chaque mois ; "econome" = le moins d'intérim
    # possible (une personne peut faire plus d'heures un mois, et moins les mois suivants).
    "mode_cout": "equilibre",
    # À qui écrire quand quelqu'un est absent. BDM prépare le mail, la personne qui planifie l'envoie elle-même.
    "destinataires_absence": {"interim": "", "coordinateur": "", "responsable": ""},
    "econome_fixe_plus": 16 * H,           # en mode économe : un fixe peut finir jusqu'à 16 h au-dessus de son dû
    "econome_solde_max": 24 * H,           # … tant que son avance cumulée ne dépasse pas 24 h
    "econome_seuil_rendre": 8 * H,         # dès 8 h d'avance, le mois suivant sert à rendre : moins que le dû, pour de bon
    "econome_remplacant_plus": 36 * H,     # … et un remplaçant jusqu'à 36 h au-dessus de son volume habituel
    "depassement_volume_remplacant": 12 * H,   # un remplaçant peut dépasser son volume habituel de 12 h au plus
    "colloque": {"actif": False, "jour_semaine": 2, "postes": [], "sans": [],
                 "sans_dates": []},      # les jours (AAAA-MM-JJ) où le colloque n'a pas lieu, choisis sur l'année
    "delai_communication_jours": 14,   # CCT 3.11 al. 6 : planning communiqué 2 semaines à l'avance
}

PRIORITES_DEFAUT = ["jamais_interim", "interim", "interim_reparti", "heures", "weekends",
                    "repos_isoles", "variete", "preferences"]

MANQUE = {"permis": "interim", "jamais": "jamais_interim", "vide_permis": "facultatif"}


def reglages(maison: Maison) -> dict:
    r = {**REGLAGES_DEFAUT, **(maison.reglages or {})}
    r["colloque"] = {**REGLAGES_DEFAUT["colloque"], **(r.get("colloque") or {})}
    return r


def valeur_jour(maison: Maison) -> int:
    """La valeur d'une journée pour un 100 % : l'horaire de la semaine ÷ 5 (41,5 h ÷ 5 = 8 h 18 = 498 min)."""
    return round(maison.semaine_minutes / 5)


def jour_employeur(maison: Maison) -> dt.date | None:
    try:
        return dt.date.fromisoformat(maison.jour_employeur) if maison.jour_employeur else None
    except ValueError:
        return None


def feries(maison: Maison, annee: int, mois: int) -> dict[int, str]:
    return feries_du_mois(annee, mois, jour_employeur(maison))


def jours_ouvres(maison: Maison, annee: int, mois: int) -> list[int]:
    """Jours du lundi au vendredi qui ne sont pas fériés."""
    fe = feries(maison, annee, mois)
    nd = calendar.monthrange(annee, mois)[1]
    return [d for d in range(1, nd + 1) if calendar.weekday(annee, mois, d) < 5 and d not in fe]


def a_faire_calcule(maison: Maison, annee: int, mois: int) -> int:
    """« À faire » d'un 100 % calculé : jours ouvrés non fériés × valeur d'une journée."""
    return len(jours_ouvres(maison, annee, mois)) * valeur_jour(maison)


def a_faire(maison: Maison, m: Mois) -> int:
    return m.a_faire_100 if m.a_faire_100 is not None else a_faire_calcule(maison, m.annee, m.mois)


def saisie(m: Mois, p: Personne) -> dict:
    return (m.saisies or {}).get(str(p.id), {})


def jours_partis(p: Personne, annee: int, mois: int) -> list[int]:
    """Les jours du mois qui tombent après la fin du contrat de la personne : elle n'est plus là."""
    if not p.fin_contrat:
        return []
    try:
        f = dt.date.fromisoformat(p.fin_contrat)
    except ValueError:
        return []
    nd = calendar.monthrange(annee, mois)[1]
    return [d for d in range(1, nd + 1) if dt.date(annee, mois, d) > f]


def mois_restants(annee: int, mois: int, fin_contrat: str | None) -> int:
    """Mois qui restent, celui-ci compris, jusqu'au 31 décembre ou jusqu'à la fin du contrat."""
    fin = 12
    if fin_contrat:
        try:
            f = dt.date.fromisoformat(fin_contrat)
            if f.year == annee:
                fin = max(mois, f.month)
            elif f.year < annee:
                fin = mois
        except ValueError:
            pass
    return max(1, fin - mois + 1)


def parts_des_mois(annee: int, mois: int, fin_contrat: str | None, vacances_annee: dict[int, list] | None) -> list[Fraction]:
    """
    Pour chaque mois qui reste (celui-ci compris), la part où la personne n'est pas en vacances :
    1 pour un mois entier, 0 pour un mois tout en vacances, 1/2 pour un mois à moitié en vacances.
    """
    vac = vacances_annee or {}
    parts = []
    for mo in range(mois, mois + mois_restants(annee, mois, fin_contrat)):
        nd = calendar.monthrange(annee, mo)[1]
        pris = len({int(j) for j in vac.get(mo, []) if 1 <= int(j) <= nd})
        parts.append(Fraction(nd - pris, nd))
    return parts


@dataclass
class Objectif:
    """Ce qu'une personne doit faire ce mois, avec le détail du calcul (pour l'afficher)."""
    du: int | None              # dû du mois (fixe) ; None pour un remplaçant
    credit: int                 # minutes déjà comptées (vacances, absences)
    cible: int                  # objectif visé (dû corrigé par le solde, ou volume du remplaçant)
    maximum: int                # jamais au-dessus
    fenetre: tuple[int, int]    # zone sans pénalité
    detail: list[str] = field(default_factory=list)
    quota_reste: int | None = None   # remplaçant : minutes qui restent sur l'année avant ce mois
    plafond_rythme: int | None = None   # remplaçant : au plus ce rythme ce mois pour finir l'année dans le quota
    message_rythme: str = "ok"          # ok | attention | plafonne


def heures_annee_avant(maison: Maison, p: Personne, m: Mois, plans: dict[tuple[int, int], dict]) -> int:
    """
    Heures faites par un remplaçant depuis le 1er janvier, jusqu'à la fin du mois d'avant.
    Base : le chiffre repris de tipee (à la date indiquée), puis les mois de l'appli qui suivent.
    Un chiffre saisi pour ce mois-ci l'emporte (c'est tipee qui fait foi).
    """
    s = saisie(m, p)
    if s.get("heures_annee") is not None:
        return int(s["heures_annee"])
    total = p.heures_annee if p.heures_annee_au[:4] == str(m.annee) else 0
    depuis = int(p.heures_annee_au[5:7]) if p.heures_annee_au[:4] == str(m.annee) else 0
    for mo in range(depuis + 1, m.mois):
        plan = plans.get((m.annee, mo))
        if plan:
            total += minutes_personne(plan, p.id, comptes_postes(maison))
    return total


def comptes_postes(maison: Maison) -> dict:
    return {po.id: po.compte or 0 for po in maison.postes}


def minutes_personne(plan_db: dict, personne_id: int, comptes: dict | None = None) -> int:
    """Minutes planifiées d'une personne dans un plan rangé en identifiants de la base (crédits compris).
    Une case sans « compte » (planning collé depuis tipee) vaut les heures de son poste."""
    comptes = comptes or {}
    tot = sum(c["compte"] if c.get("compte") is not None else comptes.get(c.get("poste"), 0)
              for c in plan_db.get("cases", []) if c["personne"] == personne_id)
    return tot + plan_db.get("credits", {}).get(str(personne_id), 0)


def ecarts_avant(maison: Maison, m: Mois, p: Personne, plans: dict, saisies_annee: dict) -> int:
    """
    Mode économe : l'avance (+) ou le retard (−) pris par une personne dans les mois déjà faits de l'année.
    Fixe : heures faites (vacances et absences comptées) moins le dû. Remplaçant : heures faites moins son volume.
    """
    vj, total = valeur_jour(maison), 0
    for mo in range(1, m.mois):
        plan = plans.get((m.annee, mo))
        if not plan:
            continue
        fait = minutes_personne(plan, p.id, comptes_postes(maison))
        if p.statut != "fixe":
            total += fait - p.volume_mois
            continue
        sa = (saisies_annee.get(mo) or {}).get(str(p.id), {})
        ouvres = set(jours_ouvres(maison, m.annee, mo))
        off = [d for d in set(sa.get("vacances", [])) | set(sa.get("absences", [])) if d in ouvres]
        fait += len(off) * vj * p.taux // 100 + int(sa.get("credit_absent", 0))
        total += fait - a_faire_calcule(maison, m.annee, mo) * p.taux // 100
    return total


def objectif(maison: Maison, m: Mois, p: Personne, plans: dict | None = None,
             saisies_annee: dict | None = None, mode: str | None = None) -> Objectif:
    """`saisies_annee` : {mois: saisies} des autres mois de l'année (pour voir les vacances posées d'avance).
    `mode` : pour calculer comme si la maison était dans un autre « mode_cout » (premier passage d'un mois vide)."""
    r = reglages(maison)
    if mode:
        r = {**r, "mode_cout": mode}
    vj = valeur_jour(maison)
    s = saisie(m, p)
    ouvres = set(jours_ouvres(maison, m.annee, m.mois))
    partis = set(jours_partis(p, m.annee, m.mois))
    jours_off = [d for d in set(s.get("vacances", [])) | set(s.get("absences", [])) | partis if d in ouvres]
    pref = p.preferences or {}
    if p.statut == "fixe":
        af = a_faire(maison, m)
        du = af * p.taux // 100
        credit = len(jours_off) * vj * p.taux // 100
        detail = [f"« À faire » d'un 100 % : {hm(af)} × {p.taux} % = {hm(du)}"]
        if jours_off:
            if partis:
                detail.append(f"Contrat fini le {p.fin_contrat[8:10]}.{p.fin_contrat[5:7]}.{p.fin_contrat[:4]} : les jours d'après ne sont pas à faire")
            detail.append(f"{len(jours_off)} jour(s) de vacances{', ' if partis else ' ou '}d'absence{' ou après le contrat' if partis else ''} comptés faits : "
                          f"{len(jours_off)} × {hm(vj)} × {p.taux} % = {hm(credit)}")
        econome = r["mode_cout"] == "econome"
        solde = s.get("solde", p.solde) or 0
        if econome and s.get("solde") is None:
            avance = ecarts_avant(maison, m, p, plans or {}, saisies_annee or {})
            if avance:
                detail.append(f"Mois déjà faits : {hm(avance, signe=True)} par rapport au dû")
            solde += avance
        correction = 0
        if r["retour_solde"] and solde:
            reste = mois_restants(m.annee, m.mois, p.fin_contrat)
            if econome:
                reste = min(reste, 3)            # l'avance d'un mois chargé se rend vite, sur les 3 mois suivants
            correction = int(solde / reste)
            if correction:
                nom = "Solde tipee" if s.get("solde", p.solde) else "Avance des mois déjà faits"
                detail.append(f"{nom} {hm(solde, signe=True)} réparti sur {reste} mois : "
                              f"{hm(-correction, signe=True)} ce mois")
        cible = max(0, du - correction)
        plus = r["tolerance_haute"]
        rendre = 0
        if econome and solde >= r["econome_seuil_rendre"]:
            # Un mois « on rend » : la personne a de l'avance, elle fait moins que son dû, et c'est une vraie limite.
            # Sans cela le moteur, qui préfère toujours éviter l'intérim, ne rendrait jamais les heures.
            rendre = min(solde, r["econome_fixe_plus"]) // 2
            detail.append(f"Avance de {hm(solde)} : ce mois, au plus {hm(du - rendre)} pour en rendre {hm(rendre)}")
        elif econome:                            # plutôt qu'un intérim : quelques heures de plus, rendues ensuite
            plus = max(plus, min(r["econome_fixe_plus"], max(0, r["econome_solde_max"] - solde)))
            if plus:
                detail.append(f"Pour éviter l'intérim : jusqu'à {hm(plus)} de plus ce mois, rendues les mois suivants")
        maximum = (du - rendre) if rendre else max(du, cible) + plus
        cible = min(cible, maximum)
        marge = pref.get("marge")                    # P7 : [x, y] heures sous l'objectif
        if marge:
            lo, hi = cible - marge[1] * H, cible - marge[0] * H
            detail.append(f"Marge heures sup : entre {hm(lo)} et {hm(hi)}")
            cible = hi
        else:
            lo, hi = cible - r["marge_basse"], cible
        return Objectif(du, credit, cible, maximum, (max(0, lo), max(0, hi)), detail)
    # remplaçant
    quota = r["quota_annuel_remplacant"]
    fait = heures_annee_avant(maison, p, m, plans or {})
    reste_annee = max(0, quota - fait)
    restants = mois_restants(m.annee, m.mois, p.fin_contrat)
    volume = p.volume_mois
    # Les vacances posées d'avance : le quota qui reste se répartit sur les mois (ou parts de mois) travaillés.
    vac = {mo: (sa or {}).get(str(p.id), {}).get("vacances", []) for mo, sa in (saisies_annee or {}).items()}
    vac[m.mois] = s.get("vacances", [])
    parts = parts_des_mois(m.annee, m.mois, p.fin_contrat, vac)
    travailles = sum(parts)
    if parts[0] > 0:
        ry = plafond_du_mois(quota, fait, travailles / parts[0], volume)
        rythme = ry["rythme"]
    else:                                        # tout le mois en vacances : rien à faire ce mois
        ry, rythme = {"message": "ok"}, 0
    econome = r["mode_cout"] == "econome"
    depasse = max(r["depassement_volume_remplacant"], r["econome_remplacant_plus"]) if econome else r["depassement_volume_remplacant"]
    maximum = min(reste_annee, rythme, volume + depasse)
    detail = [f"Volume habituel : {hm(volume)} par mois",
              f"Quota de l'année : {hm(fait)} faites sur {hm(quota)}, il reste {hm(reste_annee)}"]
    if travailles == restants:
        detail.append(f"Rythme pour finir l'année dans le quota : {hm(rythme)} par mois sur {restants} mois")
    else:
        nb = f"{float(travailles):.1f}".replace(".", ",").replace(",0", "")
        detail.append(f"Rythme pour finir l'année dans le quota : {hm(rythme)} ce mois "
                      f"({nb} mois travaillés sur les {restants} qui restent, vacances enlevées)")
    cible = min(volume, maximum)
    if econome:
        avance = ecarts_avant(maison, m, p, plans or {}, saisies_annee or {})
        detail.append(f"Pour éviter l'intérim : jusqu'à {hm(depasse)} de plus que le volume habituel")
        if avance > 0:                           # un mois chargé avant : un peu moins les mois suivants
            moins = avance // min(restants, 3)
            cible = max(0, cible - moins)
            detail.append(f"Mois déjà faits : {hm(avance, signe=True)} par rapport au volume, donc {hm(moins)} de moins visées ce mois")
    credit = len(jours_off) * 0       # un remplaçant à l'heure n'a pas de crédit de vacances
    # Fenêtre [0, volume] : un remplaçant sous son volume n'est pas pénalisé autant qu'un fixe sous son dû.
    # Les heures vont donc d'abord aux fixes (qui doivent atteindre leur dû), puis aux remplaçants.
    if ry["message"] == "plafonne":
        detail.append(f"Plafonné à {hm(rythme)} ce mois pour tenir le quota jusqu'au 31 décembre")
    return Objectif(None, credit, cible, maximum, (0, cible), detail,
                    quota_reste=reste_annee, plafond_rythme=rythme, message_rythme=ry["message"])


def hm(minutes: int | None, signe: bool = False) -> str:
    """1110 → « 18,5 h ». Les minutes restent la vérité ; l'affichage arrondit au dixième."""
    if minutes is None:
        return "—"
    s = "+" if signe and minutes > 0 else ("−" if minutes < 0 else "")
    v = abs(minutes) / 60
    texte = f"{v:.2f}".rstrip("0").rstrip(".") if abs(v * 10 - round(v * 10)) > 1e-9 else f"{v:.1f}"
    ent, _, dec = texte.partition(".")
    ent = f"{int(ent):,}".replace(",", "\u202f")
    return f"{s}{ent},{dec} h"


class Traducteur:
    """Fabrique le problème en numéros pour un mois, et relit le planning rendu."""

    def __init__(self, maison: Maison, m: Mois, plans_annee: dict | None = None, mois_avant: Mois | None = None,
                 saisies_annee: dict | None = None):
        self.maison, self.m = maison, m
        self.r = reglages(maison)
        self.postes: list[Poste] = [p for p in maison.postes if p.actif]
        self.personnes: list[Personne] = [p for p in maison.personnes if p.actif]
        self.num_poste = {p.id: i for i, p in enumerate(self.postes)}
        self.num_pers = {p.id: i for i, p in enumerate(self.personnes)}
        self.poste_de = {i: p for i, p in enumerate(self.postes)}
        self.pers_de = {i: p for i, p in enumerate(self.personnes)}
        self.nd = calendar.monthrange(m.annee, m.mois)[1]
        self.feries = feries(maison, m.annee, m.mois)
        self.plans_annee = plans_annee or {}
        self.mois_avant = mois_avant
        self.saisies_annee = saisies_annee or {}
        self.objectifs = {p.id: objectif(maison, m, p, self.plans_annee, self.saisies_annee) for p in self.personnes}
        # Les jours de colloque enlevés ce mois-ci, et les postes qui n'existent que pour le colloque.
        c = self.r["colloque"]
        prefixe = f"{m.annee:04d}-{m.mois:02d}-"
        self.sans_colloque = ({int(x[8:10]) for x in c.get("sans_dates") or [] if str(x).startswith(prefixe)}
                              | {int(x) for x in c.get("sans") or []}) if c.get("actif") else set()
        js_c = int(c.get("jour_semaine", 2))
        self.postes_colloque = {p.id for p in self.postes if c.get("actif") and p.id in (c.get("postes") or [])
                                and p.type == "court" and p.besoin[js_c] > 0
                                and not any(n for k, n in enumerate(p.besoin) if k != js_c)}
        # Les besoins : un par poste qui en a un.
        self.besoin_de_poste: dict[int, int] = {}
        for p in self.postes:
            if any(p.besoin) or p.besoin_ferie or self._exceptions(p.id):
                self.besoin_de_poste[p.id] = len(self.besoin_de_poste)
        self.poste_de_besoin = {b: pid for pid, b in self.besoin_de_poste.items()}

    # ------------------------------------------------------------------ outils
    def js(self, d: int) -> int:
        return calendar.weekday(self.m.annee, self.m.mois, d)

    def _exceptions(self, poste_id: int, genre: str = "besoin") -> list[dict]:
        return [e for e in (self.m.exceptions or []) if e.get("poste") == poste_id and e.get("genre", "besoin") == genre]

    def nombre_voulu(self, p: Poste, d: int) -> int:
        for e in self._exceptions(p.id):
            if e["jour"] == d:
                return int(e["nombre"])
        if d in self.sans_colloque and p.id in self.postes_colloque:
            return 0                                    # pas de colloque ce jour-là : le poste du colloque n'existe pas
        if d in self.feries and p.besoin_ferie is not None:
            return p.besoin_ferie
        return int(p.besoin[self.js(d)])

    def _exceptions_besoin(self, poste_id: int) -> dict:
        """Les jours où il en faut un autre nombre : les jours sans colloque, puis les changements du mois."""
        sortie = {str(d): 0 for d in sorted(self.sans_colloque)} if poste_id in self.postes_colloque else {}
        sortie.update({str(e["jour"]): int(e["nombre"]) for e in self._exceptions(poste_id)})
        return sortie

    def dates_poste(self, p: Poste) -> list[int]:
        return [d for d in range(1, self.nd + 1) if self.nombre_voulu(p, d) > 0]

    @staticmethod
    def est_long(p: Poste) -> bool:
        return p.type == "nuit" or p.compte >= 10 * H

    def horaire_case(self, c: dict) -> tuple[int, int, int]:
        """Début, fin et minutes comptées d'une case (vraies heures si la case a été modifiée)."""
        if c.get("poste") is None:
            return c.get("debut", 0), c.get("fin", 0), c.get("compte", 0)
        po = next(x for x in self.postes if x.id == c["poste"])
        return c.get("debut", po.debut), c.get("fin", po.fin), c.get("compte", po.compte)

    # ------------------------------------------------------------------ vers le moteur
    def probleme(self, plan_db: dict | None = None, verrous: list | None = None) -> dict:
        m, r = self.m, self.r
        postes = []
        for p in self.postes:
            postes.append({"id": self.num_poste[p.id], "debut": p.debut, "fin": p.fin, "compte": p.compte,
                           "long": self.est_long(p), "dates": self.dates_poste(p)})
        besoins = []
        for pid, b in self.besoin_de_poste.items():
            p = next(x for x in self.postes if x.id == pid)
            besoins.append({"id": b, "postes": [self.num_poste[pid]], "nombre": [int(x) for x in p.besoin],
                            "dates": self.dates_poste(p),
                            "manque": MANQUE.get(p.interim, "interim"),
                            **({"nombre_ferie": p.besoin_ferie} if p.besoin_ferie is not None else {}),
                            **({"exceptions": self._exceptions_besoin(pid)} if self._exceptions_besoin(pid) else {})})
        # Cases posées : verrous et cases aux heures modifiées.
        poses: dict[int, list] = {}
        verrous_set = {(v["personne"], v["jour"]) for v in (verrous if verrous is not None else (m.verrous or []))}
        for c in (plan_db or {}).get("cases", []):
            modifiee = c.get("poste") is None or any(k in c for k in ("debut", "fin", "compte_modifie"))
            if (c["personne"], c["jour"]) in verrous_set or modifiee:
                if c["personne"] not in self.num_pers:
                    continue
                deb, fin, cpt = self.horaire_case(c)
                s = {"jour": c["jour"], "poste": self.num_poste.get(c["poste"]) if c.get("poste") is not None else None,
                     "compte": cpt}
                if s["poste"] is None:
                    s.update({"debut": deb, "fin": fin, "long": cpt >= 10 * H})
                elif modifiee:
                    s.update({"debut": deb, "fin": fin})
                poses.setdefault(c["personne"], []).append(s)
        personnes = []
        fixes_ids = []
        for p in self.personnes:
            n = self.num_pers[p.id]
            o = self.objectifs[p.id]
            s = saisie(m, p)
            pref = p.preferences or {}
            absents = sorted({int(d) for d in s.get("vacances", []) + s.get("absences", []) + s.get("arrets", [])}
                             | set(jours_partis(p, m.annee, m.mois)))
            q: dict = {"id": n, "statut": "fixe" if p.statut == "fixe" else "remplacant",
                       "postes": sorted(self.num_poste[x] for x in p.postes if x in self.num_poste),
                       "absences": absents,
                       "deja_compte": o.credit + int(s.get("credit_absent", 0)),
                       "heures": {"max": o.maximum, "fenetre": list(o.fenetre), "cible": o.cible}}
            imp = sorted(set(p.jours_impossibles or []) | set(pref.get("jours_impossibles", [])))
            if imp:
                q["jours_semaine_impossibles"] = imp
            if p.id in poses:
                q["poses"] = sorted(poses[p.id], key=lambda x: x["jour"])
            requis = [{"jour": int(x["jour"]), **({"postes": [self.num_poste[i] for i in x["postes"] if i in self.num_poste]}
                                                  if x.get("postes") else {})}
                      for x in s.get("requis", []) if int(x["jour"]) not in absents]
            if requis:
                q["requis"] = requis
            fixe = p.statut == "fixe"
            q["max_affilee"] = int(pref.get("max_affilee") or (r["max_affilee_fixe"] if fixe else r["max_affilee_remplacant"]))
            q["max_longs_affilee"] = int(pref.get("max_longs_affilee") or r["max_longs_affilee"])
            wk = {"max": int(pref.get("weekends_max") if pref.get("weekends_max") is not None
                             else (r["weekends_max_fixe"] if fixe else r["weekends_max_remplacant"]))}
            if r["weekends_entiers"]:
                wk["entier"] = True
            q["weekends"] = wk
            if pref.get("bloc_repos"):
                q["bloc_repos"] = {"jours": int(pref["bloc_repos"]["jours"]), "repos": int(pref["bloc_repos"]["repos"])}
            if pref.get("bloc_libre"):
                q["bloc_libre"] = {"jours": int(pref["bloc_libre"]["jours"]), "fois": int(pref["bloc_libre"].get("fois", 1))}
            if pref.get("jamais_meme_poste_de_suite"):
                q["jamais_de_suite"] = [[i] for i in q["postes"]]
            if pref.get("memes_jours"):
                q["memes_jours"] = [self.num_pers[x] for x in pref["memes_jours"] if x in self.num_pers]
            for c in pref.get("comparaisons", []):
                if c.get("plus") in self.num_poste and c.get("moins") in self.num_poste:
                    q.setdefault("comparaisons", []).append({"plus": self.num_poste[c["plus"]], "moins": self.num_poste[c["moins"]]})
            for qu in pref.get("quotas", []):
                ps = [self.num_poste[i] for i in qu.get("postes", []) if i in self.num_poste]
                if ps:
                    q.setdefault("quotas", []).append({"postes": ps, **{k: int(qu[k]) for k in ("min", "max") if qu.get(k) is not None}})
            if r["variete"]:
                var = [self.num_poste[x] for x in p.postes if x in self.num_poste
                       and next(po for po in self.postes if po.id == x).type != "court"]
                if len(var) > 1:
                    q["variete"] = sorted(var)
                    part = int(pref.get("part_max") or r["variete_part_max"] or 0)
                    if 0 < part < 100:
                        q["part_max"] = part
            if not fixe:
                q["semaine_max"] = r["semaine_max_remplacant"]
                q["semaine_mode"] = r["semaine_mode_remplacant"]
                if o.quota_reste is not None:
                    q["quota_annee_reste"] = o.quota_reste
                if o.plafond_rythme is not None:
                    q["plafond_rythme"] = o.plafond_rythme
            else:
                fixes_ids.append(n)
            avant = self._avant(p)
            if avant:
                q["avant"] = avant
            personnes.append(q)
        pb = {"format": 1, "annee": m.annee, "mois": m.mois, "feries": sorted(self.feries),
              "postes": postes, "besoins": besoins, "personnes": personnes,
              "maison": self._maison(), "priorites": list(self.maison.priorites or PRIORITES_DEFAUT)}
        presences = self._colloque(personnes)
        if presences:
            pb["presences"] = presences
        reserves = self._reserves()
        if reserves:
            pb["reserves"] = reserves
        return pb

    def _maison(self) -> dict:
        r, sortie = self.r, {"meme_poste_weekend": bool(self.r["meme_poste_weekend"])}
        for k in ("interim_max_jour", "fixes_max_weekend"):
            if r.get(k) is not None:
                sortie[k] = int(r[k])
        return sortie

    def _colloque(self, personnes: list[dict]) -> list[dict]:
        c = self.r["colloque"]
        if not c.get("actif") or not c.get("postes"):
            return []
        postes = [self.num_poste[i] for i in c["postes"] if i in self.num_poste]
        if not postes:
            return []
        sortie = []
        for d in range(1, self.nd + 1):
            if self.js(d) != int(c["jour_semaine"]) or d in self.feries or d in self.sans_colloque:
                continue
            qui = [q["id"] for q in personnes if q["statut"] == "fixe" and d not in q["absences"]
                   and any(x in q["postes"] for x in postes) and not self._deja_au_bout(q, d)]
            if qui:
                sortie.append({"jour": d, "postes": postes, "personnes": qui})
        return sortie

    @staticmethod
    def _deja_au_bout(q: dict, d: int) -> bool:
        """
        Un colloque le 1er du mois : la personne qui finit le mois d'avant sur son maximum de jours à la suite
        ne peut pas y être sans faute. Elle en est dispensée, sinon tout le mois serait impossible.
        """
        if d != 1:
            return False
        faits = {x["j"] for x in (q.get("avant") or {}).get("jours", [])}
        suite = 0
        while -suite in faits:
            suite += 1
        return suite >= int(q.get("max_affilee") or 99)

    def _reserves(self) -> list[dict]:
        sortie = []
        for e in self.m.exceptions or []:
            if e.get("genre") != "reserve" or e.get("poste") not in self.num_poste:
                continue
            qui = e.get("personnes") or [p.id for p in self.personnes if e["poste"] in (p.referent or [])]
            nums = [self.num_pers[i] for i in qui if i in self.num_pers]
            if nums:
                sortie.append({"jour": int(e["jour"]), "poste": self.num_poste[e["poste"]], "personnes": nums})
        return sortie

    def _avant(self, p: Personne) -> dict | None:
        """La mémoire du mois d'avant : derniers jours travaillés et week-ends (repos, jours d'affilée, L11)."""
        ma = self.mois_avant
        if ma is None or not ma.plan:
            return None
        nd_av = calendar.monthrange(ma.annee, ma.mois)[1]
        tav = Traducteur.__new__(Traducteur)
        tav.postes = [x for x in self.maison.postes]
        jours = []
        mes_cases = {c["jour"]: c for c in ma.plan.get("cases", []) if c["personne"] == p.id}
        for d in range(nd_av - 9, nd_av + 1):
            c = mes_cases.get(d)
            if not c:
                continue
            deb, fin, cpt = tav.horaire_case(c)
            j = {"j": d - nd_av, "debut": deb, "fin": fin, "compte": cpt, "long": fin - deb >= 10 * H or cpt >= 10 * H}
            if c.get("poste") in self.num_poste:
                j["poste"] = self.num_poste[c["poste"]]
            jours.append(j)
        weekends = []
        for d in range(1, nd_av):
            if calendar.weekday(ma.annee, ma.mois, d) == 5:
                weekends.append(d in mes_cases or d + 1 in mes_cases)
        return {"jours": jours, "weekends": weekends[-3:]}

    # ------------------------------------------------------------------ depuis le moteur
    def plan_vers_db(self, plan: dict) -> dict:
        cases = []
        for c in plan.get("cases", []):
            pid = self.pers_de[c["personne"]].id
            poste = self.poste_de[c["poste"]] if c.get("poste") is not None else None
            cases.append({"jour": c["jour"], "personne": pid, "poste": poste.id if poste else None,
                          "compte": poste.compte if poste else c.get("compte", 0)})
        manques = [{"jour": x["jour"], "poste": self.poste_de_besoin[x["besoin"]], "nombre": x["nombre"]}
                   for x in plan.get("manques", [])]
        return {"cases": cases, "manques": manques}

    def fusionner_details(self, plan_db: dict, ancien: dict | None) -> dict:
        """Garde les vraies heures des cases modifiées (posées) quand le moteur rend la même case."""
        if not ancien:
            return plan_db
        vieux = {(c["personne"], c["jour"]): c for c in ancien.get("cases", [])}
        for c in plan_db["cases"]:
            v = vieux.get((c["personne"], c["jour"]))
            if v and v.get("poste") == c["poste"]:
                for k in ("debut", "fin", "compte", "compte_modifie", "note"):
                    if k in v:
                        c[k] = v[k]
        return plan_db

    def plan_vers_moteur(self, plan_db: dict) -> dict:
        cases = []
        for c in plan_db.get("cases", []):
            if c["personne"] not in self.num_pers:
                continue
            cases.append({"jour": c["jour"], "personne": self.num_pers[c["personne"]],
                          "poste": self.num_poste[c["poste"]] if c.get("poste") is not None and c["poste"] in self.num_poste else None})
        manques = [{"jour": x["jour"], "besoin": self.besoin_de_poste[x["poste"]], "nombre": x["nombre"]}
                   for x in plan_db.get("manques", []) if x["poste"] in self.besoin_de_poste]
        return {"cases": cases, "manques": manques}

    def manques_calcules(self, plan_db: dict) -> list[dict]:
        """Les places vides de chaque besoin (cases « à remplacer »), recalculées depuis les cases."""
        tenu: dict = {}
        for c in plan_db.get("cases", []):
            if c.get("poste") is not None:
                tenu[c["poste"], c["jour"]] = tenu.get((c["poste"], c["jour"]), 0) + 1
        sortie = []
        for p in self.postes:
            if p.id not in self.besoin_de_poste or p.interim == "vide_permis":
                continue
            for d in self.dates_poste(p):
                vide = self.nombre_voulu(p, d) - tenu.get((p.id, d), 0)
                if vide > 0:
                    sortie.append({"jour": d, "poste": p.id, "nombre": vide})
        return sortie
