"""Initial schema (document verification) + Row-Level Security + insert-only audit log.

Revision ID: 0001
Revises:
Create Date: 2026-11-26

The initial tables are created from the ORM metadata (single source of truth); later revisions are generated
with ``alembic revision --autogenerate``. RLS: every tenant-scoped table only returns rows whose tenant_id equals
the session GUC ``app.tenant_id`` set by te_core.db.session_scope. FORCE makes it apply to the table owner too.
"""
from alembic import op
from sqlalchemy import text
from te_core.models import Base, TenantScoped

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

APP_ROLE = "tradeeagle_app"
IDENTITY_TABLES = {"users"}


def tenant_tables() -> list[str]:
    return sorted(m.class_.__tablename__ for m in Base.registry.mappers if issubclass(m.class_, TenantScoped))


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.create_all(bind)

    bind.execute(text(f"""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
            CREATE ROLE {APP_ROLE} NOLOGIN;
          END IF;
        END $$;"""))
    bind.execute(text("""
        CREATE OR REPLACE FUNCTION app_tenant() RETURNS uuid LANGUAGE sql STABLE AS
        $$ SELECT NULLIF(current_setting('app.tenant_id', true), '')::uuid $$;"""))

    for t in tenant_tables():
        bind.execute(text(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY"))
        bind.execute(text(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY"))
        using = "tenant_id = app_tenant()"
        if t in IDENTITY_TABLES:
            using += " OR current_setting('app.identity_lookup', true) = 'on'"
        bind.execute(text(f"CREATE POLICY tenant_isolation ON {t} USING ({using}) WITH CHECK ({using})"))
        if t == "audit_log":
            bind.execute(text(f"GRANT SELECT, INSERT ON {t} TO {APP_ROLE}"))
        else:
            bind.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {t} TO {APP_ROLE}"))
    bind.execute(text(f"GRANT SELECT, INSERT, UPDATE ON tenants TO {APP_ROLE}"))

    # audit_log is append-only even for the owner: block UPDATE/DELETE with a trigger
    bind.execute(text("""
        CREATE OR REPLACE FUNCTION audit_log_immutable() RETURNS trigger LANGUAGE plpgsql AS
        $$ BEGIN RAISE EXCEPTION 'audit_log is append-only'; END $$;"""))
    bind.execute(text("""CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE ON audit_log
                         FOR EACH ROW EXECUTE FUNCTION audit_log_immutable()"""))


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("DROP TRIGGER IF EXISTS audit_log_no_update ON audit_log"))
    Base.metadata.drop_all(bind)
    bind.execute(text("DROP FUNCTION IF EXISTS audit_log_immutable()"))
    bind.execute(text("DROP FUNCTION IF EXISTS app_tenant()"))
