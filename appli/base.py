# -*- coding: utf-8 -*-
"""La base de données de l'appli. Les noms vivent ici, et seulement ici.

Toutes les durées sont en minutes entières. Une maison ne voit jamais les données d'une autre maison :
chaque table rattachée à une maison porte `maison_id`, et chaque route vérifie l'accès.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from . import config


def maintenant() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Utilisateur(Base):
    __tablename__ = "utilisateurs"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    nom: Mapped[str] = mapped_column(String(200), default="")
    mot_de_passe: Mapped[str] = mapped_column(String(300))
    administrateur: Mapped[bool] = mapped_column(Boolean, default=False)
    # Double connexion : le secret de l'appli d'authentification (vide = pas activée), celui en cours de réglage,
    # et le dernier code utilisé (un code ne sert qu'une fois).
    double_secret: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    double_attente: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    double_pas: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    cree_le: Mapped[dt.datetime] = mapped_column(DateTime, default=maintenant)
    acces: Mapped[list["Acces"]] = relationship(back_populates="utilisateur", cascade="all, delete-orphan")


class Connexion(Base):
    """Une session ouverte (jeton dans un cookie), ou un code de confirmation en attente."""
    __tablename__ = "connexions"
    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"))
    jeton: Mapped[str] = mapped_column(String(128), unique=True, index=True)      # l'empreinte du jeton, jamais le jeton
    code: Mapped[str] = mapped_column(String(128), default="")      # empreinte du code e-mail, vide une fois confirmé
    essais: Mapped[int] = mapped_column(Integer, default=0)
    confirmee: Mapped[bool] = mapped_column(Boolean, default=False)
    expire_le: Mapped[dt.datetime] = mapped_column(DateTime)
    vue_le: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)   # dernière activité (déconnexion automatique)


class JournalAcces(Base):
    """Le journal des accès : qui s'est connecté, quand, et les essais refusés. Jamais de mot de passe ici."""
    __tablename__ = "journal_acces"
    id: Mapped[int] = mapped_column(primary_key=True)
    quand: Mapped[dt.datetime] = mapped_column(DateTime, default=maintenant, index=True)
    email: Mapped[str] = mapped_column(String(200), index=True)
    evenement: Mapped[str] = mapped_column(String(30))      # connexion | refus | bloque | deconnexion | compte | inactif
    adresse: Mapped[str] = mapped_column(String(60), default="")


class Maison(Base):
    __tablename__ = "maisons"
    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(200))
    canton: Mapped[str] = mapped_column(String(2), default="VD")
    semaine_minutes: Mapped[int] = mapped_column(Integer, default=2490)        # 41,5 h pour un 100 %
    jour_employeur: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # AAAA-MM-JJ
    premier_mois: Mapped[str] = mapped_column(String(7), default="")            # AAAA-MM
    espace_equipe: Mapped[bool] = mapped_column(Boolean, default=False)
    questionnaire_etape: Mapped[int] = mapped_column(Integer, default=1)        # 5 = terminé
    reglages: Mapped[dict] = mapped_column(JSON, default=dict)                  # règles de la maison (étage 2)
    priorites: Mapped[list] = mapped_column(JSON, default=list)
    cree_le: Mapped[dt.datetime] = mapped_column(DateTime, default=maintenant)
    postes: Mapped[list["Poste"]] = relationship(back_populates="maison", cascade="all, delete-orphan",
                                                 order_by="Poste.ordre")
    personnes: Mapped[list["Personne"]] = relationship(back_populates="maison", cascade="all, delete-orphan",
                                                       order_by="Personne.ordre")
    mois: Mapped[list["Mois"]] = relationship(back_populates="maison", cascade="all, delete-orphan")


