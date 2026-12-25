# -*- coding: utf-8 -*-
"""Mots de passe (scrypt, sel aléatoire), sessions par cookie, codes de confirmation par e-mail."""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import logging
import secrets
import smtplib
from email.message import EmailMessage

from . import config

journal = logging.getLogger("planning.securite")
DUREE_SESSION = dt.timedelta(days=14)
DUREE_CODE = dt.timedelta(minutes=10)


def empreinte(mot_de_passe: str) -> str:
    sel = secrets.token_bytes(16)
    if hasattr(hashlib, "scrypt"):
        h = hashlib.scrypt(mot_de_passe.encode(), salt=sel, n=2 ** 14, r=8, p=1, dklen=32)
        return f"scrypt${sel.hex()}${h.hex()}"
    # Python de macOS (LibreSSL) : pas de scrypt, on prend PBKDF2-SHA256.
    h = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, 600_000, dklen=32)
    return f"pbkdf2${sel.hex()}${h.hex()}"


def verifier_mot_de_passe(mot_de_passe: str, stocke: str) -> bool:
    try:
        algo, sel, h = stocke.split("$")
        if algo == "pbkdf2":
            calc = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), bytes.fromhex(sel), 600_000, dklen=32)
        elif hasattr(hashlib, "scrypt"):
            calc = hashlib.scrypt(mot_de_passe.encode(), salt=bytes.fromhex(sel), n=2 ** 14, r=8, p=1, dklen=32)
        else:
            return False
        return hmac.compare_digest(calc.hex(), h)
    except ValueError:
        return False


def jeton() -> str:
    return secrets.token_urlsafe(32)


def code() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"


def empreinte_code(c: str) -> str:
    return hmac.new(config.SECRET.encode(), c.encode(), hashlib.sha256).hexdigest()


def envoyer_code(email: str, c: str) -> None:
    if not config.SMTP_HOTE:
        journal.warning("Code de connexion (aucun serveur d'envoi configuré) : %s", c)
        return
    msg = EmailMessage()
    msg["Subject"] = "Votre code de connexion"
    msg["From"] = config.SMTP_EXPEDITEUR or config.SMTP_UTILISATEUR
    msg["To"] = email
    msg.set_content(f"Votre code de connexion : {c}\n\nIl est valable 10 minutes.")
    with smtplib.SMTP(config.SMTP_HOTE, config.SMTP_PORT) as smtp:
        smtp.starttls()
        if config.SMTP_UTILISATEUR:
            smtp.login(config.SMTP_UTILISATEUR, config.SMTP_MOT_DE_PASSE)
        smtp.send_message(msg)
