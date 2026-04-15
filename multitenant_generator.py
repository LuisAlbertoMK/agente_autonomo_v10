from typing import Optional
"""
multitenant_generator.py — Genera patrones SQL multi-tenant
Añade tenant_id + RLS (Row Level Security) a un schema existente
Útil para: clínicas con varios doctores, tiendas con sucursales, SaaS empresas
"""
import re
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Multi-tenant RLS template
MULTITENANT_SCHEMA_TEMPLATE = """-- ============================================================
-- MULTI-TENANT SCHEMA EXTENSION
-- Agente Autónomo IA v7 — Generado automáticamente
-- ============================================================

-- 1. Tenants table (organizations/branches/companies)
CREATE TABLE IF NOT EXISTS tenants (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL,
    slug        TEXT UNIQUE NOT NULL,        -- URL identifier: "clinica-lopez"
    plan        TEXT DEFAULT 'free',         -- free/basic/pro/enterprise
    settings    JSONB DEFAULT '{{{{}}}}',         -- tenant-specific config
    active      BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_tenants_slug ON tenants(slug);

-- 2. Function to get current tenant from session variable
CREATE OR REPLACE FUNCTION current_tenant_id() RETURNS UUID AS $$
    SELECT COALESCE(
        current_setting('app.tenant_id', true)::UUID,
        NULL
    );
$$ LANGUAGE sql STABLE;

-- 3. Add tenant_id to all business tables
{tenant_columns}

-- 4. Row Level Security policies
ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;

{rls_policies}

-- 5. Function to set tenant context (call at session start)
CREATE OR REPLACE FUNCTION set_tenant(p_tenant_id UUID) RETURNS void AS $$
BEGIN
    PERFORM set_config('app.tenant_id', p_tenant_id::TEXT, FALSE);
END;
$$ LANGUAGE plpgsql;

-- 6. Trigger to auto-fill tenant_id on INSERT
CREATE OR REPLACE FUNCTION auto_set_tenant_id()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.tenant_id IS NULL THEN
        NEW.{{{tenant_id}}} := current_tenant_id();
    END IF;
    IF NEW.tenant_id IS NULL THEN
        RAISE EXCEPTION 'tenant_id required — call set_tenant() first';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 7. Example usage in FastAPI:
-- async def get_db(request: Request):
--     tenant_id = request.headers.get("X-Tenant-ID")
--     await db.execute(f"SELECT set_tenant('{{tenant_id}}')")
--     yield db
"""

FASTAPI_TENANT_MIDDLEWARE = '''"""
tenant_middleware.py — Middleware para multi-tenant en FastAPI
Extrae el tenant del header X-Tenant-ID o del JWT token
"""
import uuid
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware

class TenantMiddleware(BaseHTTPMiddleware):
    """
    Extracts tenant_id from:
    1. X-Tenant-ID header (for API calls)
    2. JWT claims (for web app sessions)
    Sets app.tenant_id in PostgreSQL session
    """
    
    # Routes that don't require tenant context
    EXEMPT_PATHS = {"/health", "/docs", "/openapi.json", 
                    "/api/auth/login", "/api/auth/register"}
    
    async def dispatch(self, request: Request, call_next):
        if request.url.path in self.EXEMPT_PATHS:
            return await call_next(request)
        
        tenant_id = (
            request.headers.get("X-Tenant-ID") or
            request.state.__dict__.get("tenant_id")
        )
        
        if not tenant_id:
            # Try to get from JWT (if authenticated)
            pass  # Implement based on your auth system
        
        if tenant_id:
            try:
                uuid.UUID(tenant_id)  # Validate UUID format
                request.state.tenant_id = tenant_id
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid tenant ID")
        
        response = await call_next(request)
        return response

# In main.py:
# app.add_middleware(TenantMiddleware)
'''


class MultitenantGenerator:
    # Tables that typically need tenant isolation
    BUSINESS_TABLES = [
        "users", "products", "orders", "appointments", "clients",
        "inventory", "payments", "notifications", "reports", "categories",
        "services", "staff", "schedules", "invoices", "customers"
    ]

    def __init__(self, project_dir: Path):
        self.project_dir = Path(project_dir)

    def _find_schema(self) -> Optional[Path]:
        candidates = [
            self.project_dir / "database" / "schema.sql",
            self.project_dir / "schema.sql",
            self.project_dir / "db" / "schema.sql",
        ]
        for c in candidates:
            if c.exists():
                return c
        return None

    def _detect_tables(self, schema_content: str) -> list:
        """Extract table names from existing schema."""
        tables = re.findall(
            r'CREATE TABLE(?:\s+IF NOT EXISTS)?\s+(\w+)',
            schema_content, re.IGNORECASE
        )
        # Filter to business tables (exclude tenants itself)
        return [t for t in tables if t.lower() in self.BUSINESS_TABLES
                and t.lower() != "tenants"]

    def generate_multitenant_migration(self, tables: list = None) -> str:
        """Generate SQL migration to add multi-tenant support."""
        schema_path = self._find_schema()
        existing_tables = []

        if schema_path:
            content = schema_path.read_text()
            existing_tables = self._detect_tables(content)

        target_tables = tables or existing_tables or self.BUSINESS_TABLES[:5]

        # Generate tenant_id columns
        tenant_columns = []
        for table in target_tables:
            tenant_columns.append(f"""
-- Add tenant_id to {table}
ALTER TABLE {table}
    ADD COLUMN IF NOT EXISTS tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS idx_{table}_tenant ON {table}(tenant_id);
CREATE TRIGGER auto_tenant_{table}
    BEFORE INSERT ON {table}
    FOR EACH ROW EXECUTE FUNCTION auto_set_tenant_id();""")

        # Generate RLS policies
        rls_policies = [
            f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" for table in target_tables
        ] + [
            f"""CREATE POLICY tenant_isolation_{table} ON {table}
    USING (tenant_id = current_tenant_id())
    WITH CHECK (tenant_id = current_tenant_id());""" for table in target_tables
        ]

        migration = MULTITENANT_SCHEMA_TEMPLATE.replace(
            "{tenant_columns}", "\n".join(tenant_columns)
        ).replace(
            "{rls_policies}", "\n".join(rls_policies)
        )

        return migration

    def apply(self) -> list:
        """Generate and save multi-tenant files."""
        created = []

        # Generate migration SQL
        migration = self.generate_multitenant_migration()
        migration_path = self.project_dir / "database" / "migration_multitenant.sql"
        migration_path.parent.mkdir(exist_ok=True)
        migration_path.write_text(migration)
        created.append(str(migration_path.relative_to(self.project_dir)))

        # Generate FastAPI middleware
        middleware_path = self.project_dir / "backend" / "tenant_middleware.py"
        if middleware_path.parent.exists():
            middleware_path.write_text(FASTAPI_TENANT_MIDDLEWARE)
            created.append(str(middleware_path.relative_to(self.project_dir)))

        logger.info(f"Multi-tenant files: {created}")
        return created


