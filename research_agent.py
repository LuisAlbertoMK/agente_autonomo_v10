"""
research_agent.py — Investiga el dominio del proyecto ANTES de generar código
Usa search_manager → construye domain_context.json
Fase -1 del pipeline principal
"""
import json
from typing import Optional
import logging
from pathlib import Path
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class DomainContext:
    domain: str                           # e.g. "veterinaria"
    description: str = ""                 # what this business does
    typical_services: list = field(default_factory=list)
    typical_users: list = field(default_factory=list)
    key_features: list = field(default_factory=list)
    mobile_needed: bool = False
    mobile_reason: str = ""
    recommended_stack: dict = field(default_factory=dict)
    competitors_reference: list = field(default_factory=list)
    security_requirements: list = field(default_factory=list)
    regulatory_notes: str = ""
    raw_research: list = field(default_factory=list)   # raw search snippets

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    def to_context_string(self) -> str:
        """Human-readable string for LLM context injection."""
        lines = [
            f"DOMINIO: {self.domain}",
            f"DESCRIPCIÓN: {self.description}",
            f"\nSERVICIOS TÍPICOS:",
            *[f"  - {s}" for s in self.typical_services],
            f"\nUSUARIOS PRINCIPALES:",
            *[f"  - {u}" for u in self.typical_users],
            f"\nFUNCIONALIDADES CLAVE:",
            *[f"  - {f}" for f in self.key_features],
            f"\nAPP MÓVIL NECESARIA: {'Sí' if self.mobile_needed else 'No'} — {self.mobile_reason}",
            f"\nSEGURIDAD:",
            *[f"  - {s}" for s in self.security_requirements],
        ]
        if self.regulatory_notes:
            lines.append(f"\nCOMPLIANCE: {self.regulatory_notes}")
        return "\n".join(lines)


