"""
memory_manager.py — Gestor completo de la base de errores y soluciones
Consultar · Exportar (JSON/MD/CSV) · Importar · Buscar · Estadísticas
"""
import os
import csv
import json
import time
import argparse
import logging
from pathlib import Path
from memory import AgentMemory

logger = logging.getLogger(__name__)


class MemoryManager:
    def __init__(self):
        self.mem = AgentMemory()

    # ─── Query ────────────────────────────────────────────────────────────────

    def search(self, query: str, kind: str = None, limit: int = 10) -> list:
        return self.mem.search(query, kind=kind, limit=limit)

    def get_all(self, kind: str = None, limit: int = 500) -> list:
        return self.mem.all(kind=kind, limit=limit)

    def stats(self) -> dict:
        s = self.mem.stats()
        all_entries = self.mem.all(limit=1000)
        kinds = {}
        for e in all_entries:
            k = e.get("kind", "unknown")
            kinds[k] = kinds.get(k, 0) + 1
        s["by_kind_detail"] = kinds
        s["most_used"] = sorted(all_entries, key=lambda x: x.get("used", 0), reverse=True)[:5]
        return s

    # ─── Export ───────────────────────────────────────────────────────────────

    def export_json(self, output_path: str = None, kind: str = None) -> str:
        entries = self.get_all(kind=kind)
        if not output_path:
            output_path = f"exports/memory_export_{int(time.time())}.json"
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(
            json.dumps(entries, indent=2, ensure_ascii=False)
        )
        print(f"✅ Exportado: {output_path} ({len(entries)} entradas)")
        return output_path

    def export_markdown(self, output_path: str = None, kind: str = None) -> str:
        entries = self.get_all(kind=kind)
        if not output_path:
            output_path = f"exports/memory_export_{int(time.time())}.md"
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        lines = [
            f"# Base de Errores y Soluciones — Agente Autónomo IA v5",
            f"Exportado: {time.strftime('%Y-%m-%d %H:%M')} · {len(entries)} entradas\n",
            "---\n",
        ]

        # Group by kind
        by_kind: dict = {}
        for e in entries:
            k = e.get("kind", "unknown")
            by_kind.setdefault(k, []).append(e)

        kind_icons = {
            "error": "❌", "pattern": "🔧", "skill_tip": "💡",
            "warning": "⚠️", "solution": "✅", "architectural_decision": "🏗️"
        }

        for k, items in sorted(by_kind.items()):
            icon = kind_icons.get(k, "📌")
            lines.append(f"## {icon} {k.upper()} ({len(items)} entradas)\n")
            for item in items:
                tags = json.loads(item.get("tags", "[]")) if isinstance(item.get("tags"), str) else item.get("tags", [])
                tags_str = " · ".join(f"`{t}`" for t in tags) if tags else ""
                lines.append(f"### {item['title']}")
                if tags_str:
                    lines.append(f"Tags: {tags_str}")
                lines.append(f"\n{item['content']}\n")

        Path(output_path).write_text("\n".join(lines), encoding="utf-8")
        print(f"✅ Exportado: {output_path} ({len(entries)} entradas)")
        return output_path

    def export_csv(self, output_path: str = None, kind: str = None) -> str:
        entries = self.get_all(kind=kind)
        if not output_path:
            output_path = f"exports/memory_export_{int(time.time())}.csv"
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f, fieldnames=["id", "kind", "title", "content", "tags", "score", "used", "created"]
            )
            writer.writeheader()
            for e in entries:
                row = {k: e.get(k, "") for k in ["id", "kind", "title", "content", "tags", "score", "used", "created"]}
                writer.writerow(row)

        print(f"✅ CSV exportado: {output_path} ({len(entries)} filas)")
        return output_path

    # ─── Import ───────────────────────────────────────────────────────────────

    def import_json(self, input_path: str, skip_duplicates: bool = True) -> dict:
        path = Path(input_path)
        if not path.exists():
            return {"error": f"Archivo no encontrado: {input_path}"}

        try:
            entries = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            return {"error": f"JSON inválido: {e}"}

        imported = 0
        skipped = 0
        existing_titles = {e["title"] for e in self.get_all()}

        for entry in entries:
            if not entry.get("title") or not entry.get("content"):
                skipped += 1
                continue
            if skip_duplicates and entry["title"] in existing_titles:
                skipped += 1
                continue

            tags = entry.get("tags", [])
            if isinstance(tags, str):
                try:
                    tags = json.loads(tags)
                except Exception:
                    tags = []

            self.mem.remember(
                kind=entry.get("kind", "error"),
                title=entry["title"],
                content=entry["content"],
                tags=tags,
                score=entry.get("score", 0.0),
            )
            imported += 1

        result = {"imported": imported, "skipped": skipped, "total": len(entries)}
        print(f"✅ Importados: {imported} · Saltados: {skipped} de {len(entries)}")
        return result

    def import_markdown(self, input_path: str) -> dict:
        """Import errors from a markdown file with ## headers as titles."""
        path = Path(input_path)
        if not path.exists():
            return {"error": f"Archivo no encontrado: {input_path}"}

        content = path.read_text(encoding="utf-8")
        entries = []
        current_title = None
        current_content = []
        current_kind = "error"

        for line in content.splitlines():
            if line.startswith("## "):
                if current_title and current_content:
                    entries.append({
                        "title": current_title,
                        "content": "\n".join(current_content).strip(),
                        "kind": current_kind,
                    })
                current_title = line[3:].strip()
                current_content = []
            elif line.startswith("# "):
                # Section header — determines kind
                header = line[2:].lower()
                if "error" in header:
                    current_kind = "error"
                elif "pattern" in header or "patrón" in header:
                    current_kind = "pattern"
                elif "tip" in header or "consejo" in header:
                    current_kind = "skill_tip"
                elif "solución" in header or "solution" in header:
                    current_kind = "solution"
            elif current_title:
                current_content.append(line)

        if current_title and current_content:
            entries.append({
                "title": current_title,
                "content": "\n".join(current_content).strip(),
                "kind": current_kind,
            })

        imported = 0
        for e in entries:
            if e["title"] and e["content"]:
                self.mem.remember(e["kind"], e["title"], e["content"])
                imported += 1

        print(f"✅ Importados desde MD: {imported} entradas")
        return {"imported": imported, "total": len(entries)}

    # ─── Add / Delete ─────────────────────────────────────────────────────────

    def add(self, kind: str, title: str, content: str,
            tags: list = None) -> int:
        mem_id = self.mem.remember(kind, title, content, tags or [])
        print(f"✅ Guardado en memoria (id={mem_id}): {title[:60]}")
        return mem_id

    def delete(self, memory_id: int) -> bool:
        """Delete a memory entry by ID."""
        import sqlite3
        try:
            conn = sqlite3.connect(str(self.mem.DB_PATH))
            conn.execute("DELETE FROM memories WHERE id=?", (memory_id,))
            conn.commit()
            conn.close()
            print(f"✅ Eliminado id={memory_id}")
            return True
        except Exception as e:
            print(f"❌ Error eliminando: {e}")
            return False

    # ─── Print ────────────────────────────────────────────────────────────────

    def print_stats(self):
        s = self.stats()
        print(f"\n📊 Base de errores y soluciones")
        print(f"  Total entradas: {s['total']}")
        print(f"\n  Por tipo:")
        for k, n in s.get("by_kind", {}).items():
            print(f"    {k:<20} {n}")
        print(f"\n  Más consultadas:")
        for e in s.get("most_used", [])[:5]:
            print(f"    [{e.get('used', 0)}x] {e['title'][:60]}")

    def print_list(self, kind: str = None, limit: int = 30):
        entries = self.get_all(kind=kind, limit=limit)
        kind_filter = f" ({kind})" if kind else ""
        print(f"\n📚 Memorias{kind_filter} — {len(entries)} entradas\n")
        for e in entries:
            tags = json.loads(e.get("tags", "[]")) if isinstance(e.get("tags"), str) else e.get("tags", [])
            print(f"  [{e['id']}] {e['kind']:<12} {e['title'][:55]}")
            if tags:
                print(f"       Tags: {', '.join(tags[:4])}")
        print()


