# SKILL: FastAPI Backend — Python 3.12
## APLICA CUANDO
Generando archivos Python de backend: main.py, routes/*.py, models.py

## REGLAS
- Siempre usar CORSMiddleware para permitir conexiones del frontend
- Siempre incluir /health endpoint para verificar estado
- Usar Pydantic v2 para validación (BaseModel, Field)
- Configurar logging con timestamps desde el inicio
- Manejar errores con try/except + HTTPException + logger.error
- Usar APIRouter para separar rutas por módulo
- Incluir tags en cada router para documentación automática
- Variables de entorno via os.getenv() NUNCA hardcodear

## PATRÓN CORRECTO - main.py
```python
import os
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI(title="API", version="1.0.0", description="Generado por Agente Autónomo IA")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}
```

## RETRY PATTERN
```python
from tenacity import retry, stop_after_attempt, wait_exponential
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def call_external_api(url: str) -> dict: ...
```

## NUNCA HACER
- Hardcodear API keys o passwords en el código
- Usar print() en lugar de logger
- Crear rutas sin validación de tipos
- Ignorar errores con except: pass
