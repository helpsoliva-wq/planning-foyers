# -*- coding: utf-8 -*-
"""
Contrôle indépendant d'un planning.

Ce fichier ne dépend PAS du moteur (aucun import d'OR-Tools, aucun import de moteur.py).
Il relit un planning terminé et vérifie chaque règle obligatoire et chaque compteur,
en minutes entières. Un planning avec une faute ne peut pas être validé.

Entrée : le problème (voir docs/FORMAT.md) et un planning :
    {"cases":  [{"jour": 12, "poste": 3, "personne": 7}, ...],
     "manques": [{"jour": 12, "besoin": 0, "nombre": 1}, ...]}
Sortie : {"fautes": [...], "alertes": [...], "compteurs": {...}, "mesures": {...}}

Tout est en numéros : aucun nom de personne ni de poste ne passe ici.
"""
from __future__ import annotations

import calendar

LOI_DEFAUT = {
    "repos_min": 660,            # 11 h de repos entre deux journées (CCT 3.12 al. 1)
    "repos_weekend": True,       # garder les 11 h aussi le week-end (plus strict, jamais faux)
    "jours_max_semaine": 5,      # au plus 5 jours de travail par semaine (CCT 3.12)
    "conge_hebdo_jours": 2,      # 48 h de congé de suite = 2 jours libres qui se suivent
    "weekends_suite_max": 2,     # jamais 3 week-ends travaillés de suite
}


