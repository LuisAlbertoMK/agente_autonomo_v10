# program.md — Agente Autónomo IA v10
> Archivo de instrucciones para el Karpathy Loop overnight

## Objetivo
Mejorar el score promedio del project_auditor de 82 a 90+ en proyectos generados.

## Restricciones (3 leyes de Karpathy)
- **Un solo archivo modificable por experimento:** `prompt_optimizer.py`
- **Una sola métrica:** score del `project_auditor` (0-100)
- **Presupuesto de tiempo fijo:** 5 minutos por experimento (timeout=300s)

## Criterio de éxito
Score >= 90 en 3 proyectos consecutivos distintos de dominio diferente.

## Presupuesto sugerido
100 experimentos ≈ 8 horas overnight con modelo free (Groq/Gemini).

## Dominios de prueba recomendados
1. veterinaria (dominio médico)
2. restaurante (dominio gastronomía)
3. ecommerce (dominio retail)
4. ciber (dominio control/tiempo)
5. gimnasio (dominio membresías)

## Uso
```bash
python karpathy_loop_real.py --arena prompt --overnight --model free
```

## Notas para el agente
- Si el score no mejora en 10 intentos consecutivos → cambiar estrategia de prompt
- Los cambios que no mejoran se descartan automáticamente
- Al despertar: revisar top 5 experimentos exitosos en dashboard > Karpathy
