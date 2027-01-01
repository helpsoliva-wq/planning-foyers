# -*- coding: utf-8 -*-
"""
Petits gestes de dépannage, à lancer sur le serveur par la personne qui l'administre.

    python -m appli.outils retirer-double adresse@exemple.ch     (téléphone perdu : la personne règlera à nouveau)
    python -m appli.outils mot-de-passe adresse@exemple.ch       (mot de passe oublié : en donne un nouveau, à changer)
    python -m appli.outils comptes                               (la liste des comptes, sans mot de passe)
"""
from __future__ import annotations

import secrets
import sys

from sqlalchemy import select

from .base import Connexion, Utilisateur, initialiser
from .securite import empreinte


def main(args: list[str]) -> int:
    fabrique = initialiser()
    with fabrique() as s:
        if args[:1] == ["comptes"]:
            for u in s.scalars(select(Utilisateur).order_by(Utilisateur.id)).all():
                print(u.id, u.email, "double connexion : oui" if u.double_secret else "double connexion : non")
            return 0
        if args[:1] == ["retirer-double"] and len(args) == 2:
            u = s.scalar(select(Utilisateur).where(Utilisateur.email == args[1].strip().lower()))
            if not u:
                print("Aucun compte avec cette adresse.")
                return 1
            u.double_secret, u.double_attente, u.double_pas = None, None, None
            for c in s.scalars(select(Connexion).where(Connexion.utilisateur_id == u.id)).all():
                s.delete(c)                     # toutes ses sessions sont fermées
            s.commit()
            print("Double connexion retirée. À sa prochaine connexion, la personne la règle à nouveau.")
            return 0
        if args[:1] == ["mot-de-passe"] and len(args) == 2:
            u = s.scalar(select(Utilisateur).where(Utilisateur.email == args[1].strip().lower()))
            if not u:
                print("Aucun compte avec cette adresse.")
                return 1
            nouveau = secrets.token_urlsafe(12)
            u.mot_de_passe = empreinte(nouveau)
            for c in s.scalars(select(Connexion).where(Connexion.utilisateur_id == u.id)).all():
                s.delete(c)
            s.commit()
            print("Nouveau mot de passe (à donner de vive voix, affiché une seule fois) :", nouveau)
            return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
