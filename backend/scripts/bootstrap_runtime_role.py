"""Create a least-privilege PostgreSQL role for the LifeCare API."""
import os
import re

import psycopg
from psycopg import sql


def validate_runtime_role(app_user: str, app_password: str) -> None:
    if app_user != "lifecare_app":
        raise ValueError("The runtime role must be the fixed lifecare_app role.")
    if not re.fullmatch(r"[A-Fa-f0-9]{64,128}", app_password or ""):
        raise ValueError("LIFECARE_APP_DB_PASSWORD must be 32–64 random bytes encoded as hex.")


def bootstrap_runtime_role(admin_url: str, app_user: str, app_password: str) -> None:
    validate_runtime_role(app_user, app_password)
    with psycopg.connect(admin_url, autocommit=True) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user")
            database_name, migration_owner = cursor.fetchone()
            if migration_owner == app_user:
                raise RuntimeError("The migration owner and API runtime role must be different.")
            cursor.execute(
                sql.SQL("SELECT 1 FROM pg_roles WHERE rolname = {}").format(sql.Literal(app_user))
            )
            if cursor.fetchone():
                cursor.execute(
                    sql.SQL(
                        "ALTER ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
                    ).format(sql.Identifier(app_user), sql.Literal(app_password))
                )
            else:
                cursor.execute(
                    sql.SQL(
                        "CREATE ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
                    ).format(sql.Identifier(app_user), sql.Literal(app_password))
                )
            cursor.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(database_name), sql.Identifier(app_user)
                )
            )
            cursor.execute(
                sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            )
            cursor.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(app_user))
            )
            cursor.execute(
                sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}")
                .format(sql.Identifier(app_user))
            )
            cursor.execute(
                sql.SQL("GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {}")
                .format(sql.Identifier(app_user))
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
                ).format(sql.Identifier(migration_owner), sql.Identifier(app_user))
            )
            cursor.execute(
                sql.SQL(
                    "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public "
                    "GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {}"
                ).format(sql.Identifier(migration_owner), sql.Identifier(app_user))
            )


def main() -> None:
    admin_url = os.environ.get("DATABASE_ADMIN_URL")
    app_user = os.environ.get("LIFECARE_APP_DB_USER", "lifecare_app")
    app_password = os.environ.get("LIFECARE_APP_DB_PASSWORD", "")
    if not admin_url:
        raise RuntimeError("DATABASE_ADMIN_URL is required.")
    bootstrap_runtime_role(admin_url, app_user, app_password)
    print("Least-privilege LifeCare API database role is ready.")


if __name__ == "__main__":
    main()
