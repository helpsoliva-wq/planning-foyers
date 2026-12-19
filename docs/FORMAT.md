# Ce que le moteur reçoit et ce qu'il rend

Tout est en numéros et en minutes. Les noms et les symboles restent dans l'appli.
Un horaire se compte en minutes depuis minuit : 7 h 00 = 420, 21 h 15 = 1275. Une nuit qui finit le lendemain à 7 h 00 s'écrit 1440 + 420 = 1860.

## Le problème

```
{
  "format": 1,
  "annee": 2027, "mois": 2,
  "feries": [1, 2],                      jours fériés du mois
  "loi": { ... },                        réglages de la loi (voir plus bas), facultatif
  "postes": [ ... ],
  "besoins": [ ... ],
  "personnes": [ ... ],
  "presences": [ ... ],                  présences communes (colloque…)
  "reserves": [ ... ],                   cases réservées à certaines personnes
  "maison": { ... },                     règles souhaitées de la maison
  "priorites": [ ... ]                   ordre des règles souhaitées
}
```

### Un poste
| Champ | Sens |
|---|---|
| `id` | numéro du poste |
| `debut`, `fin` | horaires en minutes |
| `compte` | minutes comptées (pause non payée déjà retirée) |
| `long` | vrai pour une longue journée (sert à « pas plus de N longues journées d'affilée ») |
| `jours` | jours de la semaine où le poste existe (0 = lundi … 6 = dimanche). Absent = tous les jours |
| `feries` | vrai = existe les fériés, faux = n'existe pas les fériés, absent = comme un jour normal |
| `dates` | liste de jours précis du mois (remplace `jours`) |

### Un besoin
Un besoin dit combien de personnes il faut sur un poste (ou sur un groupe de postes qui se valent).
| Champ | Sens |
|---|---|
| `id`, `postes` | numéro du besoin, postes qui le couvrent |
| `nombre` | un nombre, ou 7 nombres (lundi … dimanche) |
| `nombre_ferie` | nombre les jours fériés, facultatif |
| `exceptions` | `{"18": 3}` : 3 personnes le 18 |
| `jours`, `feries`, `dates` | quand le besoin existe (comme pour un poste) |
| `manque` | `interim` : une place vide devient une case « à remplacer » ; `jamais_interim` : à éviter avant tout le reste ; `obligatoire` : jamais vide ; `facultatif` : peut rester vide |

### Une personne
| Champ | Sens |
|---|---|
| `id`, `statut` | numéro ; `fixe` ou `remplacant` |
| `postes` | postes qu'elle fait |
| `absences` | jours du mois où elle est absente (sans motif) |
| `jours_semaine_impossibles` | jours de la semaine jamais travaillés |
| `poses` | cases déjà posées : `{"jour", "poste", "compte"}` (les vraies heures) ; `poste` peut être vide avec `debut`, `fin`, `compte` (formation…) |
| `requis` | présence requise : `{"jour", "postes"}` |
| `deja_compte` | minutes déjà comptées ce mois (vacances, absences : les heures d'un absent comptent comme faites) |
| `heures` | `max`, `min` (obligatoires), `fenetre` [de, à] et `cible` (souhaitées) |
| `semaine_max`, `semaine_mode` | repère de la semaine (50 h) ; `alerte` : permis avec un avertissement ; `strict` : jamais dépassé ; `moyenne2` : moyenne sur 2 semaines |
| `plafond_rythme` | plafond du mois pour finir l'année dans le quota (calculé par `rythme.py`) |
| `quota_annee_reste` | minutes qui restent sur le quota de l'année (remplaçant) |
| `max_affilee`, `max_longs_affilee` | jours d'affilée, longues journées d'affilée |
| `bloc_repos` | `{"jours": 3, "repos": 2}` : après 3 jours, 2 jours de repos |
| `weekends` | `max`, `min`, `entier` (samedi et dimanche ensemble), `cible` |
| `quotas` | `{"postes", "periode": "mois" ou "semaine", "min", "max", "min_souhaite"}` |
| `jamais_de_suite` | groupes de postes jamais deux jours de suite |
| `comparaisons` | `{"plus": A, "moins": B}` : plus de A que de B |
| `bloc_libre` | `{"jours": 4, "fois": 1}` : 4 jours libres d'affilée |
| `variete`, `cibles_postes`, `memes_jours` | souhaits : tourner entre ces postes, viser N fois un poste, mêmes jours qu'une autre personne |
| `avant` | le mois d'avant : `jours` (les derniers jours travaillés, `j` = 0 pour le dernier jour du mois d'avant, −1 pour la veille…) et `weekends` (travaillés ou non, le plus récent en dernier) |

### La loi (réglages par défaut)
`repos_min` 660 (11 h), `repos_weekend` vrai, `jours_max_semaine` 5, `conge_hebdo_jours` 2, `weekends_suite_max` 2.

### La maison
`interim_max_jour`, `interim_max_poste_mois`, `interim_serie_max`, `fixes_max_weekend`, `meme_poste_weekend`, `sans_groupe` (`{"postes", "fenetre", "presents_min"}` : pas trop longtemps sans un de ces postes).

### Les priorités
Par défaut : `jamais_interim`, `interim`, `interim_reparti`, `heures`, `weekends`, `repos_isoles`, `variete`, `preferences`. La maison peut changer l'ordre.

## Le planning rendu

```
{
  "statut": "OK",
  "cases":   [{"jour": 12, "poste": 3, "personne": 7}, ...],
  "manques": [{"jour": 12, "besoin": 0, "nombre": 1}, ...],     cases « à remplacer »
  "niveaux": [{"niveau": "interim", "valeur": 4, "optimal": true}, ...],
  "duree": 41.2
}
```
Si aucun planning n'existe : `"statut": "IMPOSSIBLE"` et `"blocages"` : les familles de règles qui, une fois relâchées, débloquent le planning.
