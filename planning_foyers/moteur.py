# -*- coding: utf-8 -*-
"""
Moteur de planning (Google OR-Tools, solveur CP-SAT).

Il ne connaît aucune maison : tout vient du problème (docs/FORMAT.md), en numéros et en minutes.
Deux façons de calculer :
  - creer(pb)                 : le meilleur planning complet du mois ;
  - reparer(pb, plan_avant)   : les meilleures réparations qui changent le moins de cases.

Les règles obligatoires ne sont jamais enfreintes. Les règles souhaitées sont tenues dans
l'ordre de priorité de la maison, de façon stricte : une ligne n'est jamais sacrifiée
pour gagner sur une ligne plus basse.
"""
from __future__ import annotations

import calendar
import copy
import time

from ortools.sat.python import cp_model

LOI_DEFAUT = {"repos_min": 660, "repos_weekend": True, "jours_max_semaine": 5,
              "conge_hebdo_jours": 2, "weekends_suite_max": 2}
PRIORITES_DEFAUT = ["jamais_interim", "interim", "interim_reparti", "heures", "weekends",
                    "repos_isoles", "variete", "preferences"]
FAMILLES = ["L7", "L10", "L11", "M1", "M5", "M7", "M8", "QUOTAS", "HEURES", "SEMAINE", "PERSONNES"]


