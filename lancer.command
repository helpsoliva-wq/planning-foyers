#!/bin/bash
# Lance l'appli sur cet ordinateur (double-clic sur un Mac). Rien n'est mis en ligne.
# Il faut seulement Python 3.9 ou plus récent, déjà présent sur un Mac. Les écrans sont déjà fabriqués (web/dist).
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Préparation (une seule fois, 1 à 2 minutes)…"
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r requirements.txt
fi
if [ ! -f donnees/planning.db ]; then
  .venv/bin/python -m exemples.demo_appli          # la Maison des Tilleuls, inventée
fi
echo "Appli ouverte sur http://localhost:8000  (fermer cette fenêtre pour l'arrêter)"
(sleep 2; open http://localhost:8000 2>/dev/null || true) &
exec .venv/bin/python -m uvicorn appli.api:app --port 8000