def main():
    parser = argparse.ArgumentParser(description="Memory Manager — Base de errores y soluciones")
    sub = parser.add_subparsers(dest="cmd")

    # search
    s_search = sub.add_parser("search", help="Buscar en la base")
    s_search.add_argument("query")
    s_search.add_argument("--kind", default=None)
    s_search.add_argument("--limit", type=int, default=10)

    # export
    s_export = sub.add_parser("export", help="Exportar base")
    s_export.add_argument("--format", choices=["json", "md", "csv"], default="md")
    s_export.add_argument("--output", default=None)
    s_export.add_argument("--kind", default=None)

    # import
    s_import = sub.add_parser("import", help="Importar errores")
    s_import.add_argument("file")
    s_import.add_argument("--format", choices=["json", "md"], default="json")
    s_import.add_argument("--no-skip-duplicates", action="store_true")

    # add
    s_add = sub.add_parser("add", help="Agregar error/solución")
    s_add.add_argument("--kind", default="error", choices=["error", "pattern", "skill_tip", "solution", "warning"])
    s_add.add_argument("--title", required=True)
    s_add.add_argument("--content", required=True)
    s_add.add_argument("--tags", default="")

    # delete
    s_del = sub.add_parser("delete", help="Eliminar entrada por ID")
    s_del.add_argument("id", type=int)

    # stats
    sub.add_parser("stats", help="Ver estadísticas")

    # list
    s_list = sub.add_parser("list", help="Listar entradas")
    s_list.add_argument("--kind", default=None)
    s_list.add_argument("--limit", type=int, default=30)

    args = parser.parse_args()
    mm = MemoryManager()

    if args.cmd == "search":
        results = mm.search(args.query, kind=args.kind, limit=args.limit)
        for r in results:
            print(f"\n[{r['id']}] {r['kind']} — {r['title']}")
            print(f"  {r['content'][:200]}")
    elif args.cmd == "export":
        if args.format == "json":
            mm.export_json(args.output, args.kind)
        elif args.format == "md":
            mm.export_markdown(args.output, args.kind)
        elif args.format == "csv":
            mm.export_csv(args.output, args.kind)
    elif args.cmd == "import":
        skip = not args.no_skip_duplicates
        if args.format == "json":
            mm.import_json(args.file, skip)
        else:
            mm.import_markdown(args.file)
    elif args.cmd == "add":
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        mm.add(args.kind, args.title, args.content, tags)
    elif args.cmd == "delete":
        mm.delete(args.id)
    elif args.cmd == "stats":
        mm.print_stats()
    elif args.cmd == "list":
        mm.print_list(args.kind, args.limit)
    else:
        mm.print_stats()
        parser.print_help()


if __name__ == "__main__":
    main()
