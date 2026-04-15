# SKILL: Criterios de Auditoría — 10 Criterios (0-100)

| # | Criterio | Peso | Indicadores clave |
|---|---|---|---|
| C1 | Estructura del proyecto | 10% | main.py, requirements.txt, directorios separados |
| C2 | Gestión de dependencias | 10% | versiones fijas con ==, requirements.txt presente |
| C3 | Variables de entorno | 10% | .env.example, .gitignore con .env, os.getenv() |
| C4 | Manejo de errores | 12% | try/except, retry con tenacity, timeouts definidos |
| C5 | Logging estructurado | 8% | import logging, niveles INFO/ERROR/WARNING, formato |
| C6 | Patrones agente IA | 20% | historial, system prompt, context window, tools |
| C7 | Seguridad | 15% | sin secrets hardcodeados, .gitignore, HTTPS |
| C8 | Tipado y calidad | 8% | type hints, docstrings, funciones <50 líneas |
| C9 | Testing | 7% | tests/, funciones test_, mocks |
| C10 | Documentación | 10% | README.md sustancial, .env.example |

## Score mínimo para producción: 60/100
## Score de alta calidad: 80/100
## Auto-fix disponible para: C2, C3, C4, C5, C6, C7, C8, C9, C10
