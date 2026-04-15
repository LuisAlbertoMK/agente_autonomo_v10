"""
karpathy_loop_real.py — Karpathy Loop REAL
LLM propone experimentos NUEVOS basados en historial acumulado
Git commit en cada mejora · Git revert en cada fallo
Corre indefinidamente hasta Ctrl+C
"""
import os
import sys
import json
import time
import logging
import argparse
import subprocess
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(Path(__file__).parent / "logs" / "karpathy_loop.log"),
    ]
)


ARENAS = {
    "prompt": {
        "description": "Optimiza el system prompt del generador de código",
        "target_file": "skills/prompting/prompt-optimizer.md",
        "metric_script": "validators/score_prompt.py",
    },
    "backend": {
        "description": "Optimiza el skill template de FastAPI",
        "target_file": "skills/backend/fastapi.md",
        "metric_script": "validators/score_backend.py",
    },
    "quality": {
        "description": "Optimiza los criterios del auditor",
        "target_file": "skills/auditor/criteria.md",
        "metric_script": "validators/score_quality.py",
    },
}

HISTORY_FILE = Path(__file__).parent / "states" / "karpathy_history.json"


class KarpathyLoopReal:
    def __init__(self, arena: str, model_hint: str = "free", max_experiments: int = -1):
        self.arena = arena
        self.model_hint = model_hint
        self.max_experiments = max_experiments
        self.config = ARENAS[arena]
        self.root = Path(__file__).parent
        self.target = self.root / self.config["target_file"]
        self.history = self._load_history()
        self.best_score = self._get_best_score()

        from platform_manager import PlatformManager
        self.pm = PlatformManager()

    def _load_history(self) -> list:
        if HISTORY_FILE.exists():
            try:
                all_history = json.loads(HISTORY_FILE.read_text())
                return [h for h in all_history if h.get("arena") == self.arena]
            except Exception:
                pass
        return []

    def _save_history(self):
        HISTORY_FILE.parent.mkdir(exist_ok=True)
        # Load all history and replace this arena's entries
        all_history = []
        if HISTORY_FILE.exists():
            try:
                all_history = json.loads(HISTORY_FILE.read_text())
                all_history = [h for h in all_history if h.get("arena") != self.arena]
            except Exception:
                pass
        all_history.extend(self.history)
        HISTORY_FILE.write_text(json.dumps(all_history, indent=2))

    def _get_best_score(self) -> float:
        successful = [h for h in self.history if h.get("improved")]
        return max((h.get("score", 0) for h in successful), default=0.0)

    def _measure_score(self) -> float:
        """Run the metric script and return the score."""
        script = self.root / self.config["metric_script"]
        if not script.exists():
            return self._heuristic_score()

        try:
            result = subprocess.run(
                [sys.executable, str(script)],
                capture_output=True, text=True, timeout=300,
                cwd=str(self.root)
            )
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    if line.strip().replace('.', '').replace('-', '').isdigit():
                        return float(line.strip())
        except Exception as e:
            logger.warning(f"Metric script failed: {e}")

        return self._heuristic_score()

    def _heuristic_score(self) -> float:
        """Heuristic score when no metric script: file quality proxy."""
        if not self.target.exists():
            return 0.0
        content = self.target.read_text()
        score = 0.0
        # Length (more detailed = better, up to a point)
        score += min(len(content) / 200, 30)
        # Has examples
        if "```" in content:
            score += 20
        # Has rules/constraints
        if "##" in content:
            score += 15
        # Has don'ts
        if "NUNCA" in content or "NEVER" in content or "NO " in content:
            score += 10
        # Has concrete examples
        if "Ejemplo" in content or "Example" in content:
            score += 15
        # Checksum stability (same content = same hash, no random changes)
        score += 10
        return min(score, 100.0)

    def _propose_experiment(self) -> Optional[dict]:
        """Ask LLM to propose the next experiment based on history."""
        if not self.target.exists():
            logger.error(f"Target file not found: {self.target}")
            return None

        current_content = self.target.read_text()
        history_text = self._format_history()

        system = """Eres un investigador autónomo de IA. Tu trabajo es mejorar iterativamente un archivo de skill/configuración.

REGLAS ABSOLUTAS:
1. Propón UN solo cambio focalizado por experimento
2. Basa tu propuesta en el historial — no repitas experimentos fallidos
3. Sé específico: qué cambiarás, dónde, por qué
4. El cambio debe ser pequeño pero impactful
5. Responde SOLO en JSON válido, sin texto adicional"""

        user_msg = f"""Arena: {self.arena} — {self.config['description']}

## Estado actual
Score actual (mejor): {self.best_score:.1f}
Experimentos realizados: {len(self.history)}
Exitosos: {sum(1 for h in self.history if h.get('improved'))}

## Historial (últimos 10)
{history_text}

## Contenido actual del archivo: {self.target.name}
{current_content[:3000]}

Propón el siguiente experimento. Responde solo en JSON:
{{
  "hypothesis": "Creo que... porque...",
  "change_description": "Cambiaré X de Y a Z",
  "risk": "low|medium|high",
  "new_content": "el contenido COMPLETO del archivo modificado"
}}"""

        try:
            result = self.pm.call(
                messages=[{"role": "user", "content": user_msg}],
                system=system,
                model_hint=self.model_hint,
                max_tokens=4096,
                temperature=0.7,
            )
            text = result["content"].strip()

            # Extract JSON
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()

            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse error: {e}")
            return None
        except Exception as e:
            logger.warning(f"LLM call failed: {e}")
            return None

    def _format_history(self) -> str:
        recent = self.history[-10:]
        if not recent:
            return "(sin experimentos previos)"
        lines = []
        for h in recent:
            icon = "✅" if h.get("improved") else "❌"
            delta = h.get("delta", 0)
            lines.append(
                f"{icon} Exp {h.get('n', '?')}: {h.get('hypothesis', '')[:80]} "
                f"→ delta={delta:+.1f} | {h.get('note', '')[:60]}"
            )
        return "\n".join(lines)

    def _git_commit(self, message: str) -> bool:
        try:
            subprocess.run(["git", "add", str(self.target)], cwd=str(self.root),
                         capture_output=True, check=True)
            subprocess.run(["git", "commit", "-m", f"karpathy: {message}"],
                         cwd=str(self.root), capture_output=True, check=True)
            return True
        except subprocess.CalledProcessError:
            return False

    def _git_revert(self) -> bool:
        try:
            subprocess.run(["git", "checkout", str(self.target)],
                         cwd=str(self.root), capture_output=True, check=True)
            return True
        except subprocess.CalledProcessError:
            # Manual revert
            return False

    def run_experiment(self, exp_number: int) -> dict:
        """Run one experiment. Returns result dict."""
        logger.info(f"\n{'='*60}")
        logger.info(f"🔬 Experimento #{exp_number} — Arena: {self.arena}")

        # Measure baseline
        score_before = self._measure_score()
        original_content = self.target.read_text() if self.target.exists() else ""

        # Propose experiment
        proposal = self._propose_experiment()
        if not proposal:
            return {"n": exp_number, "error": "proposal_failed", "improved": False}

        logger.info(f"💡 Hipótesis: {proposal.get('hypothesis', '')[:100]}")

        # Apply change
        new_content = proposal.get("new_content", "")
        if not new_content:
            logger.warning("Proposal has no new_content, skipping")
            return {"n": exp_number, "error": "no_content", "improved": False}

        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.target.write_text(new_content)

        # Measure after
        score_after = self._measure_score()
        delta = score_after - score_before
        improved = delta >= 0.5  # Minimum meaningful improvement

        if improved:
            logger.info(f"✅ MEJORA: {score_before:.1f} → {score_after:.1f} (+{delta:.1f})")
            self._git_commit(
                f"+{delta:.1f} exp#{exp_number}: {proposal.get('change_description', '')[:60]}"
            )
            self.best_score = max(self.best_score, score_after)
            note = "adopted"
        else:
            logger.info(f"❌ SIN MEJORA: {score_before:.1f} → {score_after:.1f} ({delta:+.1f})")
            # Revert
            self.target.write_text(original_content)
            self._git_revert()
            note = f"reverted — delta {delta:+.1f}"

        result = {
            "n": exp_number,
            "arena": self.arena,
            "hypothesis": proposal.get("hypothesis", ""),
            "change_description": proposal.get("change_description", ""),
            "score_before": score_before,
            "score_after": score_after,
            "delta": delta,
            "improved": improved,
            "note": note,
            "timestamp": datetime.now().isoformat(),
        }

        self.history.append(result)
        self._save_history()
        return result

    def run(self):
        """Run the loop indefinitely (or up to max_experiments)."""
        if not self.pm.has_any_provider():
            logger.error("❌ No providers available. Configure at least one API key in .env")
            return

        logger.info(f"\n🚀 KARPATHY LOOP REAL")
        logger.info(f"Arena: {self.arena} — {self.config['description']}")
        logger.info(f"Target: {self.target.name}")
        logger.info(f"Model: {self.model_hint}")
        logger.info(f"Max experiments: {'∞' if self.max_experiments < 0 else self.max_experiments}")
        logger.info(f"Historial previo: {len(self.history)} experimentos")
        logger.info("Ctrl+C para detener\n")

        exp_n = len(self.history) + 1
        try:
            while True:
                if self.max_experiments > 0 and (exp_n - 1) >= self.max_experiments:
                    logger.info(f"✅ Max experiments ({self.max_experiments}) reached")
                    break

                self.run_experiment(exp_n)
                exp_n += 1

                # Pause between experiments
                time.sleep(2)

        except KeyboardInterrupt:
            logger.info("\n⏹️  Loop detenido por usuario")

        successful = [h for h in self.history if h.get("improved")]
        logger.info(f"\n📊 RESUMEN:")
        logger.info(f"  Total experimentos: {len(self.history)}")
        logger.info(f"  Exitosos: {len(successful)}")
        logger.info(f"  Tasa de éxito: {len(successful)/max(len(self.history),1)*100:.1f}%")
        logger.info(f"  Mejor score: {self.best_score:.1f}")

    def chat_ollama(self):
        """Interactive Ollama chat mode."""
        print("\n🤖 Chat Ollama — escribe 'exit' para salir")
        from platform_manager import PlatformManager
        pm = PlatformManager()

        messages = []
        while True:
            try:
                user_input = input("\nTú: ").strip()
            except (KeyboardInterrupt, EOFError):
                break

            if user_input.lower() in ("exit", "quit", "salir"):
                break
            if not user_input:
                continue

            messages.append({"role": "user", "content": user_input})
            try:
                result = pm.call(messages, model_hint="free", max_tokens=1024)
                response = result["content"]
                print(f"\nOllama: {response}")
                messages.append({"role": "assistant", "content": response})
            except Exception as e:
                print(f"Error: {e}")


