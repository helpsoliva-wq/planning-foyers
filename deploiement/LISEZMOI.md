# Mettre BDM en ligne (serveur en Suisse)

Ce dossier installe BDM sur un petit serveur Linux (Ubuntu 24.04), avec le cadenas HTTPS, la double connexion
obligatoire et une sauvegarde chiffrée chaque nuit. Rien ici ne contient de secret : ils sont dans `.env`, sur le serveur seulement.

## Ce qu'il faut
- Un serveur en Suisse, 4 cœurs et 8 Go de mémoire (le calcul d'un mois utilise tous les cœurs).
- Un nom de domaine (ou un sous-domaine) qui pointe vers l'adresse du serveur (enregistrement A).
- Les ports 80 et 443 ouverts, le port 22 (SSH) ouvert seulement avec une clé, jamais un mot de passe.

## Installation (une fois)
```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git python3 openssl ufw unattended-upgrades
sudo ufw allow 22 && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw --force enable
git clone <le dépôt> bdm && cd bdm/deploiement
cp env.exemple .env && chmod 600 .env      # puis remplir : domaine, PF_SECRET, BDM_SAUVEGARDE_MDP
mkdir -p donnees && sudo chown 10001:10001 donnees
sudo docker compose up -d --build
```
Ouvrir `https://<domaine>` : créer le premier compte (il règle sa double connexion tout de suite),
puis mettre `PF_INSCRIPTION_OUVERTE=0` dans `.env` et relancer `sudo docker compose up -d`.

## Sauvegarde de la nuit
```bash
sudo crontab -e
# 15 3 * * * cd /home/<compte>/bdm/deploiement && ./sauvegarder.sh >> sauvegardes/journal.txt 2>&1
```
Les fichiers `sauvegardes/bdm_*.db.gz.enc` sont chiffrés (AES-256) et gardés 30 jours.
Essai de relecture : `./restaurer.sh sauvegardes/<fichier>` (ne touche pas la vraie base ; `--remettre` la remplace).
À faire aussi : copier ces fichiers hors du serveur (un serveur en panne emporte ses sauvegardes), et garder
`BDM_SAUVEGARDE_MDP` ailleurs que sur le serveur.

## Mettre à jour
```bash
cd bdm && git pull && cd deploiement && ./sauvegarder.sh && sudo docker compose up -d --build
```
À ne pas faire pendant un calcul : il serait perdu.

## Dépannage
- Téléphone perdu : `sudo docker compose exec bdm python -m appli.outils retirer-double adresse@exemple.ch`
- Liste des comptes : `sudo docker compose exec bdm python -m appli.outils comptes`
- Journal : `sudo docker compose logs --tail 100 bdm`

## Ce qui n'est pas encore fait
- La base n'est pas chiffrée sur le disque du serveur (les sauvegardes le sont).
- Pas de copie automatique des sauvegardes hors du serveur.
- Pas d'envoi d'e-mails (les variables `PF_SMTP_*` existent, à remplir le jour où on en a besoin).
