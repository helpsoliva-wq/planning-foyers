# -*- coding: utf-8 -*-
"""
Le serveur de calcul : une machine séparée qui ne reçoit que des numéros, calcule, rend la réponse et oublie.
Il ne garde rien et ses journaux ne contiennent jamais le contenu des problèmes.

Lancer : uvicorn appli.serveur_calcul:app --port 8100
"""
from __future__ import annotations

import logging

from fastapi import Body, FastAPI, HTTPException

from .anonymat import FuiteDeNom, verifier
from .calcul import _local

logging.getLogger("uvicorn.access").disabled = True     # pas de journal des requêtes
app = FastAPI(title="Calcul de planning (numéros seulement)", docs_url=None, redoc_url=None, openapi_url=None)


@app.post("/{action}")
def calculer(action: str, message: dict = Body(...)):
    if action not in {"creer", "reparer", "controler", "pourquoi", "declarer_absence"}:
        raise HTTPException(404)
    try:
        verifier(message)            # le serveur de calcul refuse lui aussi tout texte libre
    except FuiteDeNom:
        raise HTTPException(422, "message refusé : il ne doit contenir que des numéros")
    return _local(action, message)


@app.get("/sante")
def sante():
    return {"ok": True}