def controler(pb: dict, plan: dict) -> dict:
    fautes: list[dict] = []
    alertes: list[dict] = []

    def faute(code, detail, personne=None, jour=None, impose=False):
        (alertes if impose else fautes).append(
            {"code": code, "personne": personne, "jour": jour, "detail": detail,
             **({"impose": True} if impose and not detail.endswith("sur l'année") else {})})

    an, mo = pb["annee"], pb["mois"]
    nd = calendar.monthrange(an, mo)[1]
    wd1 = calendar.weekday(an, mo, 1)          # 0 = lundi

    def js(d):                                 # jour de la semaine d'un jour (même ≤ 0 ou > nd)
        return (wd1 + d - 1) % 7

    def semaine(d):                            # numéro de semaine civile (lundi → dimanche)
        return (wd1 + d - 1) // 7

    feries = set(pb.get("feries", []))
    loi = {**LOI_DEFAUT, **pb.get("loi", {})}
    postes = {p["id"]: p for p in pb["postes"]}
    pers = {q["id"]: q for q in pb["personnes"]}
    besoins = {b["id"]: b for b in pb.get("besoins", [])}

    def actif(objet, d):
        """Un poste est-il ouvert (ou un besoin valable) le jour d ?"""
        if objet.get("dates") is not None:
            return d in objet["dates"]
        if d in feries and objet.get("feries") is not None:
            return bool(objet["feries"])
        return js(d) in objet.get("jours", (0, 1, 2, 3, 4, 5, 6))

    def nombre_voulu(b, d):
        """Combien de personnes le besoin b demande le jour d."""
        if str(d) in b.get("exceptions", {}):
            return b["exceptions"][str(d)]
        if d in feries and b.get("nombre_ferie") is not None:
            return b["nombre_ferie"]
        nb = b["nombre"]
        return nb[js(d)] if isinstance(nb, list) else nb

    # ------------------------------------------------------------------ lecture du planning
    T: dict[int, dict[int, dict]] = {n: {} for n in pers}     # T[personne][jour] = journée de travail
    for n, q in pers.items():
        for h in q.get("avant", {}).get("jours", []):
            T[n][h["j"]] = {"debut": h["debut"], "fin": h["fin"], "compte": h.get("compte", 0),
                            "long": bool(h.get("long", False)), "poste": h.get("poste"), "impose": True}
    poses = {(n, s["jour"]): s for n, q in pers.items() for s in q.get("poses", [])}

    for c in plan.get("cases", []):
        n, d, p = c.get("personne"), c.get("jour"), c.get("poste")
        if n not in pers or not isinstance(d, int) or not 1 <= d <= nd or (p is not None and p not in postes):
            faute("FORMAT", f"case illisible : {c}")
            continue
        if d in T[n]:
            faute("DOUBLE", "deux cases le même jour pour la même personne", n, d)
            continue
        q, s = pers[n], poses.get((n, d))
        est_pose = s is not None and s.get("poste") == p
        if p is None:
            if not est_pose:
                faute("FORMAT", "case sans poste qui n'est pas une case déjà posée", n, d)
                continue
            e = {"debut": s["debut"], "fin": s["fin"], "compte": s.get("compte", 0),
                 "long": bool(s.get("long", False)), "poste": None}
        else:
            po = postes[p]
            e = {"debut": po["debut"], "fin": po["fin"], "compte": po["compte"],
                 "long": bool(po.get("long", False)), "poste": p}
            if est_pose:
                for k in ("debut", "fin", "compte"):
                    if k in s:
                        e[k] = s[k]
        e["impose"] = est_pose
        if not est_pose:
            if p not in q.get("postes", []):
                faute("P1", f"la personne ne fait pas le poste {p}", n, d)
            if d in q.get("absences", []):
                faute("ABSENT", "la personne est absente ce jour-là", n, d)
            if js(d) in q.get("jours_semaine_impossibles", []):
                faute("P10", "jour de la semaine impossible pour cette personne", n, d)
            if not actif(postes[p], d):
                faute("POSTE_FERME", f"le poste {p} n'existe pas ce jour-là", n, d)
        T[n][d] = e

    for (n, d), s in poses.items():
        e = T[n].get(d)
        if e is None or e["poste"] != s.get("poste") or not e["impose"]:
            faute("P13", "une case déjà posée a été retirée ou changée", n, d)

    def occupe(n, d):
        """Vrai si la personne travaille au moins une minute ce jour-là (nuit de la veille comprise)."""
        return d in T[n] or (d - 1 in T[n] and T[n][d - 1]["fin"] > 1440)

    def imposes(n, jours):
        return all(T[n][d]["impose"] for d in jours if d in T[n])

    compteurs = {}
    mesures = {"repos_isoles": 0, "ecart_cible": 0, "hors_fenetre": 0, "quota_souhaite_manque": 0}
    premiere_sem, derniere_sem = semaine(1), semaine(nd)

    # ------------------------------------------------------------------ règles par personne
    for n, q in pers.items():
        t = T[n]
        jours = sorted(t)
        mois = [d for d in jours if d >= 1]

        # L7 : 11 h de repos entre deux journées, sur les vrais horaires
        for a, b in zip(jours, jours[1:]):
            if b < 1:
                continue
            repos = (b * 1440 + t[b]["debut"]) - (a * 1440 + t[a]["fin"])
            if repos < loi["repos_min"]:
                if not loi["repos_weekend"] and (js(a) >= 5 or js(b) >= 5):
                    continue
                faute("L7", f"repos de {repos} min entre le jour {a} et le jour {b} (minimum {loi['repos_min']})",
                      n, b, impose=imposes(n, (a, b)))

        # L10 : 5 jours au plus par semaine, 2 jours libres qui se suivent
        min_sem = {}
        for w in range(premiere_sem, derniere_sem + 1):
            lundi = 7 * w - wd1 + 1
            sem = list(range(lundi, lundi + 7))
            trav = [d for d in sem if d in t]
            min_sem[w] = sum(t[d]["compte"] for d in trav)
            if not any(d >= 1 for d in trav):
                continue
            if len(trav) > loi["jours_max_semaine"]:
                faute("L10a", f"{len(trav)} jours de travail dans la semaine du jour {lundi}", n, max(lundi, 1),
                      impose=imposes(n, trav))
            k = loi["conge_hebdo_jours"]
            libre = [not occupe(n, d) for d in sem]
            if not any(all(libre[i:i + k]) for i in range(7 - k + 1)):
                faute("L10b", f"pas {k} jours libres de suite dans la semaine du jour {lundi}", n, max(lundi, 1),
                      impose=imposes(n, trav))

        # L11 : jamais 3 week-ends travaillés de suite
        samedis = [d for d in range(1 - 7, nd + 1) if js(d) == 5 and d + 1 >= 1]
        we = [(s, occupe(n, s) or occupe(n, s + 1)) for s in samedis]
        hist = list(q.get("avant", {}).get("weekends", []))
        nb_avant = loi["weekends_suite_max"]
        if samedis:
            avant = []
            for i in range(nb_avant, 0, -1):
                s = samedis[0] - 7 * i
                if len(hist) >= i:
                    avant.append((s, bool(hist[-i])))
                else:
                    avant.append((s, occupe(n, s) or occupe(n, s + 1)))
            suite = avant + we
            L = loi["weekends_suite_max"]
            for i in range(len(suite) - L):
                bloc = suite[i:i + L + 1]
                if all(x[1] for x in bloc) and bloc[-1][0] + 1 >= 1:
                    jb = [d for s, _ in bloc for d in (s, s + 1)]
                    faute("L11", f"{L + 1} week-ends travaillés de suite", n, max(bloc[-1][0], 1),
                          impose=imposes(n, jb))

        # M8 : jours d'affilée
        L = q.get("max_affilee")
        if L:
            for a in range(min(jours, default=1), nd - L + 1):
                win = range(a, a + L + 1)
                if win[-1] >= 1 and all(d in t for d in win):
                    faute("M8a", f"plus de {L} jours d'affilée (du {a} au {win[-1]})", n, win[-1], impose=imposes(n, win))
        L = q.get("max_longs_affilee")
        if L:
            for a in range(min(jours, default=1), nd - L + 1):
                win = range(a, a + L + 1)
                if win[-1] >= 1 and all(d in t and t[d]["long"] for d in win):
                    faute("M8b", f"plus de {L} longues journées d'affilée (du {a} au {win[-1]})", n, win[-1],
                          impose=imposes(n, win))
        br = q.get("bloc_repos")
        if br:
            J, R = br["jours"], br["repos"]
            vus = set()
            for a in range(min(jours, default=1), nd - J + 2):
                bloc = range(a, a + J)
                if not all(d in t for d in bloc):
                    continue
                for r in range(R):
                    for autre in (a + J + r, a - 1 - r):
                        if autre in t and max(max(bloc), autre) >= 1 and (a, autre) not in vus:
                            vus.add((a, autre))
                            faute("P5", f"bloc de {J} jours (dès le {a}) sans {R} jours de repos (travail le {autre})",
                                  n, max(autre, 1), impose=imposes(n, list(bloc) + [autre]))

        # M7 : week-ends du mois
        wk = q.get("weekends")
        we_mois = [s for s in samedis if s <= nd]
        nb_we = sum(1 for s in we_mois if any(d in t for d in (s, s + 1) if 1 <= d <= nd))
        if wk:
            abs_ = set(q.get("absences", []))
            dispo = sum(1 for s in we_mois if not any(d in abs_ for d in (s, s + 1) if 1 <= d <= nd))
            if wk.get("max") is not None and nb_we > wk["max"]:
                faute("M7a", f"{nb_we} week-ends travaillés (maximum {wk['max']})", n,
                      impose=all(imposes(n, (s, s + 1)) for s in we_mois))
            if wk.get("min") and nb_we < min(wk["min"], dispo):
                faute("M7b", f"{nb_we} week-end travaillé (minimum {wk['min']})", n)
            if wk.get("entier"):
                for s in we_mois:
                    if s >= 1 and s + 1 <= nd and (s in t) != (s + 1 in t):
                        faute("M7c", "week-end travaillé à moitié", n, s, impose=imposes(n, (s, s + 1)))

        # quotas par groupe de postes (mois ou semaine)
        for qu in q.get("quotas", []):
            groupe = set(qu["postes"])
            if qu.get("periode", "mois") == "semaine":
                periodes = [[d for d in mois if semaine(d) == w] for w in range(premiere_sem, derniere_sem + 1)]
            else:
                periodes = [mois]
            for per in periodes:
                nb = sum(1 for d in per if t[d]["poste"] in groupe)
                if qu.get("max") is not None and nb > qu["max"]:
                    faute("QUOTA_MAX", f"{nb} fois les postes {sorted(groupe)} (maximum {qu['max']})", n,
                          impose=imposes(n, [d for d in per if t[d]["poste"] in groupe]))
                if qu.get("min") is not None and nb < qu["min"]:
                    faute("QUOTA_MIN", f"{nb} fois les postes {sorted(groupe)} (minimum {qu['min']})", n)
                if qu.get("min_souhaite") is not None and nb < qu["min_souhaite"]:
                    mesures["quota_souhaite_manque"] += qu["min_souhaite"] - nb

        # P9 : jamais le même poste (ou groupe de postes) deux jours de suite
        for groupe in q.get("jamais_de_suite", []):
            g = set(groupe)
            for d in mois:
                if d - 1 in t and t[d]["poste"] in g and t[d - 1]["poste"] in g:
                    faute("P9", f"postes {sorted(g)} deux jours de suite", n, d, impose=imposes(n, (d - 1, d)))

        # P8 : plus de A que de B
        for cp in q.get("comparaisons", []):
            na = sum(1 for d in mois if t[d]["poste"] == cp["plus"])
            nb = sum(1 for d in mois if t[d]["poste"] == cp["moins"])
            if na < nb + 1:
                faute("P8", f"poste {cp['plus']} : {na} fois, poste {cp['moins']} : {nb} fois (il en faut plus)", n)

        # P12 : blocs de jours libres
        bl = q.get("bloc_libre")
        if bl:
            nbl, run = 0, 0
            for d in range(1, nd + 1):
                run = 0 if d in t else run + 1
                if run == bl["jours"]:
                    nbl, run = nbl + 1, 0
            if nbl < bl.get("fois", 1):
                faute("P12", f"{nbl} bloc(s) de {bl['jours']} jours libres (il en faut {bl.get('fois', 1)})", n)

        # P10 bis : présence requise
        for rq in q.get("requis", []):
            e = t.get(rq["jour"])
            if e is None or (rq.get("postes") and e["poste"] not in rq["postes"]):
                faute("REQUIS", "présence requise non tenue", n, rq["jour"])

        # heures du mois, de la semaine, quota de l'année
        minutes = q.get("deja_compte", 0) + sum(t[d]["compte"] for d in mois)
        h = q.get("heures", {})
        if h.get("max") is not None and minutes > h["max"]:
            faute("H_MAX", f"{minutes} min prévues, maximum {h['max']}", n)
        if h.get("min") is not None and minutes < h["min"]:
            faute("H_MIN", f"{minutes} min prévues, minimum {h['min']}", n)
        if q.get("quota_annee_reste") is not None and minutes > q["quota_annee_reste"]:
            faute("M3_QUOTA", f"{minutes} min prévues, reste du quota de l'année {q['quota_annee_reste']}", n)
        if h.get("fenetre"):
            lo, hi = h["fenetre"]
            mesures["hors_fenetre"] += max(0, lo - minutes) + max(0, minutes - hi)
        if h.get("cible") is not None:
            mesures["ecart_cible"] += abs(minutes - h["cible"])
        if q.get("plafond_rythme") is not None and minutes > q["plafond_rythme"]:
            faute("M3_RYTHME", f"{minutes} min prévues, plafond du mois pour tenir le quota de l'année : "
                               f"{q['plafond_rythme']}", n)
        smax = q.get("semaine_max")
        if smax is not None:
            mode = q.get("semaine_mode", "strict")
            if mode == "alerte":                      # permis, mais on prévient
                for w, v in min_sem.items():
                    if v > smax:
                        faute("M3_SEMAINE", f"{v} min dans la semaine (repère {smax}) : permis, à surveiller sur l'année",
                              n, max(7 * w - wd1 + 1, 1), impose=True)
            elif mode == "moyenne2":
                for w in range(premiere_sem, derniere_sem):
                    if min_sem[w] + min_sem[w + 1] > 2 * smax:
                        faute("M3_SEMAINE", f"{min_sem[w] + min_sem[w + 1]} min sur 2 semaines (maximum {2 * smax})",
                              n, max(7 * w - wd1 + 1, 1))
            else:
                for w, v in min_sem.items():
                    if v > smax:
                        faute("M3_SEMAINE", f"{v} min dans la semaine (maximum {smax})", n, max(7 * w - wd1 + 1, 1))

        # mesure : jours de repos isolés (travail la veille et le lendemain)
        mesures["repos_isoles"] += sum(1 for d in range(2, nd) if d not in t and d - 1 in t and d + 1 in t)

        compteurs[n] = {
            "minutes": minutes,
            "jours": len(mois),
            "weekends": nb_we,
            "minutes_semaine": {str(w - premiere_sem + 1): v for w, v in min_sem.items()},
            "postes": {str(p): sum(1 for d in mois if t[d]["poste"] == p) for p in sorted({t[d]["poste"] for d in mois if t[d]["poste"] is not None})},
        }

    # ------------------------------------------------------------------ règles de la maison
    # M1 : chaque besoin est tenu, par une personne ou par une case « à remplacer » déclarée
    declare = {}
    for m_ in plan.get("manques", []):
        cle = (m_.get("jour"), m_.get("besoin"))
        if m_.get("besoin") not in besoins or cle in declare:
            faute("FORMAT", f"manque illisible ou en double : {m_}")
            continue
        declare[cle] = m_.get("nombre", 1)
    poste_besoin = {}
    for b in besoins.values():
        for p in b["postes"]:
            if p in poste_besoin:
                faute("FORMAT", f"le poste {p} est dans deux besoins")
            poste_besoin[p] = b["id"]
    tenu = {}
    for n in pers:
        for d, e in T[n].items():
            if d >= 1 and e["poste"] in poste_besoin:
                tenu[d, poste_besoin[e["poste"]]] = tenu.get((d, poste_besoin[e["poste"]]), 0) + 1
    nb_manques = {"interim": 0, "jamais_interim": 0, "facultatif": 0}
    manques_par_jour = {}
    for b in besoins.values():
        mode = b.get("manque", "interim")
        for d in range(1, nd + 1):
            if not actif(b, d):
                if declare.get((d, b["id"]), 0):
                    faute("M1", f"besoin {b['id']} : rien n'est prévu ce jour-là", jour=d)
                continue
            nb, dec = tenu.get((d, b["id"]), 0), declare.get((d, b["id"]), 0)
            voulu = nombre_voulu(b, d)
            if nb > voulu:
                faute("M1", f"besoin {b['id']} : {nb} personnes pour {voulu} place(s)", jour=d)
            manque = max(0, voulu - nb)
            if mode == "facultatif":
                nb_manques["facultatif"] += manque
                continue
            if dec != manque:
                faute("M1", f"besoin {b['id']} : {nb} personne(s) + {dec} à remplacer pour {voulu} place(s)", jour=d)
            if manque and mode == "obligatoire":
                faute("M1_OBLIGATOIRE", f"besoin {b['id']} : poste obligatoire non tenu", jour=d)
            elif manque:
                nb_manques[mode] += manque
                manques_par_jour[d] = manques_par_jour.get(d, 0) + manque
    for cle in declare:
        if cle[1] in besoins and not (isinstance(cle[0], int) and 1 <= cle[0] <= nd):
            faute("FORMAT", f"manque hors du mois : {cle}")

    # M5 : présences communes (colloque…)
    for pr in pb.get("presences", []):
        d = pr["jour"]
        for n in pr["personnes"]:
            q = pers[n]
            if d in q.get("absences", []) or (n, d) in poses:
                continue
            e = T[n].get(d)
            if e is None or e["poste"] not in pr["postes"]:
                faute("M5", f"présence commune non tenue (postes {pr['postes']})", n, d)

    # M12 : case réservée à certaines personnes
    reserve = {(r["jour"], r["poste"]): set(r["personnes"]) for r in pb.get("reserves", [])}
    for n in pers:
        for d, e in T[n].items():
            if (d, e["poste"]) in reserve and n not in reserve[d, e["poste"]] and not e["impose"]:
                faute("M12", f"le poste {e['poste']} est réservé ce jour-là à d'autres personnes", n, d)

    mesures.update({
        "interim": nb_manques["interim"] + nb_manques["jamais_interim"],
        "interim_jamais": nb_manques["jamais_interim"],
        "facultatif_vide": nb_manques["facultatif"],
        "interim_max_un_jour": max(manques_par_jour.values(), default=0),
    })
    return {"fautes": fautes, "alertes": alertes, "compteurs": compteurs, "mesures": mesures}


def valide(pb: dict, plan: dict) -> bool:
    """Vrai si le planning n'a aucune faute."""
    return not controler(pb, plan)["fautes"]
