#!/bin/sh
# Le contrôle de sécurité de BDM, à lancer avant chaque mise en ligne. Tout doit être vert.
#   1. les essais de sécurité automatiques (sans compte, autre maison, personne invitée, blocage, journal…)
#   2. les briques Python : aucune faille connue (pip-audit)
#   3. les briques des pages : aucune faille connue (npm audit)
set -e
cd "$(dirname "$0")/.."
echo "1. Essais de sécurité"
python -m pytest tests/test_securite.py -q
echo "2. Briques Python"
python -m pip_audit -r requirements.txt
echo "3. Briques des pages"
(cd web && npm audit)
echo "Tout est vert, le $(date '+%d.%m.%Y à %H:%M')."
