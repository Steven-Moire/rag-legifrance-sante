"""Contenu par défaut de users.json au premier démarrage — aucun mot de passe connu.

Fonction pure (aucun accès disque) extraite de auth_service._bootstrap_users le
2026-10-13 : auth_service garde les E/S (existence du fichier, création du
répertoire, écriture) et reste le seul importeur de ce module (R12).
"""

import logging
import os
import secrets

from werkzeug.security import generate_password_hash


def build_default_users(hash_method: str) -> dict:
    """Construit le dict users.json initial (admin + user).

    Mots de passe : INITIAL_ADMIN_PASSWORD / INITIAL_USER_PASSWORD si présents,
    sinon générés aléatoirement et journalisés UNE seule fois (WARNING).
    """
    admin_pwd = os.getenv("INITIAL_ADMIN_PASSWORD") or secrets.token_urlsafe(16)
    user_pwd = os.getenv("INITIAL_USER_PASSWORD") or secrets.token_urlsafe(16)

    if not os.getenv("INITIAL_ADMIN_PASSWORD"):
        logging.getLogger(__name__).warning(
            "AUTH BOOTSTRAP — INITIAL_ADMIN_PASSWORD non fourni, mot de passe "
            "généré une seule fois pour 'admin' : %s (notez-le, il ne sera plus "
            "jamais affiché — changez-le ou fixez INITIAL_ADMIN_PASSWORD au "
            "prochain déploiement pour une valeur stable)",
            admin_pwd,
        )
    if not os.getenv("INITIAL_USER_PASSWORD"):
        logging.getLogger(__name__).warning(
            "AUTH BOOTSTRAP — INITIAL_USER_PASSWORD non fourni, mot de passe "
            "généré une seule fois pour 'user' : %s",
            user_pwd,
        )

    default = {
        "_readme": (
            "Jamais commité (répertoire auth/ par défaut gitignoré via "
            "services/review/.gitignore). Modifier/ajouter des comptes via "
            "werkzeug.security.generate_password_hash(). Voir AUTH_STATE_DIR pour "
            "monter ce fichier sur un volume persistant en prod."
        ),
        "users": {
            "user": {
                "hash": generate_password_hash(user_pwd, method=hash_method),
                "role": "user",
                "display_name": "Utilisateur",
            },
            "admin": {
                "hash": generate_password_hash(admin_pwd, method=hash_method),
                "role": "admin",
                "display_name": "Administrateur",
            },
        },
    }
    return default
