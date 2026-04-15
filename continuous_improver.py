"""
continuous_improver.py — Reward signal real (feedback humano)
Composite score: 60% humano + 20% correcciones + 15% docker + 5% tokens
"""
import sys
import json
import argparse
from pathlib import Path
from state_manager import StateManager, _slugify


class ContinuousImprover:
    SCORES_FILE = Path(__file__).parent / "states" / "human_scores.json"

    def __init__(self):
        self.scores = self._load()

    def _load(self) -> dict:
        if self.SCORES_FILE.exists():
            try:
                return json.loads(self.SCORES_FILE.read_text())
            except Exception:
                pass
        return {}

    def _save(self):
        self.SCORES_FILE.parent.mkdir(exist_ok=True)
        self.SCORES_FILE.write_text(json.dumps(self.scores, indent=2))

    def rate(self, project_name: str, human_score: int, corrections: int = 0,
             docker_ok: bool = False) -> dict:
        """
        Rate a project with human feedback.
        human_score: 1-5
        corrections: number of manual corrections needed
        docker_ok: did docker-compose up work?
        """
        slug = _slugify(project_name)
        state = StateManager(project_name)
        audit_score = state.get("audit_score", 50)
        tokens = state.get("tokens_used", 1000)

        # Composite score
        human_pct = (human_score / 5) * 100
        corrections_pct = max(0, 100 - corrections * 20)
        docker_pct = 100 if docker_ok else 0
        token_pct = max(0, 100 - (tokens / 50000) * 100)  # lower tokens = more efficient

        composite = (
            human_pct * 0.60 +
            corrections_pct * 0.20 +
            docker_pct * 0.15 +
            token_pct * 0.05
        )

        record = {
            "project": project_name,
            "slug": slug,
            "human_score": human_score,
            "corrections": corrections,
            "docker_ok": docker_ok,
            "audit_score": audit_score,
            "composite_score": round(composite, 1),
            "tokens_used": tokens,
        }

        self.scores[slug] = record
        self._save()

        print(f"\n📊 Composite score para '{project_name}': {composite:.1f}/100")
        print(f"  Humano:      {human_pct:.0f} (peso 60%)")
        print(f"  Correcciones:{corrections_pct:.0f} (peso 20%)")
        print(f"  Docker:      {docker_pct:.0f} (peso 15%)")
        print(f"  Tokens:      {token_pct:.0f} (peso 5%)")

        return record

    def summary(self):
        """Print summary of all rated projects."""
        if not self.scores:
            print("Sin proyectos calificados aún.")
            return

        print(f"\n{'='*60}")
        print(f"📈 Resumen de calificaciones humanas")
        print(f"{'='*60}")
        for slug, record in self.scores.items():
            print(f"\n  {record['project']}")
            print(f"    Humano: {record['human_score']}/5  "
                  f"Composite: {record['composite_score']}/100  "
                  f"Auditoría: {record['audit_score']}/100")

        scores = [r['composite_score'] for r in self.scores.values()]
        print(f"\n  Promedio composite: {sum(scores)/len(scores):.1f}/100")


def main():
    parser = argparse.ArgumentParser(description="Continuous Improver — Feedback humano")
    parser.add_argument("--rate", nargs="+", metavar=("PROJECT", "SCORE", "CORRECTIONS"),
                        help="Calificar proyecto: --rate 'nombre' 4 1")
    args = parser.parse_args()

    ci = ContinuousImprover()

    if args.rate:
        project = args.rate[0]
        score = int(args.rate[1]) if len(args.rate) > 1 else 3
        corrections = int(args.rate[2]) if len(args.rate) > 2 else 0
        ci.rate(project, score, corrections)
    else:
        ci.summary()


if __name__ == "__main__":
    main()