class Modele:
    """Traduit un problème en modèle CP-SAT."""

    def __init__(self, pb: dict, sans: frozenset = frozenset()):
        self.pb, self.sans = pb, sans
        self.m = cp_model.CpModel()
        self.nd = calendar.monthrange(pb["annee"], pb["mois"])[1]
        self.wd1 = calendar.weekday(pb["annee"], pb["mois"], 1)
        self.feries = set(pb.get("feries", []))
        self.loi = {**LOI_DEFAUT, **pb.get("loi", {})}
        self.postes = {p["id"]: {**p, "long": bool(p.get("long", False))} for p in pb["postes"]}
        self.pers = {q["id"]: q for q in pb["personnes"]}
        self.besoins = {b["id"]: b for b in pb.get("besoins", [])}
        self.maison = pb.get("maison", {})
        self.niveaux: dict[str, list] = {k: [] for k in PRIORITES_DEFAUT}
        self.avertissements: list[str] = []
        self._nv = 0
        self._construire()

    # ---------------------------------------------------------------- outils
    def js(self, d):
        return (self.wd1 + d - 1) % 7

    def sem(self, d):
        return (self.wd1 + d - 1) // 7

    def actif(self, objet, d):
        if objet.get("dates") is not None:
            return d in objet["dates"]
        if d in self.feries and objet.get("feries") is not None:
            return bool(objet["feries"])
        return self.js(d) in objet.get("jours", (0, 1, 2, 3, 4, 5, 6))

    def nombre_voulu(self, b, d):
        if str(d) in b.get("exceptions", {}):
            return b["exceptions"][str(d)]
        if d in self.feries and b.get("nombre_ferie") is not None:
            return b["nombre_ferie"]
        return b["nombre"][self.js(d)] if isinstance(b["nombre"], list) else b["nombre"]

    def bool_(self, nom):
        self._nv += 1
        return self.m.new_bool_var(f"{nom}#{self._nv}")

    def ent(self, lo, hi, nom):
        self._nv += 1
        return self.m.new_int_var(lo, hi, f"{nom}#{self._nv}")

    def add(self, cond, famille=None):
        if famille in self.sans:
            return
        if isinstance(cond, bool):
            if not cond:
                self.m.add_bool_or([])          # contradiction dans les données imposées
            return
        self.m.add(cond)

    def cout(self, niveau, poids, expr):
        if not isinstance(expr, int) or expr != 0:
            self.niveaux[niveau].append((poids, expr))

    @staticmethod
    def const(e):
        return isinstance(e, int)

    # ---------------------------------------------------------------- variables
    def _construire(self):
        pb, m, nd = self.pb, self.m, self.nd
        reserve = {(r["jour"], r["poste"]): set(r["personnes"]) for r in pb.get("reserves", [])}
        presence = {}
        for pr in pb.get("presences", []):
            for n in pr["personnes"]:
                presence[n, pr["jour"]] = set(pr["postes"])

        self.fixe: dict = {}      # (n, d) -> journée imposée (case posée ou mois d'avant)
        self.x: dict = {}         # (n, d) -> {poste: variable}
        self.dmin = 1
        for n, q in self.pers.items():
            for h in q.get("avant", {}).get("jours", []):
                self.fixe[n, h["j"]] = {"debut": h["debut"], "fin": h["fin"], "compte": h.get("compte", 0),
                                        "long": bool(h.get("long", False)), "poste": h.get("poste")}
                self.dmin = min(self.dmin, h["j"])
            for s in q.get("poses", []):
                p = s.get("poste")
                base = self.postes[p] if p is not None else s
                self.fixe[n, s["jour"]] = {
                    "debut": s.get("debut", base["debut"]), "fin": s.get("fin", base["fin"]),
                    "compte": s.get("compte", base.get("compte", 0)),
                    "long": bool(s.get("long", base.get("long", False))), "poste": p}
        for n, q in self.pers.items():
            absences = set(q.get("absences", []))
            impossibles = set(q.get("jours_semaine_impossibles", []))
            for d in range(1, nd + 1):
                self.x[n, d] = {}
                if (n, d) in self.fixe or d in absences or self.js(d) in impossibles:
                    continue
                for p in q.get("postes", []):
                    po = self.postes[p]
                    if not self.actif(po, d):
                        continue
                    if (d, p) in reserve and n not in reserve[d, p]:
                        continue
                    if (n, d) in presence and p not in presence[n, d]:
                        continue
                    self.x[n, d][p] = self.bool_(f"x_{n}_{d}_{p}")
                if len(self.x[n, d]) > 1:
                    m.add_at_most_one(self.x[n, d].values())
                if (n, d) in presence and "M5" not in self.sans:
                    if self.x[n, d]:
                        m.add(sum(self.x[n, d].values()) == 1)
                    else:
                        self.avertissements.append(f"présence commune impossible : personne {n}, jour {d}")
        self._occ = {}
        for nom in ("_besoins", "_loi", "_personnes", "_souhaits"):
            getattr(self, nom)()

    def lit(self, n, d, p):
        if (n, d) in self.fixe:
            return 1 if self.fixe[n, d]["poste"] == p else 0
        return self.x.get((n, d), {}).get(p, 0)

    def choix(self, n, d):
        """[(journée, littéral)] possibles pour la personne ce jour-là."""
        if (n, d) in self.fixe:
            return [(self.fixe[n, d], 1)]
        return [(self.postes[p], v) for p, v in self.x.get((n, d), {}).items()]

    def W(self, n, d):
        """1 si la personne commence une journée de travail le jour d."""
        if (n, d) in self.fixe:
            return 1
        v = self.x.get((n, d))
        return sum(v.values()) if v else 0

    def Wimp(self, n, d):
        return (n, d) in self.fixe

    def occ(self, n, d):
        """1 si la personne travaille au moins une minute le jour d (nuit de la veille comprise)."""
        if (n, d) in self._occ:
            return self._occ[n, d]
        debord = [l for e, l in self.choix(n, d - 1) if e["fin"] > 1440]
        w = self.W(n, d)
        if not debord:
            r = w
        elif self.const(w) and w == 1 or any(self.const(l) and l == 1 for l in debord):
            r = 1
        else:
            r = self.bool_(f"occ_{n}_{d}")
            self.m.add(r >= w)
            for l in debord:
                self.m.add(r >= l)
            self.m.add(r <= w + sum(debord))
        self._occ[n, d] = r
        return r

    def ou(self, exprs, nom):
        """Variable qui vaut 1 si au moins une des expressions (0/1) vaut 1."""
        exprs = [e for e in exprs if not (self.const(e) and e == 0)]
        if not exprs:
            return 0
        if any(self.const(e) and e == 1 for e in exprs):
            return 1
        y = self.bool_(nom)
        for e in exprs:
            self.m.add(y >= e)
        self.m.add(y <= sum(exprs))
        return y

    # ---------------------------------------------------------------- étage 2 : besoins
    def _besoins(self):
        self.manque = {}
        nd = self.nd
        for b in self.besoins.values():
            mode = b.get("manque", "interim")
            for d in range(1, nd + 1):
                if not self.actif(b, d):
                    continue
                voulu = self.nombre_voulu(b, d)
                tenu = sum(self.lit(n, d, p) for n in self.pers for p in b["postes"])
                if mode == "obligatoire" and "M1" not in self.sans:
                    self.add(tenu == voulu)
                    continue
                v = self.ent(0, voulu, f"manque_{b['id']}_{d}")
                self.m.add(tenu + v == voulu)
                self.manque[b["id"], d] = v
                we = self.js(d) >= 5 or d in self.feries
                if mode == "jamais_interim":
                    self.cout("jamais_interim", 1, v)
                elif mode == "facultatif":
                    self.cout("interim_reparti", 3, v)
                else:
                    self.cout("interim", 1, v)
                    if we:
                        self.cout("interim_reparti", 2, v)
        inter = [b for b in self.besoins.values() if b.get("manque", "interim") in ("interim", "jamais_interim")]
        mj = self.maison.get("interim_max_jour")
        if mj is not None:
            for d in range(1, nd + 1):
                vs = [self.manque[b["id"], d] for b in inter if (b["id"], d) in self.manque]
                if len(vs) > mj:
                    e = self.ent(0, len(vs) * 9, f"trop_jour_{d}")
                    self.m.add(e >= sum(vs) - mj)
                    self.cout("interim_reparti", 4, e)
        mp, ms = self.maison.get("interim_max_poste_mois"), self.maison.get("interim_serie_max")
        for b in inter:
            vs = {d: self.manque[b["id"], d] for d in range(1, nd + 1) if (b["id"], d) in self.manque}
            if mp is not None and len(vs) > mp:
                e = self.ent(0, 31 * 9, f"trop_mois_{b['id']}")
                self.m.add(e >= sum(vs.values()) - mp)
                self.cout("interim_reparti", 2, e)
            if ms is not None:
                for a in range(1, nd - ms + 1):
                    win = [vs[d] for d in range(a, a + ms + 1) if d in vs]
                    if len(win) == ms + 1:
                        z = self.ent(0, 9 * (ms + 1), f"serie_{b['id']}_{a}")
                        self.m.add(z >= sum(win) - ms)
                        self.cout("interim_reparti", 1, z)

    # ---------------------------------------------------------------- étage 1 : la loi
    def _loi(self):
        loi, nd = self.loi, self.nd
        self.we_occ, self.we_trav = {}, {}
        for n, q in self.pers.items():
            # L7 : 11 h de repos entre deux journées
            for d in range(self.dmin, nd):
                if not loi["repos_weekend"] and (self.js(d) >= 5 or self.js(d + 1) >= 5):
                    continue
                for e1, l1 in self.choix(n, d):
                    for e2, l2 in self.choix(n, d + 1):
                        if self.const(l1) and self.const(l2):
                            continue
                        if 1440 - e1["fin"] + e2["debut"] < loi["repos_min"]:
                            self.add(l1 + l2 <= 1, "L7")
            # L10 : 5 jours au plus par semaine, 2 jours libres qui se suivent
            k = loi["conge_hebdo_jours"]
            for w in range(self.sem(1), self.sem(nd) + 1):
                lundi = 7 * w - self.wd1 + 1
                semaine = list(range(lundi, lundi + 7))
                if all(self.const(self.W(n, d)) for d in semaine):
                    continue
                if sum(1 for d in semaine if self.Wimp(n, d)) <= loi["jours_max_semaine"]:
                    self.add(sum(self.W(n, d) for d in semaine) <= loi["jours_max_semaine"], "L10")
                paires = []
                for i in range(7 - k + 1):
                    bloc = [self.occ(n, d) for d in semaine[i:i + k]]
                    if any(self.const(o) and o == 1 for o in bloc):
                        continue
                    if all(self.const(o) for o in bloc):
                        paires = None
                        break
                    b = self.bool_(f"libre_{n}_{w}_{i}")
                    for o in bloc:
                        self.m.add(b <= 1 - o)
                    paires.append(b)
                if paires:
                    self.add(sum(paires) >= 1, "L10")
            # L11 : jamais 3 week-ends travaillés de suite
            samedis = [d for d in range(1 - 7, nd + 1) if self.js(d) == 5 and d + 1 >= 1]
            hist = list(q.get("avant", {}).get("weekends", []))
            suite = []
            L = loi["weekends_suite_max"]
            if samedis:
                for i in range(L, 0, -1):
                    s = samedis[0] - 7 * i
                    if len(hist) >= i:
                        suite.append(1 if hist[-i] else 0)
                    else:
                        suite.append(1 if (self.Wimp(n, s) or self.Wimp(n, s + 1)
                                           or (self.Wimp(n, s - 1) and self.fixe[n, s - 1]["fin"] > 1440)) else 0)
            for s in samedis:
                y = self.ou([self.occ(n, s), self.occ(n, s + 1)], f"we_{n}_{s}")
                self.we_occ[n, s] = y
                suite.append(y)
                if s <= nd:
                    jours_mois = [d for d in (s, s + 1) if 1 <= d <= nd]
                    sans_nuit = all(e["fin"] <= 1440 for d in (s - 1, s) for e, _ in self.choix(n, d))
                    self.we_trav[n, s] = y if (sans_nuit and len(jours_mois) == 2) else \
                        self.ou([self.W(n, d) for d in jours_mois], f"wet_{n}_{s}")
            for i in range(len(suite) - L):
                bloc = suite[i:i + L + 1]
                if all(self.const(e) for e in bloc):
                    continue
                self.add(sum(bloc) <= L, "L11")

    # ---------------------------------------------------------------- étages 2 et 3 : la maison et les personnes
    def _personnes(self):
        nd = self.nd
        self.minutes, self.nbp = {}, {}
        for n, q in self.pers.items():
            W = lambda d: self.W(n, d)                                   # noqa: E731
            jours = range(self.dmin, nd + 1)
            longs = lambda d: sum(l for e, l in self.choix(n, d) if e["long"])   # noqa: E731

            def fenetres(L, valeur, impose, famille):
                for a in range(self.dmin, nd - L + 1):
                    win = range(a, a + L + 1)
                    if win[-1] < 1 or sum(1 for d in win if impose(d)) > L:
                        continue
                    vals = [valeur(d) for d in win]
                    if all(self.const(v) for v in vals):
                        continue
                    self.add(sum(vals) <= L, famille)

            if q.get("max_affilee"):
                fenetres(q["max_affilee"], W, lambda d: self.Wimp(n, d), "M8")
            if q.get("max_longs_affilee"):
                fenetres(q["max_longs_affilee"], longs,
                         lambda d: self.Wimp(n, d) and self.fixe[n, d]["long"], "M8")
            br = q.get("bloc_repos")
            if br:
                J, R = br["jours"], br["repos"]
                for a in range(self.dmin, nd - J + 2):
                    bloc = [W(d) for d in range(a, a + J)]
                    for r in range(R):
                        for autre in (a + J + r, a - 1 - r):
                            if not self.dmin <= autre <= nd:
                                continue
                            vals = bloc + [W(autre)]
                            if all(self.const(v) for v in vals):
                                continue
                            self.add(sum(vals) <= J, "M8")

            # week-ends du mois
            wk = q.get("weekends")
            samedis = [s for (nn, s) in self.we_trav if nn == n]
            ys = [self.we_trav[n, s] for s in samedis]
            if wk:
                absences = set(q.get("absences", []))
                dispo = sum(1 for s in samedis if not any(d in absences for d in (s, s + 1) if 1 <= d <= nd))
                imposes = sum(1 for y in ys if self.const(y) and y == 1)
                if wk.get("max") is not None and imposes <= wk["max"]:
                    self.add(sum(ys) <= wk["max"], "M7")
                if wk.get("min"):
                    self.add(sum(ys) >= min(wk["min"], dispo), "M7")
                if wk.get("entier"):
                    for s in samedis:
                        if s >= 1 and s + 1 <= nd and not (self.const(W(s)) and self.const(W(s + 1))):
                            self.add(W(s) == W(s + 1), "M7")
                if wk.get("cible") is not None:
                    e = self.ent(0, 6, f"we_ecart_{n}")
                    self.m.add(e >= sum(ys) - wk["cible"])
                    self.m.add(e >= wk["cible"] - sum(ys))
                    self.cout("weekends", 2, e)
            if not (wk and wk.get("entier")):
                for s in samedis:                       # un week-end entier plutôt qu'une moitié
                    if s >= 1 and s + 1 <= nd and not (self.const(W(s)) and self.const(W(s + 1))):
                        h = self.bool_(f"demi_{n}_{s}")
                        self.m.add(h >= W(s) - W(s + 1))
                        self.m.add(h >= W(s + 1) - W(s))
                        self.cout("weekends", 1, h)

            # nombre de fois par poste
            cnt = {}
            tous = set(q.get("postes", [])) | {e["poste"] for (nn, d), e in self.fixe.items() if nn == n and d >= 1}
            for p in tous:
                cnt[p] = sum(self.lit(n, d, p) for d in range(1, nd + 1))
            self.nbp[n] = cnt

            for qu in q.get("quotas", []):
                if qu.get("periode", "mois") == "semaine":
                    periodes = [[d for d in range(1, nd + 1) if self.sem(d) == w]
                                for w in range(self.sem(1), self.sem(nd) + 1)]
                else:
                    periodes = [list(range(1, nd + 1))]
                for per in periodes:
                    tot = sum(self.lit(n, d, p) for d in per for p in qu["postes"])
                    imp = sum(1 for d in per if self.Wimp(n, d) and self.fixe[n, d]["poste"] in qu["postes"])
                    if qu.get("max") is not None and imp <= qu["max"]:
                        self.add(tot <= qu["max"], "QUOTAS")
                    if qu.get("min") is not None:
                        self.add(tot >= qu["min"], "QUOTAS")
                    if qu.get("min_souhaite") is not None:
                        z = self.ent(0, 31, f"qs_{n}")
                        self.m.add(z >= qu["min_souhaite"] - tot)
                        self.cout("preferences", 4, z)

            for groupe in q.get("jamais_de_suite", []):
                for d in range(max(self.dmin, 0), nd):
                    a = sum(self.lit(n, d, p) for p in groupe)
                    b = sum(self.lit(n, d + 1, p) for p in groupe)
                    if not (self.const(a) and self.const(b)):
                        self.add(a + b <= 1, "PERSONNES")

            for cp in q.get("comparaisons", []):
                self.add(cnt.get(cp["plus"], 0) >= cnt.get(cp["moins"], 0) + 1, "PERSONNES")

            bl = q.get("bloc_libre")
            if bl:
                N, X = bl["jours"], bl.get("fois", 1)
                debuts = {}
                for a in range(1, nd - N + 2):
                    if any(self.Wimp(n, d) for d in range(a, a + N)):
                        continue
                    s_ = self.bool_(f"bloc_{n}_{a}")
                    for d in range(a, a + N):
                        self.m.add(s_ <= 1 - W(d))
                    debuts[a] = s_
                for a in debuts:
                    proches = [debuts[b] for b in range(a, a + N) if b in debuts]
                    if len(proches) > 1 and X > 1:
                        self.m.add_at_most_one(proches)
                self.add(sum(debuts.values()) >= X, "PERSONNES")

            for rq in q.get("requis", []):
                d = rq["jour"]
                if rq.get("postes"):
                    self.add(sum(self.lit(n, d, p) for p in rq["postes"]) == 1, "PERSONNES")
                else:
                    self.add(W(d) == 1, "PERSONNES")

            # heures du mois
            mn = q.get("deja_compte", 0) + sum(e["compte"] * l for d in range(1, nd + 1) for e, l in self.choix(n, d))
            self.minutes[n] = mn
            h = q.get("heures", {})
            maxi = [v for v in (h.get("max"), q.get("quota_annee_reste"), q.get("plafond_rythme")) if v is not None]
            if maxi:
                self.add(mn <= min(maxi), "HEURES")
            if h.get("min") is not None:
                self.add(mn >= h["min"], "HEURES")
            borne = 31 * 1440
            if h.get("fenetre"):
                lo, hi = h["fenetre"]
                sous, sur = self.ent(0, borne, f"sous_{n}"), self.ent(0, borne, f"sur_{n}")
                self.m.add(sous >= lo - mn)
                self.m.add(sur >= mn - hi)
                self.cout("heures", 20, sous)
                self.cout("heures", 20, sur)
            if h.get("cible") is not None:
                ec = self.ent(0, borne, f"ecart_{n}")
                self.m.add(ec >= mn - h["cible"])
                self.m.add(ec >= h["cible"] - mn)
                self.cout("heures", 1, ec)

            # heures de la semaine
            smax = q.get("semaine_max")
            if smax is not None:
                tot = {}
                for w in range(self.sem(1), self.sem(nd) + 1):
                    lundi = 7 * w - self.wd1 + 1
                    tot[w] = sum(e["compte"] * l for d in range(lundi, lundi + 7) for e, l in self.choix(n, d))
                if q.get("semaine_mode", "strict") == "alerte":
                    pass                                # permis : le contrôle prévient, le moteur ne bloque pas
                elif q.get("semaine_mode", "strict") == "moyenne2":
                    for w in range(self.sem(1), self.sem(nd)):
                        if not self.const(tot[w] + tot[w + 1]):
                            self.add(tot[w] + tot[w + 1] <= 2 * smax, "SEMAINE")
                else:
                    for w, v in tot.items():
                        if not self.const(v):
                            self.add(v <= smax, "SEMAINE")

    # ---------------------------------------------------------------- règles souhaitées
    def _souhaits(self):
        nd, maison = self.nd, self.maison
        fixes = [n for n, q in self.pers.items() if q.get("statut") == "fixe"]
        fmw = maison.get("fixes_max_weekend")
        if fmw is not None:
            for s in sorted({s for (_, s) in self.we_trav}):
                ys = [self.we_trav[n, s] for n in fixes if (n, s) in self.we_trav]
                if len(ys) > fmw:
                    e = self.ent(0, len(ys), f"wef_{s}")
                    self.m.add(e >= sum(ys) - fmw)
                    self.cout("weekends", 4, e)
        sg = maison.get("sans_groupe")
        for n, q in self.pers.items():
            W = lambda d: self.W(n, d)                                   # noqa: E731
            # jours de repos isolés (travail la veille et le lendemain)
            for d in range(2, nd):
                if self.Wimp(n, d) or (self.const(W(d - 1)) and self.const(W(d + 1)) and self.const(W(d))):
                    continue
                if (self.const(W(d - 1)) and W(d - 1) == 0) or (self.const(W(d + 1)) and W(d + 1) == 0):
                    continue
                z = self.bool_(f"iso_{n}_{d}")
                self.m.add(z >= W(d - 1) + W(d + 1) - W(d) - 1)
                self.cout("repos_isoles", 6, z)
            # pas trop longtemps sans un poste du groupe (continuité)
            if sg and n in sg.get("personnes", fixes):
                F = sg["fenetre"]
                absences = set(q.get("absences", []))
                for a in range(1, nd - F + 2):
                    win = range(a, a + F)
                    if sum(1 for d in win if d not in absences) < sg.get("presents_min", F):
                        continue
                    tot = sum(self.lit(n, d, p) for d in win for p in sg["postes"])
                    if self.const(tot):
                        continue
                    g = self.bool_(f"trou_{n}_{a}")
                    self.m.add(g >= 1 - tot)
                    self.cout("repos_isoles", 1, g)
            # variété entre ses postes
            cnt = self.nbp[n]
            var = q.get("variete", [])
            for p in var:
                for r in var:
                    if p != r and not (self.const(cnt.get(p, 0)) and self.const(cnt.get(r, 0))):
                        v = self.ent(0, 31, f"var_{n}_{p}_{r}")
                        self.m.add(v >= cnt.get(p, 0) - cnt.get(r, 0) - 1)
                        self.cout("variete", 4, v)
            # pas toujours le même accompagnement : au-delà de `part_max` % de ses accompagnements du mois sur un
            # seul poste (une case de tolérance), chaque case en trop coûte, au niveau des week-ends (donc avant le
            # confort, mais jamais au prix d'un intérim ni des heures).
            part = q.get("part_max")
            if part and len(var) > 1:
                tot = sum(cnt.get(r, 0) for r in var)
                if not self.const(tot):
                    for p in var:
                        if self.const(cnt.get(p, 0)):
                            continue
                        v = self.ent(0, 31, f"part_{n}_{p}")
                        self.m.add(100 * v >= 100 * cnt[p] - int(part) * tot - 100)
                        self.cout("weekends", 6, v)
            for p, cible in q.get("cibles_postes", {}).items():
                c = cnt.get(int(p), 0)
                v = self.ent(0, 31, f"cib_{n}_{p}")
                self.m.add(v >= c - cible)
                self.m.add(v >= cible - c)
                self.cout("variete", 3, v)
            # même poste le samedi et le dimanche
            if maison.get("meme_poste_weekend", True):
                for d in range(1, nd):
                    if self.js(d) != 5:
                        continue
                    for p in q.get("postes", []):
                        a, b = self.lit(n, d, p), self.lit(n, d + 1, p)
                        if self.const(a) and self.const(b):
                            continue
                        z = self.bool_(f"wep_{n}_{d}_{p}")
                        self.m.add(z >= a - b)
                        self.cout("preferences", 5 if q.get("statut") == "fixe" else 1, z)
            # mêmes jours qu'une autre personne
            for autre in q.get("memes_jours", []):
                for d in range(1, nd + 1):
                    a, b = W(d), self.W(autre, d)
                    if (self.const(a) and a == 0) or (self.const(b) and b == 0):
                        continue
                    z = self.bool_(f"pair_{n}_{d}")
                    self.m.add(z <= a)
                    self.m.add(z <= b)
                    self.cout("preferences", -1, z)

    # ---------------------------------------------------------------- lecture d'une solution
    def lire(self, solveur) -> dict:
        cases = []
        for (n, d), e in self.fixe.items():
            if d >= 1:
                cases.append({"jour": d, "poste": e["poste"], "personne": n})
        for (n, d), vs in self.x.items():
            for p, v in vs.items():
                if solveur.value(v):
                    cases.append({"jour": d, "poste": p, "personne": n})
        cases.sort(key=lambda c: (c["jour"], c["personne"]))
        manques = []
        for (b, d), v in sorted(self.manque.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            nb = solveur.value(v)
            if nb and self.besoins[b].get("manque", "interim") != "facultatif":
                manques.append({"jour": d, "besoin": b, "nombre": nb})
        return {"cases": cases, "manques": manques}

    def indices(self, plan):
        """Point de départ pour le solveur à partir d'un planning."""
        self.m.clear_hints()
        pris = {(c["personne"], c["jour"]): c["poste"] for c in plan["cases"]}
        for (n, d), vs in self.x.items():
            for p, v in vs.items():
                self.m.add_hint(v, 1 if pris.get((n, d)) == p else 0)


def _solveur(temps, coeurs, graine=7):
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = max(0.2, float(temps))
    s.parameters.num_workers = coeurs
    s.parameters.random_seed = graine
    return s


def _expr(termes):
    return sum(p * e for p, e in termes)


def creer(pb: dict, temps: float = 60.0, coeurs: int = 4, depart: dict | None = None,
          ebauche: float = 0.35) -> dict:
    """Cherche le meilleur planning du mois, niveau de priorité par niveau de priorité."""
    t0 = time.time()
    mo = Modele(pb)
    ordre = [k for k in pb.get("priorites", PRIORITES_DEFAUT) if k in mo.niveaux]
    ordre += [k for k in PRIORITES_DEFAUT if k not in ordre]
    actifs = [k for k in ordre if mo.niveaux[k]]
    if depart:
        mo.indices(depart)
    parts = {"jamais_interim": 1.0, "interim": 3.0}
    total = sum(parts.get(k, 1.0) for k in actifs) or 1.0
    plan, niveaux, statut = None, [], "SANS_OBJECTIF"
    reste_parts = total
    if len(actifs) > 2 and ebauche > 0:
        # Ébauche : un premier planning équilibré sur toutes les lignes à la fois. Il sert seulement de
        # point de départ ; l'ordre strict des priorités est appliqué ensuite, ligne par ligne.
        poids = {"jamais_interim": 10 ** 7, "interim": 10 ** 5, "interim_reparti": 10 ** 3, "heures": 1,
                 "weekends": 600, "repos_isoles": 100, "variete": 30, "preferences": 20}
        mo.m.minimize(sum(poids[k] * _expr(mo.niveaux[k]) for k in actifs))
        s = _solveur(temps * ebauche, coeurs)
        if s.solve(mo.m) in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            plan = mo.lire(s)
            statut = "OK"
            mo.indices(plan)
    for k in actifs or [None]:
        restant = temps - (time.time() - t0)
        part = parts.get(k, 1.0)
        budget = max(1.0, restant * part / reste_parts) if k else max(1.0, restant)
        reste_parts -= part
        s = _solveur(budget, coeurs)
        if k:
            mo.m.minimize(_expr(mo.niveaux[k]))
        st = s.solve(mo.m)
        if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            if plan is None:
                nom = s.status_name(st)
                return {"statut": "IMPOSSIBLE" if st == cp_model.INFEASIBLE else nom,
                        "blocages": diagnostiquer(pb, coeurs) if st == cp_model.INFEASIBLE else [],
                        "avertissements": mo.avertissements, "duree": round(time.time() - t0, 2)}
            niveaux.append({"niveau": k, "valeur": None, "optimal": False})
            continue
        plan = mo.lire(s)
        statut = "OK"
        if k:
            val = int(round(s.objective_value))
            positif = all(p >= 0 for p, _ in mo.niveaux[k])
            niveaux.append({"niveau": k, "valeur": val, "optimal": st == cp_model.OPTIMAL or (positif and val == 0),
                            "borne": int(round(s.best_objective_bound))})
            mo.m.add(_expr(mo.niveaux[k]) <= val)
            mo.indices(plan)
    return {"statut": statut, **plan, "niveaux": niveaux, "avertissements": mo.avertissements,
            "duree": round(time.time() - t0, 2)}


def admet(pb: dict, plan: dict, coeurs: int = 4) -> bool:
    """Vrai si le moteur accepte ce planning tel quel (sert aux essais croisés avec le contrôle)."""
    mo = Modele(pb)
    vus = {}
    for c in plan["cases"]:
        cle = (c["personne"], c["jour"])
        if cle in vus:
            return False
        vus[cle] = c["poste"]
    for cle, p in vus.items():
        if cle in mo.fixe:
            if mo.fixe[cle]["poste"] != p:
                return False
        elif p not in mo.x.get(cle, {}):
            return False
    for cle, e in mo.fixe.items():
        if cle[1] >= 1 and cle not in vus:
            return False
    for cle, vs in mo.x.items():
        for p, v in vs.items():
            mo.m.add(v == (1 if vus.get(cle) == p else 0))
    return _solveur(10, coeurs).solve(mo.m) in (cp_model.OPTIMAL, cp_model.FEASIBLE)


def evaluer(pb: dict, plan: dict, coeurs: int = 4) -> dict | None:
    """Note un planning existant ligne par ligne (les mêmes lignes que les priorités). None s'il est refusé."""
    mo = Modele(pb)
    pris = {(c["personne"], c["jour"]): c["poste"] for c in plan["cases"]}
    for cle, vs in mo.x.items():
        for p, v in vs.items():
            mo.m.add(v == (1 if pris.get(cle) == p else 0))
    notes = {}
    for k, termes in mo.niveaux.items():
        if not termes:
            continue
        mo.m.minimize(_expr(termes))
        s_ = _solveur(10, coeurs)
        if s_.solve(mo.m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        notes[k] = int(round(s_.objective_value))
    return notes


def diagnostiquer(pb: dict, coeurs: int = 4, temps: float = 5.0) -> list[str]:
    """Quand aucune solution n'existe : quelles familles de règles, une fois relâchées, débloquent le planning."""
    debloque = []
    for fam in FAMILLES:
        mo = Modele(pb, sans=frozenset([fam]))
        st = _solveur(temps, coeurs).solve(mo.m)
        if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            debloque.append(fam)
    return debloque


def reparer(pb: dict, plan_avant: dict, solutions: int = 3, max_changements: int = 6,
            temps: float = 9.0, coeurs: int = 4, remplacants_dabord: bool = False,
            a_couvrir: list | None = None) -> list[dict]:
    """
    Après une modification du problème (absent, besoin changé, présence requise), cherche les
    meilleures réparations : d'abord aucun poste « jamais en intérim » vide, puis le moins
    d'intérim, puis le moins de cases changées, puis les heures et les repos isolés.
    Rend jusqu'à `solutions` réparations différentes, de la meilleure à la moins bonne.

    `remplacants_dabord` : une nouvelle case est donnée de préférence à un remplaçant ; un fixe n'est
    déplacé ou ajouté que si aucun remplaçant ne peut (l'intérim reste le dernier recours).

    `a_couvrir` : des places [besoin, jour] d'un poste « peut rester vide » qu'il faut quand même essayer de
    donner à quelqu'un de l'équipe (une absence sur un poste qu'on remplace, mais jamais par l'intérim).
    Laisser une de ces places vide coûte plus que quelques cases changées, et moins qu'un intérim ailleurs.
    """
    t0 = time.time()
    mo = Modele(pb)
    avant = {(c["personne"], c["jour"]): c["poste"] for c in plan_avant["cases"]}
    chg, nouveaux = [], {}
    for (n, d), vs in mo.x.items():
        p0 = avant.get((n, d))
        if p0 is not None and p0 in vs:
            c = mo.bool_(f"chg_{n}_{d}")
            mo.m.add(c == 1 - vs[p0])
            chg.append(c)
            for p, v in vs.items():
                if p != p0:
                    nouveaux[n, d, p] = v
        else:
            if vs:
                chg.append(sum(vs.values()))
            for p, v in vs.items():
                nouveaux[n, d, p] = v
    nb_chg = sum(chg) if chg else 0
    if chg:
        mo.m.add(nb_chg <= max_changements)
    N = mo.niveaux
    obj = (10 ** 7 * _expr(N["jamais_interim"]) + 10 ** 5 * _expr(N["interim"]) + 10 ** 3 * _expr(N["interim_reparti"])
           + 10 ** 4 * nb_chg + _expr(N["heures"]) + 300 * _expr(N["repos_isoles"]) + 50 * _expr(N["weekends"]))
    if remplacants_dabord:
        # Toucher un fixe coûte plus qu'une case changée de plus chez un remplaçant, et bien moins qu'un intérim.
        fixes = {n for n, q in mo.pers.items() if q.get("statut") != "remplacant"}
        touche = [v for (n, d, p), v in nouveaux.items() if n in fixes]
        if touche:
            obj = obj + 15 * 10 ** 3 * sum(touche)
    vides = [mo.manque[b, d] for b, d in (a_couvrir or []) if (b, d) in mo.manque]
    if vides:
        obj = obj + 4 * 10 ** 4 * sum(vides)
    mo.m.minimize(obj)
    mo.indices(plan_avant)
    sorties = []
    for i in range(solutions):
        restant = temps - (time.time() - t0)
        if restant <= 0.3:
            break
        s = _solveur(restant / (solutions - i), coeurs)
        st = s.solve(mo.m)
        if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            break
        plan = mo.lire(s)
        apres = {(c["personne"], c["jour"]): c["poste"] for c in plan["cases"]}
        changements = [{"personne": n, "jour": d, "avant": avant.get((n, d)), "apres": apres.get((n, d))}
                       for (n, d) in sorted(set(avant) | set(apres))
                       if avant.get((n, d)) != apres.get((n, d)) and d >= 1]
        sorties.append({"statut": "OK", **plan, "changements": changements,
                        "interim": sum(m_["nombre"] for m_ in plan["manques"]),
                        "optimal": st == cp_model.OPTIMAL, "duree": round(time.time() - t0, 2)})
        pris = [v for v in nouveaux.values() if s.value(v)]
        if pris:                                   # interdire exactement ce jeu de nouvelles cases
            mo.m.add(sum(pris) <= len(pris) - 1)
        elif nouveaux:                             # la solution ne plaçait personne : en exiger une qui place quelqu'un
            mo.m.add(sum(nouveaux.values()) >= 1)
        else:
            break
    return sorties


# -------------------------------------------------------------------- modifications types
def declarer_absence(pb: dict, plan: dict, personne: int, jours: list[int]) -> dict:
    """
    Rend un nouveau problème où la personne est absente ces jours-là.
    Règle M13 : les heures prévues d'un absent comptent comme faites (elles passent dans « déjà compté »).
    """
    pb = copy.deepcopy(pb)
    q = next(x for x in pb["personnes"] if x["id"] == personne)
    postes = {p["id"]: p for p in pb["postes"]}
    credit = 0
    for c in plan["cases"]:
        if c["personne"] == personne and c["jour"] in jours:
            s = next((s for s in q.get("poses", []) if s["jour"] == c["jour"]), None)
            if s is not None:
                credit += s.get("compte", postes[c["poste"]]["compte"] if c["poste"] is not None else 0)
            else:
                credit += postes[c["poste"]]["compte"]
    q["poses"] = [s for s in q.get("poses", []) if s["jour"] not in jours]
    q["requis"] = [r for r in q.get("requis", []) if r["jour"] not in jours]
    q["absences"] = sorted(set(q.get("absences", [])) | set(jours))
    q["deja_compte"] = q.get("deja_compte", 0) + credit
    return pb


def changer_besoin(pb: dict, besoin: int, jour: int, nombre: int) -> dict:
    """Rend un nouveau problème où le besoin vaut `nombre` ce jour-là."""
    pb = copy.deepcopy(pb)
    b = next(x for x in pb["besoins"] if x["id"] == besoin)
    b.setdefault("exceptions", {})[str(jour)] = nombre
    return pb


def exiger_presence(pb: dict, personne: int, jour: int, postes: list[int] | None = None) -> dict:
    """Rend un nouveau problème où la personne doit travailler ce jour-là (sur ces postes si précisé)."""
    pb = copy.deepcopy(pb)
    q = next(x for x in pb["personnes"] if x["id"] == personne)
    q.setdefault("requis", []).append({"jour": jour, **({"postes": postes} if postes else {})})
    return pb
