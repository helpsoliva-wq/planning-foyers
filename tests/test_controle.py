# -*- coding: utf-8 -*-
"""
Un essai par règle du contrôle : un planning qui doit passer, un planning qui doit être refusé.
Mois d'essai : mars 2027 (le 1er est un lundi). Tout est inventé.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from planning_foyers.controle import controler      # noqa: E402

H = 60
JOUR, TARD, COURT, NUIT = 0, 1, 2, 3


def pb(personne=None, **plus):
    base = {
        "format": 1, "annee": 2027, "mois": 3, "feries": [],
        "postes": [
            {"id": JOUR, "debut": 7 * H, "fin": 19 * H, "compte": 12 * H, "long": True},
            {"id": TARD, "debut": 9 * H, "fin": 21 * H + 15, "compte": 12 * H, "long": True},
            {"id": COURT, "debut": 8 * H, "fin": 16 * H, "compte": 8 * H, "jours": [0, 1, 2, 3, 4]},
            {"id": NUIT, "debut": 21 * H, "fin": 31 * H, "compte": 10 * H, "long": True},
        ],
        "besoins": [],
        "personnes": [{"id": 0, "statut": "fixe", "postes": [JOUR, TARD, COURT, NUIT], **(personne or {})},
                      {"id": 1, "statut": "remplacant", "postes": [JOUR, TARD]}],
    }
    base.update(plus)
    return base


def codes(probleme, cases, manques=()):
    plan = {"cases": [{"jour": d, "poste": p, "personne": n} for (n, d, p) in cases], "manques": list(manques)}
    return {f["code"] for f in controler(probleme, plan)["fautes"]}


def jours(*ds, poste=JOUR, n=0):
    return [(n, d, poste) for d in ds]


def test_planning_vide_sans_faute():
    assert codes(pb(), []) == set()


def test_L7_repos_11h():
    assert codes(pb(), [(0, 1, TARD), (0, 2, TARD)]) == set()          # 21h15 → 9h00 = 11 h 45
    assert codes(pb(), [(0, 1, TARD), (0, 2, JOUR)]) == {"L7"}         # 21h15 → 7h00 = 9 h 45


def test_L7_apres_une_nuit():
    assert "L7" in codes(pb(), [(0, 1, NUIT), (0, 2, TARD)])           # fin 7h00, reprise 9h00
    assert "L7" not in codes(pb(), [(0, 1, NUIT), (0, 2, NUIT)])       # fin 7h00, reprise 21h00


def test_L7_avec_le_mois_d_avant():
    avant = {"avant": {"jours": [{"j": 0, "debut": 9 * H, "fin": 21 * H + 15, "compte": 720, "long": True}]}}
    assert codes(pb(avant), [(0, 1, JOUR)]) == {"L7"}


def test_L10_cinq_jours_et_deux_jours_libres():
    assert codes(pb(), jours(1, 2, 3, 4, 5)) == set()
    assert "L10a" in codes(pb(), jours(1, 2, 3, 4, 5, 6))
    assert codes(pb(), jours(1, 2, 4, 5, 7)) == {"L10b"}               # 5 jours, mais jamais 2 jours libres de suite


def test_L10_semaine_a_cheval_sur_deux_mois():
    avant = {"avant": {"jours": [{"j": j, "debut": 7 * H, "fin": 19 * H, "compte": 720} for j in (-1, 0)]}}
    # avril 2027 commence un jeudi : la semaine va du lundi 29 mars (jour -2) au dimanche 4 avril
    p = pb(avant, mois=4)
    assert "L10a" in codes(p, jours(1, 2, 3, 4))
    assert "L10a" not in codes(p, jours(1, 2, 3))


def test_L10_nuit_qui_deborde():
    # nuits du lundi au jeudi : le vendredi est pris par la fin de nuit, le samedi et le dimanche sont libres
    assert "L10b" not in codes(pb(), jours(1, 2, 3, 4, poste=NUIT))
    # nuit du vendredi : le samedi matin est encore travaillé, il ne reste que le dimanche (règle stricte)
    assert "L10b" in codes(pb(), jours(1, 2, 4, 5, poste=NUIT))
    # nuits mardi, jeudi, samedi : aucun bloc de 2 jours entièrement libres
    assert "L10b" in codes(pb(), jours(2, 4, 6, poste=NUIT))


def test_L11_trois_weekends_de_suite():
    assert codes(pb(), jours(6, 13)) == set()
    assert codes(pb(), jours(6, 13, 20)) == {"L11"}
    assert codes(pb({"avant": {"weekends": [True, True]}}), jours(6)) == {"L11"}
    assert codes(pb({"avant": {"weekends": [True, False]}}), jours(6, 13)) == set()


def test_M8_jours_d_affilee():
    assert codes(pb({"max_affilee": 3}), jours(1, 2, 3)) == set()
    assert codes(pb({"max_affilee": 3}), jours(1, 2, 3, 4)) == {"M8a"}


def test_M8_longues_journees_d_affilee():
    q = {"max_longs_affilee": 2}
    assert codes(pb(q), [(0, 1, JOUR), (0, 2, JOUR), (0, 3, COURT), (0, 4, JOUR)]) == set()
    assert codes(pb(q), jours(1, 2, 3)) == {"M8b"}


def test_P5_bloc_puis_repos():
    q = {"bloc_repos": {"jours": 3, "repos": 2}}
    assert codes(pb(q), jours(1, 2, 3, 6)) == set()
    assert codes(pb(q), jours(1, 2, 3, 5)) == {"P5"}


def test_M7_weekends_du_mois():
    assert codes(pb({"weekends": {"max": 1}}), jours(6, 7)) == set()
    assert codes(pb({"weekends": {"max": 1}}), jours(6, 21)) == {"M7a"}
    assert codes(pb({"weekends": {"min": 1}}), jours(1)) == {"M7b"}
    assert codes(pb({"weekends": {"entier": True}}), jours(6)) == {"M7c"}
    assert codes(pb({"weekends": {"entier": True}}), jours(6, 7)) == set()


def test_quotas():
    q = {"quotas": [{"postes": [COURT], "min": 1, "max": 2}]}
    assert codes(pb(q), jours(1, 8, poste=COURT)) == set()
    assert codes(pb(q), jours(1, 8, 15, poste=COURT)) == {"QUOTA_MAX"}
    assert codes(pb(q), []) == {"QUOTA_MIN"}
    sem = {"quotas": [{"postes": [JOUR, TARD], "periode": "semaine", "max": 2}]}
    assert codes(pb(sem), jours(1, 2, 8, 9)) == set()
    assert codes(pb(sem), jours(1, 2, 4)) == {"QUOTA_MAX"}


def test_P9_jamais_deux_jours_de_suite():
    q = {"jamais_de_suite": [[JOUR]]}
    assert codes(pb(q), [(0, 1, JOUR), (0, 2, TARD), (0, 3, TARD)]) == set()
    assert codes(pb(q), jours(1, 2)) == {"P9"}


def test_P8_plus_de_A_que_de_B():
    q = {"comparaisons": [{"plus": JOUR, "moins": TARD}]}
    assert codes(pb(q), [(0, 1, JOUR), (0, 2, JOUR), (0, 8, TARD)]) == set()
    assert codes(pb(q), [(0, 1, JOUR), (0, 8, TARD)]) == {"P8"}


def test_P12_bloc_de_jours_libres():
    q = {"bloc_libre": {"jours": 4, "fois": 1}}
    tous_les_3_jours = jours(*range(1, 32, 3))
    assert codes(pb(q), tous_les_3_jours) == {"P12"}
    assert codes(pb(q), jours(1, 2)) == set()


def test_presence_requise():
    q = {"requis": [{"jour": 4}]}
    assert codes(pb(q), jours(4)) == set()
    assert codes(pb(q), jours(5)) == {"REQUIS"}


def test_heures_du_mois_et_quota_de_l_annee():
    assert codes(pb({"heures": {"max": 24 * H}}), jours(1, 2)) == set()
    assert codes(pb({"heures": {"max": 24 * H}}), jours(1, 2, 8)) == {"H_MAX"}
    assert codes(pb({"heures": {"max": 24 * H}, "deja_compte": 60}), jours(1, 2)) == {"H_MAX"}
    assert codes(pb({"heures": {"min": 24 * H}}), jours(1)) == {"H_MIN"}
    assert codes(pb({"quota_annee_reste": 20 * H}), jours(1, 2)) == {"M3_QUOTA"}


def test_M3_50_heures_par_semaine():
    strict = {"semaine_max": 50 * H}
    assert codes(pb(strict), jours(1, 2, 3, 4)) == set()                     # 48 h
    assert codes(pb(strict), jours(1, 2, 3, 4, 5)) == {"M3_SEMAINE"}         # 60 h
    moyenne = {"semaine_max": 50 * H, "semaine_mode": "moyenne2"}
    assert codes(pb(moyenne), jours(1, 2, 3, 4, 5, 8, 9, 10)) == set()       # 60 h puis 36 h : moyenne 48 h
    assert codes(pb(moyenne), jours(1, 2, 3, 4, 5, 8, 9, 10, 11)) == {"M3_SEMAINE"}   # 60 h puis 48 h


def test_M1_besoins():
    b = {"besoins": [{"id": 0, "postes": [JOUR], "nombre": 1, "manque": "interim", "dates": [1, 2]}]}
    assert codes(pb(**b), [(0, 1, JOUR), (1, 2, JOUR)]) == set()
    assert codes(pb(**b), [(0, 1, JOUR)]) == {"M1"}                                   # jour 2 vide et pas déclaré
    assert codes(pb(**b), [(0, 1, JOUR)], [{"jour": 2, "besoin": 0, "nombre": 1}]) == set()
    assert codes(pb(**b), [(0, 1, JOUR), (1, 1, JOUR), (0, 2, JOUR)]) == {"M1"}       # deux personnes pour une place
    o = {"besoins": [{"id": 0, "postes": [JOUR], "nombre": 1, "manque": "obligatoire", "dates": [1]}]}
    assert "M1_OBLIGATOIRE" in codes(pb(**o), [], [{"jour": 1, "besoin": 0, "nombre": 1}])
    semaine = {"besoins": [{"id": 0, "postes": [JOUR], "nombre": [1, 0, 0, 0, 0, 0, 0], "manque": "interim"}]}
    assert codes(pb(**semaine), [(0, d, JOUR) for d in (1, 8, 15, 22, 29)]) == set()


def test_M5_presence_commune():
    p = {"presences": [{"jour": 3, "personnes": [0, 1], "postes": [TARD]}]}
    assert codes(pb(**p), [(0, 3, TARD), (1, 3, TARD)]) == set()
    assert codes(pb(**p), [(0, 3, TARD)]) == {"M5"}
    assert codes(pb({"absences": [3]}, **p), [(1, 3, TARD)]) == set()         # un absent est dispensé


def test_M12_case_reservee():
    r = {"reserves": [{"jour": 26, "poste": JOUR, "personnes": [1]}]}
    assert codes(pb(**r), [(1, 26, JOUR)]) == set()
    assert codes(pb(**r), [(0, 26, JOUR)]) == {"M12"}


def test_personne_poste_et_jour_permis():
    assert codes(pb(), [(1, 1, COURT)]) == {"P1"}
    assert codes(pb({"absences": [1]}), jours(1)) == {"ABSENT"}
    assert codes(pb({"jours_semaine_impossibles": [2]}), jours(3)) == {"P10"}
    assert codes(pb(), [(0, 6, COURT)]) == {"POSTE_FERME"}                    # poste de semaine un samedi
    assert codes(pb(), [(0, 1, JOUR), (0, 1, TARD)]) == {"DOUBLE"}


def test_P13_case_deja_posee():
    q = {"poses": [{"jour": 5, "poste": JOUR, "compte": 6 * H}]}
    assert codes(pb(q), jours(5)) == set()
    assert codes(pb(q), []) == {"P13"}
    plan = {"cases": [{"jour": 5, "poste": JOUR, "personne": 0}], "manques": []}
    assert controler(pb(q), plan)["compteurs"][0]["minutes"] == 6 * H        # les vraies heures, pas 12 h d'office


def test_compteurs_en_minutes():
    plan = {"cases": [{"jour": d, "poste": p, "personne": 0} for d, p in ((1, JOUR), (2, COURT), (6, NUIT))], "manques": []}
    c = controler(pb({"deja_compte": 45}), plan)["compteurs"][0]
    assert c["minutes"] == 45 + 720 + 480 + 600
    assert c["jours"] == 3 and c["weekends"] == 1
    assert c["postes"] == {"0": 1, "2": 1, "3": 1}
