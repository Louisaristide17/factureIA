"""
Gestionnaire d'authentification – délègue à SQLite via db_manager.
Conserve la même interface publique pour ne rien casser.
"""
from core.db_manager import (
    authenticate, change_password, count_users, get_user, is_admin,
    must_change_password, register,
)


def user_exists(username: str) -> bool:
    return bool(get_user(username))


# authenticate() et register() sont réexportés directement
__all__ = ["authenticate", "register", "user_exists", "get_user",
           "change_password", "count_users", "is_admin", "must_change_password"]
