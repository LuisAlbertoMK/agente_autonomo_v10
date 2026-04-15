"""
validators/scan_project.py — Scanner de calidad de proyectos
Puede usarse como métrica para el Karpathy Loop
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def scan(project_path: str) -> dict:
    from project_auditor import ProjectAuditor
    auditor = ProjectAuditor(Path(project_path))
    return auditor.audit()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default="outputs")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    target = Path(args.path)
    if not target.exists():
        print(f"Path not found: {target}")
        sys.exit(1)

    result = scan(str(target))

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"\n📊 Score: {result['total_score']}/100 — {result['status']}")
        for c in result['criteria']:
            icon = "✅" if c['status'] == 'CUMPLE' else ("⚠️" if c['status'] == 'PARCIAL' else "❌")
            print(f"  {icon} {c['id']} {c['name']}: {c['score']}/100")

    # Output METRIC: for Karpathy Loop
    print(f"METRIC:{result['total_score']}")
