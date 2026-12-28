"""Create least-privilege LifeCare roles on PostgreSQL, including Supabase.

Uses the database owner/admin URL only for one-time role setup. Alembic runs
as lifecare_migrator; the API connects only as lifecare_app.
"""
import os
import re

import psycopg
from psycopg import sql

ROLE_PASSWORD = re.compile(r"[A-Fa-f0-9]{64,128}\Z")


def validate_role_password(role_name: str, password: str) -> None:
    if role_name not in {"lifecare_migrator", "lifecare_app"}:
        raise ValueError("Only the fixed LifeCare migration and API roles are allowed.")
    if not ROLE_PASSWORD.fullmatch(password or ""):
        raise ValueError("Role passwords must be 32–64 random bytes encoded as hex.")


def _ensure_role(cursor, role_name: str, password: str) -> None:
    validate_role_password(role_name, password)
    cursor.execute(sql.SQL("SELECT 1 FROM pg_roles WHERE rolname = {}").format(sql.Literal(role_name)))
    if cursor.fetchone():
        cursor.execute(
            sql.SQL(
                "ALTER ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
            ).format(sql.Identifier(role_name), sql.Literal(password))
        )
    else:
        cursor.execute(
            sql.SQL(
                "CREATE ROLE {} WITH LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
            ).format(sql.Identifier(role_name), sql.Literal(password))
        )


def bootstrap_database_roles(
    admin_url: str,
    migration_password: str,
    app_password: str,
) -> None:
    validate_role_password("lifecare_migrator", migration_password)
    validate_role_password("lifecare_app", app_password)
    if migration_password == app_password:
        raise ValueError("Migration and API database passwords must be different.")

    with psycopg.connect(admin_url, autocommit=True) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user")
            database_name, bootstrap_user = cursor.fetchone()
            if bootstrap_user in {"lifecare_migrator", "lifecare_app"}:
                raise RuntimeError("Use the separate database bootstrap administrator for role setup.")

            _ensure_role(cursor, "lifecare_migrator", migration_password)
            _ensure_role(cursor, "lifecare_app", app_password)

            cursor.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                    sql.Identifier(database_name),
                    sql.Identifier("lifecare_migrator"),
                    sql.Identifier("lifecare_app"),
                )
            )
            cursor.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            cursor.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC")
            cursor.execute("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC")
            for grantee in ("anon", "authenticated", "service_role"):
                cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (grantee,))
                if cursor.fetchone():
                    cursor.execute(
                        sql.SQL("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {}").format(
                            sql.Identifier(grantee)
                        )
                    )
                    cursor.execute(
                        sql.SQL("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {}").format(
                            sql.Identifier(grantee)
                        )
                    )
            cursor.execute(
                sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(
                    sql.Identifier("lifecare_migrator")
                )
            )
            cursor.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier("lifecare_app"))
            )
            cursor.execute(
                sql.SQL(
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}"
                ).format(sql.Identifier("lifecare_app"))
            )
            cursor.execute(
                sql.SQL(
                    "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {}"
                ).format(sql.Identifier("lifecare_app"))
            )

            # Configure defaults as the migration role itself. Supabase and CI
            # can use different bootstrap admins; SET ROLE ensures ownership.
            cursor.execute("GRANT lifecare_migrator TO CURRENT_USER")
            cursor.execute("SET ROLE lifecare_migrator")
            cursor.execute(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "REVOKE ALL ON TABLES FROM PUBLIC"
            )
            cursor.execute(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO lifecare_app"
            )
            cursor.execute(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO lifecare_app"
            )
            cursor.execute(
                "ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC"
            )
            cursor.execute("RESET ROLE")
            cursor.execute("REVOKE lifecare_migrator FROM CURRENT_USER")



def main() -> None:
    admin_url = os.environ.get("DATABASE_ADMIN_URL")
    migration_password = os.environ.get("LIFECARE_MIGRATION_DB_PASSWORD", "")
    app_password = os.environ.get("LIFECARE_APP_DB_PASSWORD", "")
    if not admin_url:
        raise RuntimeError("DATABASE_ADMIN_URL is required.")
    bootstrap_database_roles(admin_url, migration_password, app_password)
    print("Separate LifeCare migration and API database roles are ready.")


if __name__ == "__main__":
    main()