def main():
    Path(__file__).parent.joinpath("logs").mkdir(exist_ok=True)

    parser = argparse.ArgumentParser(description="Karpathy Loop Real")
    parser.add_argument("--arena", choices=list(ARENAS.keys()), default="prompt",
                        help="Arena de optimización")
    parser.add_argument("--max", type=int, default=-1,
                        help="Máximo de experimentos (-1 = indefinido)")
    parser.add_argument("--overnight", action="store_true",
                        help="Corre indefinidamente (alias de --max -1)")
    parser.add_argument("--model", default="free",
                        choices=["free", "quality", "fast", "groq", "ollama", "anthropic"],
                        help="Modelo a usar")
    parser.add_argument("--list-arenas", action="store_true")
    parser.add_argument("--list-ollama", action="store_true")
    parser.add_argument("--chat", action="store_true", help="Chat interactivo Ollama")
    args = parser.parse_args()

    if args.list_arenas:
        print("\n📋 Arenas disponibles:")
        for k, v in ARENAS.items():
            print(f"  {k}: {v['description']}")
        return

    if args.list_ollama:
        from platform_manager import PlatformManager
        pm = PlatformManager()
        if pm._is_ollama_running():
            import urllib.request
            url = os.getenv("OLLAMA_URL", "http://localhost:11434")
            try:
                with urllib.request.urlopen(f"{url}/api/tags", timeout=5) as r:
                    data = json.loads(r.read())
                    models = [m["name"] for m in data.get("models", [])]
                    print("\n🤖 Modelos Ollama disponibles:")
                    for m in models:
                        print(f"  {m}")
            except Exception as e:
                print(f"Error listando modelos: {e}")
        else:
            print("❌ Ollama no está corriendo. Ejecuta: ollama serve")
        return

    if args.chat:
        loop = KarpathyLoopReal(args.arena, args.model)
        loop.chat_ollama()
        return

    max_exp = -1 if args.overnight else args.max
    loop = KarpathyLoopReal(args.arena, args.model, max_exp)
    loop.run()


if __name__ == "__main__":
    main()