class ResearchAgent:
    # Queries to run for any domain
    QUERY_TEMPLATES = [
        "{domain} servicios que ofrece 2026",
        "{domain} software gestión qué necesita sistema web",
        "{domain} app móvil clientes necesidades",
        "{domain} seguridad datos regulaciones privacidad",
        "mejores prácticas desarrollo web {domain} stack tecnológico",
    ]

    def __init__(self, platform_manager, search_manager=None):
        self.pm = platform_manager
        from search_manager import SearchManager
        self.sm = search_manager or SearchManager()

    def research(self, task: str, domain: str = "") -> DomainContext:
        """
        Research a domain and return structured DomainContext.
        task: full user description e.g. "página web para veterinaria"
        domain: extracted domain e.g. "veterinaria"
        """
        if not domain:
            domain = self._extract_domain(task)

        logger.info(f"🔎 Investigando dominio: {domain}")
        print(f"\n  🔎 Investigando: '{domain}'")

        # Step 1: Search the web
        raw_snippets = self._run_searches(domain)

        # Step 2: Ask LLM to structure the research
        context = self._synthesize(task, domain, raw_snippets)
        context.raw_research = raw_snippets

        # Step 3: Save to disk
        self._save(domain, context)

        return context

    def _extract_domain(self, task: str) -> str:
        """Simple keyword extraction for domain."""
        # Remove common verbs and articles
        stopwords = {"crea", "crear", "haz", "hacer", "una", "un", "para",
                     "página", "pagina", "web", "sitio", "app", "aplicación",
                     "sistema", "plataforma", "de", "la", "el", "con", "y",
                     "que", "sea", "debe", "necesita"}
        words = task.lower().split()
        candidates = [w for w in words if w not in stopwords and len(w) > 3]
        return candidates[0] if candidates else task[:20]

    def _run_searches(self, domain: str) -> list:
        """Run all search queries and collect snippets."""
        snippets = []
        for template in self.QUERY_TEMPLATES:
            query = template.format(domain=domain)
            try:
                results = self.sm.search(query, num_results=3)
                for r in results:
                    if r.snippet and len(r.snippet) > 50:
                        snippets.append({
                            "query": query,
                            "title": r.title,
                            "snippet": r.snippet[:500],
                            "url": r.url,
                        })
                        print(f"  📄 {r.title[:60]}")
            except Exception as e:
                logger.debug(f"Search failed: {e}")

        # If no results (offline), use LLM knowledge only
        if not snippets:
            logger.info("No web results — using LLM knowledge only")
            snippets = [{"query": "offline", "title": "LLM knowledge",
                        "snippet": f"Researching {domain} from training data.", "url": ""}]

        return snippets

    def _synthesize(self, task: str, domain: str,
                    raw_snippets: list) -> DomainContext:
        """Use LLM to structure raw research into DomainContext."""
        snippets_text = "\n".join(
            f"- [{s['title']}]: {s['snippet']}"
            for s in raw_snippets[:10]
        )

        system = """Eres un analista de requerimientos de software senior.
Tu trabajo es analizar investigación sobre un dominio de negocio y extraer
información estructurada para guiar el desarrollo de software.
Responde SOLO con JSON válido, sin texto adicional ni bloques markdown."""

        prompt = f"""Dominio investigado: {domain}
Tarea del usuario: {task}

Información recopilada de internet:
{snippets_text}

Basándote en esta investigación, responde en JSON con esta estructura exacta:
{{
  "description": "qué hace este tipo de negocio en una oración",
  "typical_services": ["servicio1", "servicio2", "servicio3", "servicio4", "servicio5"],
  "typical_users": ["tipo_usuario1", "tipo_usuario2", "tipo_usuario3"],
  "key_features": ["funcionalidad1", "funcionalidad2", "funcionalidad3", "funcionalidad4", "funcionalidad5"],
  "mobile_needed": true,
  "mobile_reason": "por qué sí/no se necesita app móvil para este dominio",
  "recommended_stack": {{
    "backend": "FastAPI o Django REST",
    "frontend": "Next.js 15 + TypeScript",
    "database": "PostgreSQL",
    "auth": "Supabase Auth o JWT",
    "mobile": "PWA o React Native (si aplica)",
    "deploy": "Docker Compose"
  }},
  "competitors_reference": ["competidor1", "competidor2"],
  "security_requirements": ["requisito_seguridad1", "requisito_seguridad2", "requisito_seguridad3"],
  "regulatory_notes": "normativas o regulaciones relevantes si aplican (GDPR, datos médicos, etc.)"
}}"""

        try:
            result = self.pm.call(
                messages=[{"role": "user", "content": prompt}],
                system=system,
                model_hint="free",
                max_tokens=1500,
                temperature=0.3,
            )
            text = result["content"].strip()
            # Strip markdown fences if present
            import re
            text = re.sub(r'^```[\w]*\n?', '', text)
            text = re.sub(r'\n?```$', '', text)
            data = json.loads(text)

            return DomainContext(
                domain=domain,
                description=data.get("description", ""),
                typical_services=data.get("typical_services", []),
                typical_users=data.get("typical_users", []),
                key_features=data.get("key_features", []),
                mobile_needed=data.get("mobile_needed", False),
                mobile_reason=data.get("mobile_reason", ""),
                recommended_stack=data.get("recommended_stack", {}),
                competitors_reference=data.get("competitors_reference", []),
                security_requirements=data.get("security_requirements", []),
                regulatory_notes=data.get("regulatory_notes", ""),
            )

        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"LLM synthesis failed: {e}. Using defaults.")
            return DomainContext(
                domain=domain,
                description=f"Sistema de gestión para {domain}",
                typical_services=[f"Gestión de {domain}", "Administración", "Reportes"],
                typical_users=["Administrador", "Cliente", "Empleado"],
                key_features=["CRUD completo", "Autenticación", "Dashboard", "Reportes"],
                mobile_needed=False,
                mobile_reason="No determinado por falta de datos de investigación",
                recommended_stack={
                    "backend": "FastAPI",
                    "frontend": "Next.js 15",
                    "database": "PostgreSQL",
                },
                security_requirements=["HTTPS", "JWT auth", "Input validation"],
            )

    def _save(self, domain: str, context: DomainContext):
        """Save domain context to disk for reuse."""
        Path(__file__).parent.joinpath("states").mkdir(exist_ok=True)
        out = Path(__file__).parent / "states" / f"research_{domain}.json"
        out.write_text(json.dumps(context.to_dict(), indent=2, ensure_ascii=False))
        logger.info(f"Research saved: {out}")

    def load_cached(self, domain: str) -> Optional[DomainContext]:
        """Load previously researched domain context."""
        path = Path(__file__).parent / "states" / f"research_{domain}.json"
        if path.exists():
            try:
                data = json.loads(path.read_text())
                return DomainContext(**{k: v for k, v in data.items()
                                       if k not in ("raw_research",)})
            except Exception:
                pass
        return None


