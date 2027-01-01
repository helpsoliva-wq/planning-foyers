#!/bin/bash
# Sauvegarde de la nuit : une copie propre de la base, chiffrée, gardée 30 jours.
# À lancer par cron depuis le dossier deploiement (voir LISEZMOI.md). Rien ne sort du serveur.
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
: "${BDM_SAUVEGARDE_MDP:?Le mot de passe des sauvegardes manque dans .env}"
mkdir -p sauvegardes
quand=$(date +%Y-%m-%d_%Hh%M)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
# Copie cohérente, même si l'appli écrit en même temps.
python3 - "$tmp/planning.db" <<'PY'
import sqlite3, sys
src = sqlite3.connect("file:donnees/planning.db?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[1])
src.backup(dst)
assert dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "copie abîmée"
PY
gzip -c "$tmp/planning.db" | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BDM_SAUVEGARDE_MDP -out "sauvegardes/bdm_$quand.db.gz.enc"
chmod 600 "sauvegardes/bdm_$quand.db.gz.enc"
find sauvegardes -name 'bdm_*.db.gz.enc' -mtime +30 -delete
echo "Sauvegarde faite : sauvegardes/bdm_$quand.db.gz.enc"
