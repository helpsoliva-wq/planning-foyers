#!/bin/bash
# Relit une sauvegarde chiffrée et vérifie qu'elle est entière. Sans « --remettre », la vraie base n'est pas touchée.
# Usage : ./restaurer.sh sauvegardes/bdm_2027-01-08_03h00.db.gz.enc [--remettre]
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
fichier="${1:?Donnez le fichier de sauvegarde}"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BDM_SAUVEGARDE_MDP -in "$fichier" | gunzip > "$tmp/planning.db"
python3 - "$tmp/planning.db" <<'PY'
import sqlite3, sys
b = sqlite3.connect(sys.argv[1])
assert b.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "sauvegarde abîmée"
print("Sauvegarde lisible et entière :", b.execute("select count(*) from maisons").fetchone()[0], "maison(s).")
PY
if [ "${2:-}" = "--remettre" ]; then
  docker compose stop bdm
  cp donnees/planning.db "donnees/planning_avant_restauration_$(date +%Y-%m-%d_%Hh%M).db"
  cp "$tmp/planning.db" donnees/planning.db
  docker compose start bdm
  echo "Base remise. L'ancienne est gardée à côté."
fi
