# L'appli web

L'appli est le bureau de la personne qui planifie : elle garde les noms, les symboles et l'historique.
Le moteur est une calculatrice dans une autre pièce : il ne reçoit que des numéros (voir `FORMAT.md`).

## Lancer sur son ordinateur

```
pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
python -m exemples.demo_appli          # facultatif : la Maison des Tilleuls, inventée (demo@exemple.ch / demonstration)
uvicorn appli.api:app --port 8000
```
Puis ouvrir http://localhost:8000. La base est un fichier `donnees/planning.db` (jamais envoyé sur GitHub).

Pour travailler sur les pages : `cd web && npm run dev` (http://localhost:5173, les appels `/api` vont au serveur du port 8000).

## Comment c'est rangé

| Fichier | Rôle |
|---|---|
| `appli/api.py` | Les routes `/api` et les pages. Chaque route vérifie que la maison appartient à la personne connectée. |
| `appli/base.py` | La base de données (SQLite en local, PostgreSQL en ligne via `PF_BASE`). Les durées en minutes entières. |
| `appli/traduction.py` | Noms ↔ numéros : fabrique le problème pour le moteur et relit sa réponse. Calcule le dû de chacun. |
| `appli/anonymat.py` | La garde : avant chaque envoi au calcul, refuse tout texte qui n'est pas un mot technique connu, et tout nom de la base. |
| `appli/calcul.py` | La porte vers le calcul : dans le même programme (local) ou sur le serveur de calcul séparé (`PF_CALCUL_URL`). |
| `appli/serveur_calcul.py` | Le serveur de calcul séparé : numéros seulement, ne garde rien, pas de journal des requêtes. |
| `appli/service.py` | Le travail sur un mois : générer, contrôler, modifier (3 solutions), expliquer, revenir en arrière, liste tipee. |
| `appli/phrases.py` | Les codes de règles traduits en phrases claires, avec les noms. |
| `appli/feries.py` | Les fériés vaudois, calculés (Pâques, Jeûne fédéral…). |
| `web/` | Les pages (React + TypeScript), construites dans `web/dist` et servies par le serveur de l'appli. |
| `tests/test_appli.py` | Les essais de bout en bout, dont « aucun nom n'est jamais envoyé au calcul ». |

## Réglages (variables d'environnement)

| Variable | Sens | Par défaut |
|---|---|---|
| `PF_BASE` | adresse de la base | `sqlite:///donnees/planning.db` |
| `PF_CALCUL_URL` | adresse du serveur de calcul séparé | vide : calcul dans le même programme |
| `PF_SECRET` | secret pour les codes de connexion | à changer en ligne |
| `PF_COOKIE_SECURISE` | `1` en ligne (HTTPS) | `0` |
| `PF_SMTP_HOTE`, `PF_SMTP_PORT`, `PF_SMTP_UTILISATEUR`, `PF_SMTP_MOT_DE_PASSE`, `PF_SMTP_EXPEDITEUR` | envoi des codes de connexion par e-mail | sans : pas de code |
| `PF_INSCRIPTION_OUVERTE` | `0` : seuls les comptes ouverts par l'administrateur | `1` |
| `PF_TEMPS_MAX` | secondes au plus pour créer un mois | 150 |

## Ce qui reste pour plus tard

- L'espace équipe (voir le planning, donner ses souhaits par un lien) : la case existe dans la maison, les pages pas encore.
- La mise en ligne (Suisse) : sur le GO de Momo seulement.
- Le glisser-déposer des vacances dans le suivi sur 12 mois (aujourd'hui : par mois, onglet « Vacances et compteurs »).