class Acces(Base):
    __tablename__ = "acces"
    __table_args__ = (UniqueConstraint("utilisateur_id", "maison_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"))
    maison_id: Mapped[int] = mapped_column(ForeignKey("maisons.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20), default="planifie")          # planifie (a réglé la maison, tous les droits) | invite (le planning seulement)
    utilisateur: Mapped[Utilisateur] = relationship(back_populates="acces")
    maison: Mapped[Maison] = relationship()


class Invitation(Base):
    """Un lien à envoyer à la personne qui fait le planning d'une maison déjà réglée. Il sert une seule fois."""
    __tablename__ = "invitations"
    id: Mapped[int] = mapped_column(primary_key=True)
    maison_id: Mapped[int] = mapped_column(ForeignKey("maisons.id", ondelete="CASCADE"), index=True)
    jeton: Mapped[str] = mapped_column(String(128), unique=True, index=True)      # l'empreinte du jeton, jamais le jeton
    cree_par: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"))
    cree_le: Mapped[dt.datetime] = mapped_column(DateTime, default=maintenant)
    expire_le: Mapped[dt.datetime] = mapped_column(DateTime)
    utilisee_par: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


class Poste(Base):
    __tablename__ = "postes"
    id: Mapped[int] = mapped_column(primary_key=True)
    maison_id: Mapped[int] = mapped_column(ForeignKey("maisons.id", ondelete="CASCADE"), index=True)
    ordre: Mapped[int] = mapped_column(Integer, default=0)
    symbole: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(String(200), default="")
    debut: Mapped[int] = mapped_column(Integer)                  # minutes depuis minuit
    fin: Mapped[int] = mapped_column(Integer)                    # peut dépasser 1440 (nuit)
    pause: Mapped[int] = mapped_column(Integer, default=0)
    type: Mapped[str] = mapped_column(String(20), default="accompagnement")   # accompagnement | court | nuit
    besoin: Mapped[list] = mapped_column(JSON, default=lambda: [1] * 7)       # lundi … dimanche
    besoin_ferie: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # vide = comme le jour de la semaine
    interim: Mapped[str] = mapped_column(String(20), default="permis")        # permis | jamais | vide_permis
    couleur: Mapped[str] = mapped_column(String(10), default="")
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    # Quand la personne prévue est absente : remplace-t-on ce poste ? Vide = selon le type (une journée courte non).
    remplace: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    maison: Mapped[Maison] = relationship(back_populates="postes")

    @property
    def se_remplace(self) -> bool:
        return self.type != "court" if self.remplace is None else bool(self.remplace)

    @property
    def compte(self) -> int:
        return max(0, self.fin - self.debut - self.pause)


class Personne(Base):
    __tablename__ = "personnes"
    id: Mapped[int] = mapped_column(primary_key=True)
    maison_id: Mapped[int] = mapped_column(ForeignKey("maisons.id", ondelete="CASCADE"), index=True)
    ordre: Mapped[int] = mapped_column(Integer, default=0)
    prenom: Mapped[str] = mapped_column(String(100), default="")
    nom: Mapped[str] = mapped_column(String(100), default="")
    statut: Mapped[str] = mapped_column(String(20), default="fixe")           # fixe | remplacant
    taux: Mapped[int] = mapped_column(Integer, default=100)                   # en %
    volume_mois: Mapped[int] = mapped_column(Integer, default=155 * 60)       # remplaçant : volume voulu par mois
    postes: Mapped[list] = mapped_column(JSON, default=list)                  # id des postes qu'elle fait
    referent: Mapped[list] = mapped_column(JSON, default=list)                # id des accompagnements dont elle est référente
    solde: Mapped[int] = mapped_column(Integer, default=0)                    # solde tipee (minutes, + = heures sup)
    heures_annee: Mapped[int] = mapped_column(Integer, default=0)             # remplaçant : faites depuis le 1er janvier
    heures_annee_au: Mapped[str] = mapped_column(String(7), default="")       # mois jusqu'où heures_annee compte (AAAA-MM)
    fin_contrat: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    jours_impossibles: Mapped[list] = mapped_column(JSON, default=list)       # 0 = lundi
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)             # menu de l'étage 3
    remarques: Mapped[str] = mapped_column(Text, default="")                  # JAMAIS envoyées au calcul
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    maison: Mapped[Maison] = relationship(back_populates="personnes")

    @property
    def nom_complet(self) -> str:
        return f"{self.prenom} {self.nom}".strip()


class Mois(Base):
    __tablename__ = "mois"
    __table_args__ = (UniqueConstraint("maison_id", "annee", "mois"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    maison_id: Mapped[int] = mapped_column(ForeignKey("maisons.id", ondelete="CASCADE"), index=True)
    annee: Mapped[int] = mapped_column(Integer)
    mois: Mapped[int] = mapped_column(Integer)
    a_faire_100: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)   # « À faire » tipee pour un 100 %
    # saisies[personne_id] = {"solde", "heures_annee", "vacances": [jours], "absences": [jours],
    #                         "requis": [{"jour", "postes"}], "souhaits_libres": [jours]}
    saisies: Mapped[dict] = mapped_column(JSON, default=dict)
    exceptions: Mapped[list] = mapped_column(JSON, default=list)              # [{"poste", "jour", "nombre"}]
    # plan : cases en identifiants de la base ; {"cases": [{"jour", "poste", "personne", "debut"?, "fin"?, "compte"?}],
    #                                            "manques": [{"jour", "poste", "nombre"}]}
    plan: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    verrous: Mapped[list] = mapped_column(JSON, default=list)                 # [{"personne", "jour"}]
    infos: Mapped[dict] = mapped_column(JSON, default=dict)                   # durée, niveaux, origine…
    etat: Mapped[str] = mapped_column(String(20), default="brouillon")        # brouillon | valide
    valide_le: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    maison: Mapped[Maison] = relationship(back_populates="mois")


class Historique(Base):
    """Chaque changement d'un mois, pour savoir qui a changé quoi et pouvoir revenir en arrière."""
    __tablename__ = "historique"
    id: Mapped[int] = mapped_column(primary_key=True)
    mois_id: Mapped[int] = mapped_column(ForeignKey("mois.id", ondelete="CASCADE"), index=True)
    quand: Mapped[dt.datetime] = mapped_column(DateTime, default=maintenant)
    qui: Mapped[str] = mapped_column(String(200), default="")
    libelle: Mapped[str] = mapped_column(String(500))
    etat_avant: Mapped[dict] = mapped_column(JSON)                            # plan, saisies, exceptions, verrous
    changements: Mapped[list] = mapped_column(JSON, default=list)


class Travail(Base):
    """Un calcul long (créer le mois, réparer) qui tourne en arrière-plan."""
    __tablename__ = "travaux"
    id: Mapped[int] = mapped_column(primary_key=True)
    maison_id: Mapped[int] = mapped_column(ForeignKey("maisons.id", ondelete="CASCADE"), index=True)
    mois_id: Mapped[Optional[int]] = mapped_column(ForeignKey("mois.id", ondelete="CASCADE"), nullable=True)
    genre: Mapped[str] = mapped_column(String(30))
    etat: Mapped[str] = mapped_column(String(20), default="en_cours")         # en_cours | fini | erreur
    duree_prevue: Mapped[int] = mapped_column(Integer, default=60)
    resultat: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    erreur: Mapped[str] = mapped_column(Text, default="")
    cree_le: Mapped[dt.datetime] = mapped_column(DateTime, default=maintenant)


_moteur = None
_fabrique = None


def mettre_a_niveau(moteur) -> list[str]:
    """Ajoute à une base déjà en place les colonnes apparues depuis (toujours facultatives). Rien n'est retiré."""
    from sqlalchemy import inspect, text
    ajoutees = []
    lecteur = inspect(moteur)
    with moteur.begin() as cx:
        for table in Base.metadata.sorted_tables:
            if not lecteur.has_table(table.name):
                continue
            presentes = {c["name"] for c in lecteur.get_columns(table.name)}
            for col in table.columns:
                if col.name not in presentes and col.nullable:
                    genre = col.type.compile(dialect=moteur.dialect)
                    cx.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {genre}'))
                    ajoutees.append(f"{table.name}.{col.name}")
    return ajoutees


def initialiser(url: Optional[str] = None):
    """Crée (si besoin) la base et rend la fabrique de sessions."""
    global _moteur, _fabrique
    url = url or config.BASE_URL
    if url.startswith("sqlite:///"):
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    _moteur = create_engine(url, connect_args=args)
    Base.metadata.create_all(_moteur)
    mettre_a_niveau(_moteur)
    _fabrique = sessionmaker(bind=_moteur, expire_on_commit=False)
    return _fabrique


def session() -> Session:
    if _fabrique is None:
        initialiser()
    return _fabrique()
