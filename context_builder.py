"""
context_builder.py — Construye contexto coherente entre archivos
El agente entiende cómo auth.py afecta a products.py, etc.
Evita inconsistencias entre archivos generados (ej: campo user_id en todos)
"""
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class ProjectSchema:
    """Shared understanding of project structure across all files."""
    # Database schema
    tables: dict = field(default_factory=dict)    # {table_name: [columns]}
    primary_keys: dict = field(default_factory=dict)  # {table: pk_field}
    # Auth
    auth_model: str = "JWT"                       # JWT | Session | Supabase
    user_id_field: str = "user_id"               # Field name for user reference
    auth_header: str = "Authorization: Bearer"
    # API
    api_prefix: str = "/api"
    api_version: str = "v1"
    base_url_env: str = "API_URL"
    # Frontend
    framework: str = "Next.js 15"
    state_management: str = "useState"
    styling: str = "Tailwind CSS"
    package_manager: str = "pnpm"
    # Backend
    backend_framework: str = "FastAPI"
    python_version: str = "3.12"
    # Database
    db_type: str = "PostgreSQL"
    db_url_env: str = "DATABASE_URL"
    # Generated files tracker
    generated_files: list = field(default_factory=list)
    file_exports: dict = field(default_factory=dict)  # {file: [exported functions/classes]}


class ContextBuilder:
    """
    Builds and maintains a shared ProjectSchema across all file generations.
    Each generated file contributes to and reads from this schema.
    """

    def __init__(self, solution, questionnaire_answers: dict,
                 domain_context=None, brief=None):
        self.solution = solution
        self.answers = questionnaire_answers
        self.domain_context = domain_context
        self.brief = brief
        self.schema = self._initialize_schema()

    def _initialize_schema(self) -> ProjectSchema:
        schema = ProjectSchema()

        # Set from solution
        stack = getattr(self.solution, 'stack_detail', {}) or {}
        if isinstance(stack, dict):
            schema.auth_model = stack.get('auth', 'JWT')
            if 'Next.js' in str(stack.get('frontend', '')):
                schema.framework = 'Next.js 15'
            if 'Supabase' in str(stack.get('database', '')):
                schema.db_type = 'PostgreSQL (Supabase)'
                schema.auth_model = 'Supabase Auth'

        # Set from answers
        text = str(self.answers).lower()
        if 'supabase' in text:
            schema.auth_model = 'Supabase Auth'
            schema.user_id_field = 'user_id'
        if 'session' in text and 'jwt' not in text:
            schema.auth_model = 'Session'

        # Multi-tenant aware
        if 'tenant' in text or 'sucursal' in text or 'empresa' in text:
            schema.user_id_field = 'user_id'
            schema.tables['tenants'] = ['id', 'name', 'slug', 'created_at']

        return schema

    def build_for_file(self, filepath: str, all_components: list) -> str:
        """
        Build coherent context for a specific file, referencing related files.
        """
        parts = [
            f"# CONTEXTO COMPARTIDO DEL PROYECTO",
            f"# Framework: {self.schema.backend_framework} + {self.schema.framework}",
            f"# Auth: {self.schema.auth_model} | user_id field: '{self.schema.user_id_field}'",
            f"# API prefix: {self.schema.api_prefix} | DB: {self.schema.db_type}",
            f"# Package manager: {self.schema.package_manager} (usar SIEMPRE en comandos npm)",
            "",
        ]

        # Add tables schema if we have it
        if self.schema.tables:
            parts.append("# TABLAS DE BASE DE DATOS (usar mismos nombres exactos):")
            for table, cols in list(self.schema.tables.items())[:5]:
                pk = self.schema.primary_keys.get(table, "id")
                parts.append(f"# {table}: pk={pk}, cols=[{', '.join(cols[:5])}]")
            parts.append("")

        # Reference related files
        related = self._get_related_files(filepath, all_components)
        if related:
            parts.append(f"# ARCHIVOS RELACIONADOS (mantener coherencia con ellos):")
            for rel in related[:4]:
                parts.append(f"# - {rel}")
            parts.append("")

        # Brief context
        if self.brief:
            parts.append(f"# PROYECTO: {self.brief.optimized_task[:120]}")
            if self.brief.implicit_features:
                parts.append(f"# FUNCIONES IMPLÍCITAS: {', '.join(self.brief.implicit_features[:5])}")

        return "\n".join(parts)

    def _get_related_files(self, filepath: str, all_components: list) -> list:
        """Find files that are related to the current one."""
        related = []
        fname = filepath.lower()

        if 'routes' in fname or 'auth' in fname:
            related.extend([c for c in all_components if 'models' in c.lower()])
        if 'frontend' in fname or '.tsx' in fname:
            related.extend([c for c in all_components if 'routes' in c.lower() and 'auth' in c.lower()])
        if 'checkout' in fname or 'payment' in fname:
            related.extend([c for c in all_components if 'products' in c.lower() or 'cart' in c.lower()])
        if 'schema' in fname:
            related.extend([c for c in all_components if 'models' in c.lower()][:2])

        return [r for r in related if r != filepath][:4]

    def update_from_schema_sql(self, schema_content: str):
        """Parse schema.sql to build shared table knowledge."""
        import re
        # Extract CREATE TABLE statements
        tables = re.findall(
            r'CREATE TABLE(?:\s+IF NOT EXISTS)?\s+(\w+)\s*\(([^;]+)\)',
            schema_content, re.IGNORECASE | re.DOTALL
        )
        for table_name, columns_block in tables:
            cols = []
            pk = 'id'
            for line in columns_block.splitlines():
                line = line.strip()
                if not line or line.startswith('--'):
                    continue
                col_match = re.match(r'(\w+)\s+', line)
                if col_match:
                    col = col_match.group(1)
                    if col.upper() not in ('CONSTRAINT', 'PRIMARY', 'FOREIGN', 'UNIQUE', 'INDEX', 'CREATE'):
                        cols.append(col)
                if 'PRIMARY KEY' in line.upper() and col_match:
                    pk = col_match.group(1)

            self.schema.tables[table_name.lower()] = cols[:10]
            self.schema.primary_keys[table_name.lower()] = pk

        logger.info(f"Schema parsed: {list(self.schema.tables.keys())}")

    def record_file_exports(self, filepath: str, exports: list):
        """Track what each file exports for cross-file references."""
        self.schema.generated_files.append(filepath)
        self.schema.file_exports[filepath] = exports

    def get_coherence_instructions(self, filepath: str) -> str:
        """Return specific coherence instructions for a file type."""
        fname = filepath.lower()
        instructions = []

        if 'frontend' in fname or '.tsx' in fname:
            instructions.append(
                f"- Usar '{self.schema.base_url_env}' como variable de entorno para la URL del API"
            )
            instructions.append(
                f"- El auth token viene del cookie/localStorage key 'access_token'"
            )
            instructions.append(
                f"- Usar '{self.schema.package_manager} install' NO 'npm install'"
            )

        if 'routes' in fname or 'api' in fname:
            instructions.append(
                f"- El campo de usuario en JWT se llama '{self.schema.user_id_field}'"
            )
            if self.schema.tables:
                instructions.append(
                    f"- Las tablas existentes son: {', '.join(list(self.schema.tables.keys())[:5])}"
                )

        if 'docker' in fname or 'compose' in fname:
            instructions.append(
                "- Frontend usa pnpm: en Dockerfile usar 'RUN npm install -g pnpm && pnpm install'"
            )

        return "\n".join(f"  {i}" for i in instructions) if instructions else ""
