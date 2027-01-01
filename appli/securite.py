# -*- coding: utf-8 -*-
"""Mots de passe (scrypt, sel aléatoire), sessions par cookie, codes de confirmation par e-mail."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import logging
import secrets
import smtplib
import struct
import time
import urllib.parse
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


# ------------------------------------------------------------------ code de l'appli d'authentification (TOTP)
# La même méthode que Google Authenticator, Microsoft Authenticator, etc. (RFC 6238 : 6 chiffres, 30 secondes).
def secret_double() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _code_du_pas(secret: str, pas: int) -> str:
    cle = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    h = hmac.new(cle, struct.pack(">Q", pas), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 10 ** 6:06d}"


def pas_du_code(secret: str, c: str, maintenant_s: float | None = None) -> int | None:
    """Rend le « pas » de 30 secondes auquel ce code correspond (celui d'avant et d'après acceptés), ou rien."""
    c = "".join(x for x in (c or "") if x.isdigit())
    if len(c) != 6 or not secret:
        return None
    ici = int((time.time() if maintenant_s is None else maintenant_s) // 30)
    for pas in (ici, ici - 1, ici + 1):
        if hmac.compare_digest(_code_du_pas(secret, pas), c):
            return pas
    return None


def lien_double(secret: str, email: str) -> str:
    """Le lien que l'appli d'authentification lit dans le code QR."""
    return (f"otpauth://totp/{urllib.parse.quote('BDM:' + email)}?secret={secret}"
            f"&issuer=BDM&algorithm=SHA1&digits=6&period=30")
