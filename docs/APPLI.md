# L'appli web

L'appli est le bureau de la personne qui planifie : elle garde les noms, les symboles et l'historique.
Le moteur est une calculatrice dans une autre pièce : il ne reçoit que des numéros (voir `FORMAT.md`).

## Lancer sur son ordinateur

Sur un Mac : double-clic sur `lancer.command` (ou `./lancer.command` dans le Terminal). Il prépare tout la première fois,
crée la Maison des Tilleuls (inventée : demo@exemple.ch / demonstration), lance l'appli et ouvre http://localhost:8000.
Il suffit de Python 3.9 ou plus récent ; les écrans sont déjà fabriqués dans `web/dist`.

À la main :
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m exemples.demo_appli
.venv/bin/python -m uvicorn appli.api:app --port 8000
```
La base est un fichier `donnees/planning.db` (jamais envoyé sur GitHub).

Pour travailler sur les pages (il faut Node) : `cd web && npm install && npm run dev`, puis `npm run build` avant d'envoyer (http://localhost:5173, les appels `/api` vont au serveur du port 8000).

## Comment c'est rangé

| Fichier | Rôle |
|---|---|
| `appli/api.py` | Les routes `/api` et les pages. Chaque route vérifie que la maison appartient à la personne connectée. |
| `appli/base.py` | La base de données (SQLite en local, PostgreSQL en ligne via `PF_BASE`). Les durées en minutes entières. |
| `appli/traduction.py` | Noms ↔ numéros : fabrique le problème pour le moteur et relit sa réponse. Calcule le dû de chacun. |
| `appli/coller.py` | « J'ai déjà mon planning » : lit une grille collée (une ligne par personne, une colonne par jour) et en tire l'équipe, les symboles et les cases. Un texte long n'est jamais gardé. |
| `appli/anonymat.py` | La garde : avant chaque envoi au calcul, refuse toute clé et tout texte qui ne sont pas des mots techniques connus (vocabulaire fermé). |
| `appli/calcul.py` | La porte vers le calcul : dans le même programme (local) ou sur le serveur de calcul séparé (`PF_CALCUL_URL`). |
| `appli/serveur_calcul.py` | Le serveur de calcul séparé : numéros seulement, ne garde rien, pas de journal des requêtes. |
| `appli/service.py` | Le travail sur un mois : générer, contrôler, modifier (3 solutions), expliquer, revenir en arrière, liste tipee. |
| `appli/phrases.py` | Les codes de règles traduits en phrases claires, avec les noms. |
| `appli/feries.py` | Les fériés vaudois, calculés (Pâques, Jeûne fédéral…). |
| `web/` | Les pages (React + TypeScript), construites dans `web/dist` et servies par le serveur de l'appli. |
| `tests/test_appli.py` | Les essais de bout en bout, dont « aucun nom n'est jamais envoyé au calcul ». |

## Quand quelqu'un est absent

- Chaque poste a un réglage « Absent : on remplace » ou « Absent : reste vide » (écran « Les postes »). Sans réglage, une « Journée courte » (VOD, admin, colloque) ne se remplace pas, un accompagnement et une nuit se remplacent.
- Pour un poste qui ne se remplace pas, l'appli note qu'il faut une personne de moins ce jour-là : personne n'est déplacé, pas d'intérim.
- Pour les autres cases, le moteur prend d'abord un remplaçant (`remplacants_dabord`). Un fixe n'est déplacé que si aucun remplaçant ne peut. L'intérim reste le dernier recours.
- Une base créée avant ce réglage reçoit la nouvelle colonne toute seule au démarrage (`base.mettre_a_niveau`), sans rien perdre.

## Les vacances posées d'avance

- Bouton « Poser des vacances » (page du mois et « Suivi sur 12 mois ») : une personne, un premier et un dernier jour. Ça marche sur plusieurs mois et pour des mois pas encore faits (routes `/api/maisons/{id}/vacances`).
- Un jour où la personne a déjà une case dans un planning n'est pas touché : l'appli le signale et renvoie vers « Quelqu'un est absent ».
- Remplaçants : le quota qui reste se répartit sur les mois travaillés seulement (`traduction.parts_des_mois`). Trois mois de vacances sur douze : le quota se répartit sur neuf mois.

## Plusieurs mois d'un coup

- Sur un mois vide : « Combien de mois d'un coup ? » (1, 2, 3, 4, 6 ou toute l'année), puis « Générer N mois » (route `generer_suite`). Les mois sont faits l'un après l'autre, chacun part de la fin du précédent.
- Un mois qui a déjà un planning n'est pas touché. Chaque mois fini est enregistré tout de suite : si on arrête ou si un mois bloque, les mois déjà faits restent.

## Qui règle la maison, qui fait le planning

- La personne qui crée la maison la règle (équipe, postes, règles) et fait le planning : rôle `planifie`.
- Elle peut créer un lien d'invitation (« Règles et réglages », cadre « Qui a accès à cette maison »). Le lien sert une fois, 14 jours. La personne invitée choisit son mot de passe et arrive dans la maison déjà remplie : rôle `invite`.
- Une personne invitée fait et modifie le planning (mois, absences, vacances, suivi). Elle ne voit pas « L'équipe », « Les postes », « Règles et réglages », et le serveur refuse ces changements (403).
- Seule l'empreinte du lien est gardée dans la base (`invitations`).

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

## Les jours de colloque, choisis sur l'année

Dans « Règles et réglages », la question du colloque montre les 12 mois à venir avec chaque date du jour de colloque.
On touche une date pour l'enlever ou la remettre (`reglages.colloque.sans_dates`, dates AAAA-MM-JJ). Un jour enlevé :
aucune présence exigée, et le poste qui n'existe que pour le colloque (journée courte, besoin seulement ce jour de la
semaine) vaut 0 ce jour-là. Un mois déjà fait ne change pas tout seul : il faut le refaire.

## Les rendez-vous

Bouton « Rendez-vous » (planning du mois, mois fait ou non). On donne le jour, l'heure (facultative), l'accompagnement
et une ou plusieurs personnes qui peuvent accompagner ; « une seule suffit » ou « toutes doivent être là ». Jamais de
motif. Mois déjà fait : `proposer` genre `rdv` (3 solutions). Mois pas encore fait : `POST …/rdv`, gardé pour la
génération. Stocké comme une exception `reserve` marquée `rdv` (plus un `requis` par personne si toutes). La bande
« Rendez-vous du mois » au-dessus de la grille dit qui y est ; la croix l'enlève (`DELETE …/rdv`).

Un colloque le 1er du mois : la personne qui finit le mois d'avant sur son maximum de jours à la suite en est dispensée.

## Sécurité

- Blocage : 5 mauvais mots de passe de suite pour une adresse (connue ou non) la bloquent 15 minutes (`PF_ESSAIS_MAX`,
  `PF_BLOCAGE_MINUTES`), réponse 429. On ne dit jamais si un compte existe.
- Journal des accès (`journal_acces`) : connexion, refus, blocage, déconnexion, compte créé, déconnexion pour inactivité.
  Jamais de mot de passe. La personne qui règle la maison le voit dans « Qui a accès à cette maison ».
- Déconnexion automatique après `PF_INACTIVITE_MINUTES` (480 par défaut) sans activité.
- En-têtes du navigateur sur toutes les réponses (CSP, pas d'affichage dans un cadre, pas de devinette de type) ;
  les réponses de l'API ne sont jamais gardées en cache.
- `tests/test_securite.py` essaie CHAQUE route : sans compte (401), avec le compte d'une autre maison (404), avec une
  personne invitée sur les réglages (403). Une route ajoutée plus tard est couverte sans y penser.
- `outils/verifier_securite.sh` : ces essais + `pip-audit` + `npm audit`. À lancer avant chaque mise en ligne.
- Page publique `/securite` : ce que BDM garde, ne garde jamais, et ce qui le protège.
