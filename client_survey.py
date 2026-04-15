"""
client_survey.py — Genera encuesta para cliente y analiza respuestas
"""
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

SURVEYS_DIR = Path(__file__).parent / "outputs" / "surveys"


def generate_survey(project_description: str) -> str:
    """Generate a client survey for the given project."""
    SURVEYS_DIR.mkdir(parents=True, exist_ok=True)
    slug = project_description.lower().replace(" ", "_")[:30]
    output_path = SURVEYS_DIR / f"{slug}_encuesta.md"

    content = f"""# Encuesta de Requerimientos — {project_description}

> Por favor completa esta encuesta y devuélvela al desarrollador.
> Fecha: {datetime.now().strftime('%Y-%m-%d')}

---

## 1. Información general

**Nombre del negocio:**  
_(escribe tu respuesta aquí)_

**¿Cuál es el problema principal que quieres resolver?**  
_(escribe tu respuesta aquí)_

**¿Cuántos usuarios usarán el sistema?**  
- [ ] Solo yo (1 usuario)
- [ ] Pequeño equipo (2-10 usuarios)
- [ ] Empresa mediana (10-100 usuarios)
- [ ] Público general (+100 usuarios)

---

## 2. Funcionalidades

**¿Cuáles son las 3 cosas más importantes que debe hacer el sistema?**  
1. _(escribe aquí)_
2. _(escribe aquí)_
3. _(escribe aquí)_

**¿Necesita aceptar pagos?**  
- [ ] Sí — ¿cómo? (tarjeta, transferencia, efectivo): ___
- [ ] No por ahora

**¿Necesita manejo de inventario o productos?**  
- [ ] Sí — ¿qué tipo de productos?: ___
- [ ] No

**¿Necesita agenda/citas/reservas?**  
- [ ] Sí
- [ ] No

**¿Necesita reportes o estadísticas?**  
- [ ] Sí — ¿qué datos necesitas ver?: ___
- [ ] No

---

## 3. Técnico

**¿Tienes un sitio web o sistema actualmente?**  
- [ ] Sí — URL: ___
- [ ] No

**¿Desde qué dispositivos lo usarán?**  
- [ ] Solo computadora
- [ ] Solo celular
- [ ] Ambos

**¿Necesitas integraciones con servicios externos?**  
(WhatsApp, email, redes sociales, facturación electrónica, etc.)  
_(escribe aquí)_

---

## 4. Prioridades y plazos

**¿Qué es más importante para ti?**  
- [ ] Que esté listo rápido
- [ ] Que sea muy completo
- [ ] Que sea económico

**¿Para cuándo necesitas el sistema?**  
_(fecha o 'sin urgencia')_

**¿Tienes un presupuesto estimado?**  
- [ ] Menos de $500 USD
- [ ] $500 - $2,000 USD
- [ ] $2,000 - $5,000 USD
- [ ] Más de $5,000 USD
- [ ] Por definir

---

## 5. Comentarios adicionales

_(Cualquier otra información que consideres importante)_

---
*Encuesta generada por Agente Autónomo IA v3.0*
"""

    output_path.write_text(content)
    print(f"✅ Encuesta generada: {output_path}")
    print(f"   Envíala al cliente y cuando la devuelva llena:")
    print(f"   python client_survey.py --analyze {output_path}")
    return str(output_path)


def analyze_survey(survey_path: str) -> str:
    """Analyze a completed survey and generate requirements."""
    survey_file = Path(survey_path)
    if not survey_file.exists():
        print(f"❌ Archivo no encontrado: {survey_path}")
        sys.exit(1)

    content = survey_file.read_text()
    output_path = survey_file.parent / survey_file.name.replace("_encuesta", "_analisis")

    # Simple analysis without LLM (works offline)
    checked = [line for line in content.splitlines() if line.startswith("- [x]") or line.startswith("- [X]")]

    analysis = f"""# Análisis de Encuesta
> Generado: {datetime.now().strftime('%Y-%m-%d %H:%M')}  
> Fuente: {survey_file.name}

---

## Resumen ejecutivo

Basado en las respuestas del cliente, se identificaron los siguientes requerimientos.

## Requerimientos funcionales detectados

{chr(10).join(f"- {c[6:].strip()}" for c in checked) if checked else "- (analizar manualmente las respuestas del cliente)"}

## Siguiente paso

1. Revisar la encuesta completa y ajustar los requerimientos
2. Ejecutar el agente: `python agent_runner.py "descripción del proyecto"`
3. El agente determinará el stack óptimo y generará el proyecto

---
*Análisis generado por Agente Autónomo IA v3.0*
"""

    output_path.write_text(analysis)
    print(f"✅ Análisis guardado: {output_path}")
    return str(output_path)


def main():
    parser = argparse.ArgumentParser(description="Client Survey Tool")
    parser.add_argument("--generate", type=str, help="Descripción del proyecto")
    parser.add_argument("--analyze", type=str, help="Ruta de encuesta completada")
    args = parser.parse_args()

    if args.generate:
        generate_survey(args.generate)
    elif args.analyze:
        analyze_survey(args.analyze)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
