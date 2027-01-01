# planning-foyers

Moteur de planning pour les foyers : il prépare le planning du mois d'une équipe et le répare quand quelque chose change, en respectant la CCT du secteur social parapublic vaudois et les règles que chaque maison a saisies.

Dépôt privé. **Aucune vraie donnée ici** : les essais utilisent des maisons inventées.

## Ce qu'il y a dedans

| Fichier | Rôle |
|---|---|
| `planning_foyers/moteur.py` | Le moteur (Google OR-Tools, CP-SAT). `creer` fait un mois complet, `reparer` propose 3 réparations après une modification. |
| `planning_foyers/controle.py` | Le contrôle indépendant. Il relit un planning et vérifie chaque règle et chaque compteur, sans passer par le moteur. |
| `planning_foyers/pourquoi.py` | Le « pourquoi » d'une case à remplacer : qui était bloqué, et par quelle règle. |
| `planning_foyers/rythme.py` | Le rythme d'un remplaçant sur l'année : le plafond du mois pour arriver au 31 décembre dans son quota. |
| `appli/` et `web/` | L'appli web : questionnaire, planning du mois, modifications, suivi sur 12 mois. Voir `docs/APPLI.md`. |
| `docs/FORMAT.md` | Ce que le moteur reçoit et ce qu'il rend. Seulement des numéros et des minutes. |
| `exemples/tilleuls.py` | La Maison des Tilleuls, inventée : 12 personnes, 4 postes dont une veille de nuit. |
| `tests/` | Les essais automatiques. |

## Principes

- **Le moteur ne connaît aucune maison.** Les postes, les horaires, l'équipe et les règles viennent de ce que la personne qui planifie a saisi.
- **Le moteur ne reçoit que des numéros** : « personne 7 », « poste 3 », « jour 12 ». Ni nom, ni symbole, ni texte libre.
- **Les durées sont en minutes entières**, jamais en nombres à virgule.
- **Les règles obligatoires ne sont jamais enfreintes.** Les règles souhaitées sont tenues dans l'ordre de priorité de la maison.
- **Deux programmes écrits séparément** (moteur et contrôle) doivent toujours être d'accord. Les essais les comparent sur des dizaines de maisons tirées au hasard.

## Lancer les essais

```
pip install -r requirements.txt
python -m pytest
```
