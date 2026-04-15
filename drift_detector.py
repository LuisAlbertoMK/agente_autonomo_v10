"""
drift_detector.py — Detecta drift semántico entre brief original y proyecto generado
Compara lo que el cliente pidió (fase -2) vs lo que se construyó (fase 5).
Si la similitud baja del umbral → alerta antes del veredicto final.
Previene proyectos que "pasan los tests" pero no hacen lo que se pidió.
"""
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Umbral mínimo de similitud brief↔proyecto (0-1)
DRIFT_THRESHOLD = 0.55


@dataclass
class DriftReport:
    project_slug: str
    brief_summary: str
    project_summary: str
    similarity: float           # 0-1, mayor = más alineado
    drift_detected: bool        # True si similarity < DRIFT_THRESHOLD
    missing_features: list[str] = field(default_factory=list)
    unexpected_features: list[str] = field(default_factory=list)
    recommendation: str = ""
    method_used: str = ""       # "semantic" | "keyword" | "fallback"


class DriftDetector:
    """
    Compara el brief de la fase -2 con el proyecto generado.
    Usa embeddings semánticos si están disponibles, keywords como fallback.
    """

    def __init__(self):
        self._model = None
        self._model_available = False
        self._try_load_model()

    def _try_load_model(self):
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer("all-MiniLM-L6-v2")
            self._model_available = True
        except Exception:
            logger.debug("[DRIFT] sentence-transformers no disponible — usando keyword fallback")

    # ── API principal ──────────────────────────────────────────────────────

    def check(
        self,
        brief: dict,
        project_dir: Path,
        project_slug: str = "",
    ) -> DriftReport:
        """
        Compara el brief (dict de prompt_optimizer) con el proyecto generado.
        Llamar desde agent_runner en fase 5, antes del veredicto final.
        """
        brief_text = self._extract_brief_text(brief)
        project_text = self._extract_project_text(project_dir)

        if not brief_text or not project_text:
            return DriftReport(
                project_slug=project_slug,
                brief_summary="(vacío)",
                project_summary="(vacío)",
                similarity=1.0,
                drift_detected=False,
                recommendation="No hay suficiente información para detectar drift.",
                method_used="fallback",
            )

        if self._model_available:
            similarity = self._semantic_similarity(brief_text, project_text)
            method = "semantic"
        else:
            similarity = self._keyword_similarity(brief_text, project_text)
            method = "keyword"

        missing = self._find_missing_features(brief, project_dir)
        unexpected = self._find_unexpected_scope(brief, project_dir)
        drift_detected = similarity < DRIFT_THRESHOLD

        recommendation = ""
        if drift_detected:
            recommendation = (
                f"⚠️ Drift detectado (similitud: {similarity:.2f} < {DRIFT_THRESHOLD}). "
                f"El proyecto generado puede no cumplir el brief original. "
                f"Revisar manualmente antes de entregar al cliente."
            )
            if missing:
                recommendation += f"\nFeatures faltantes: {', '.join(missing[:5])}"
            logger.warning(f"[DRIFT] {project_slug}: {recommendation}")
        else:
            recommendation = f"✅ Proyecto alineado con el brief (similitud: {similarity:.2f})"

        return DriftReport(
            project_slug=project_slug,
            brief_summary=brief_text[:300],
            project_summary=project_text[:300],
            similarity=round(similarity, 3),
            drift_detected=drift_detected,
            missing_features=missing,
            unexpected_features=unexpected,
            recommendation=recommendation,
            method_used=method,
        )

    # ── Extracción de texto ────────────────────────────────────────────────

    def _extract_brief_text(self, brief: dict) -> str:
        """Consolida el brief en texto comparable."""
        if not brief:
            return ""
        parts = []
        if brief.get("optimized_task"):
            parts.append(brief["optimized_task"])
        if brief.get("business_description"):
            parts.append(brief["business_description"])
        for key in ("explicit_features", "implicit_features"):
            features = brief.get(key, [])
            if isinstance(features, list):
                parts.extend(features[:10])
        return " ".join(str(p) for p in parts if p)

    def _extract_project_text(self, project_dir: Path) -> str:
        """
        Extrae texto representativo del proyecto generado:
        README, nombres de archivos, comentarios de módulos.
        """
        parts = []

        # README
        for readme in ["README.md", "readme.md", "DOCS.md"]:
            readme_path = project_dir / readme
            if readme_path.exists():
                parts.append(readme_path.read_text(errors="replace")[:2000])
                break

        # Docstrings de archivos principales (primeras 3 líneas de cada .py)
        py_files = sorted(project_dir.rglob("*.py"))[:15]
        for f in py_files:
            try:
                lines = f.read_text(errors="replace").splitlines()[:5]
                parts.append(f.stem + " " + " ".join(lines))
            except Exception:
                pass

        # Nombres de rutas en FastAPI (fuerte indicador de qué hace el proyecto)
        for f in project_dir.rglob("*.py"):
            try:
                content = f.read_text(errors="replace")
                routes = re.findall(r'@(?:app|router)\.\w+\(["\']([^"\']+)["\']', content)
                parts.extend(routes[:10])
            except Exception:
                pass

        return " ".join(parts)[:4000]

    # ── Similitud ──────────────────────────────────────────────────────────

    def _semantic_similarity(self, text_a: str, text_b: str) -> float:
        try:
            import numpy as np
            embs = self._model.encode([text_a, text_b], normalize_embeddings=True)
            return float(np.dot(embs[0], embs[1]))
        except Exception as e:
            logger.debug(f"[DRIFT] Semantic similarity falló: {e}")
            return self._keyword_similarity(text_a, text_b)

    def _keyword_similarity(self, text_a: str, text_b: str) -> float:
        """Jaccard de bigramas. Fallback sin dependencias externas."""
        def bigrams(text: str) -> set:
            words = re.findall(r'\b\w{3,}\b', text.lower())
            return {f"{words[i]} {words[i+1]}" for i in range(len(words) - 1)}

        ba, bb = bigrams(text_a), bigrams(text_b)
        if not ba or not bb:
            return 1.0
        intersection = len(ba & bb)
        union = len(ba | bb)
        return intersection / union if union > 0 else 0.0

    # ── Análisis de features ───────────────────────────────────────────────

    def _find_missing_features(self, brief: dict, project_dir: Path) -> list[str]:
        """Features del brief que no aparecen en el proyecto."""
        features = (
            brief.get("explicit_features", []) +
            brief.get("implicit_features", [])
        )
        if not features:
            return []

        project_text = self._extract_project_text(project_dir).lower()
        missing = []
        for feature in features:
            # Verificar si alguna palabra clave del feature aparece en el proyecto
            keywords = re.findall(r'\b\w{4,}\b', feature.lower())
            if keywords and not any(kw in project_text for kw in keywords[:3]):
                missing.append(feature)

        return missing[:8]

    def _find_unexpected_scope(self, brief: dict, project_dir: Path) -> list[str]:
        """Detecta módulos generados que no corresponden al brief (scope creep)."""
        domain = (brief.get("business_description", "") +
                  brief.get("optimized_task", "")).lower()

        unexpected = []
        for f in project_dir.rglob("*.py"):
            stem = f.stem.lower()
            # Módulos que sugieren funcionalidad no pedida
            suspicious = [
                ("payment", ["pago", "cobro", "factura", "billing"]),
                ("blockchain", ["blockchain", "crypto", "nft", "web3"]),
                ("ml_model", ["machine learning", "predicción", "modelo"]),
                ("social", ["social", "red social", "followers", "likes"]),
            ]
            for module_pattern, domain_keywords in suspicious:
                if module_pattern in stem:
                    if not any(kw in domain for kw in domain_keywords):
                        unexpected.append(f"{f.name} (posible scope creep)")
                        break

        return unexpected[:5]


# Instancia global
_detector = DriftDetector()


def check_drift(brief: dict, project_dir: Path, project_slug: str = "") -> DriftReport:
    """Shorthand para verificar drift en el pipeline."""
    return _detector.check(brief, project_dir, project_slug)
