# -*- coding: utf-8 -*-
"""Réglages de l'appli, lus dans les variables d'environnement (valeurs par défaut pour le poste local)."""
from __future__ import annotations

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

BASE_URL = os.environ.get("PF_BASE", f"sqlite:///{RACINE / 'donnees' / 'planning.db'}")
# Adresse du serveur de calcul. Vide : le calcul tourne dans le même programme (poste local, essais),
# mais passe quand même par la même porte (anonymat vérifié, numéros seulement).
CALCUL_URL = os.environ.get("PF_CALCUL_URL", "")
SECRET = os.environ.get("PF_SECRET", "dev-seulement-a-changer")
COOKIE_SECURISE = os.environ.get("PF_COOKIE_SECURISE", "0") == "1"
# Envoi des codes de connexion par e-mail. Sans serveur d'envoi, le code s'écrit dans le journal (poste local).
SMTP_HOTE = os.environ.get("PF_SMTP_HOTE", "")
SMTP_PORT = int(os.environ.get("PF_SMTP_PORT", "587"))
SMTP_UTILISATEUR = os.environ.get("PF_SMTP_UTILISATEUR", "")
SMTP_MOT_DE_PASSE = os.environ.get("PF_SMTP_MOT_DE_PASSE", "")
SMTP_EXPEDITEUR = os.environ.get("PF_SMTP_EXPEDITEUR", "")
CODE_PAR_EMAIL = os.environ.get("PF_CODE_EMAIL", "1" if SMTP_HOTE else "0") == "1"
COEURS = int(os.environ.get("PF_COEURS", str(min(8, os.cpu_count() or 4))))
WEB_DIST = RACINE / "web" / "dist"
TEMPS_MAX = int(os.environ.get("PF_TEMPS_MAX", "150"))     # secondes au plus pour créer un mois
# Sécurité des connexions.
ESSAIS_MAX = int(os.environ.get("PF_ESSAIS_MAX", "5"))                 # mauvais mots de passe avant le blocage
BLOCAGE_MINUTES = int(os.environ.get("PF_BLOCAGE_MINUTES", "15"))
INACTIVITE_MINUTES = int(os.environ.get("PF_INACTIVITE_MINUTES", "480"))   # déconnexion après ce temps sans rien faire
# La double connexion (code de l'appli d'authentification) obligatoire pour tout le monde : « 1 » en ligne.
DOUBLE_OBLIGATOIRE = os.environ.get("PF_DOUBLE_OBLIGATOIRE", "0") == "1"
