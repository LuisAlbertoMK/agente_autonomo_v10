# SKILL: Karpathy Loop — Optimización Autónoma
## Las 3 leyes del Karpathy Loop
1. UN solo archivo modificable por experimento
2. UNA sola métrica objetiva y numérica
3. Presupuesto de tiempo FIJO por experimento

## Aplicación al sistema
- Arena "prompt": optimiza skills/prompting/prompt-optimizer.md
- Arena "backend": optimiza skills/backend/fastapi.md  
- Arena "quality": optimiza skills/auditor/criteria.md

## Métricas válidas
- quality_score (0-100): score del project_auditor
- tokens_efficiency: tokens usados / archivos generados
- error_rate: errores en feedback_loop / total archivos

## Regla crítica
Un experimento = UN cambio. Si cambian 3 cosas y mejora, no sabes por qué.
Documenta siempre: hipótesis → cambio → resultado → conclusión.
