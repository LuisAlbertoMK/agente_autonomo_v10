# SKILL: Project Seeds — Plantillas base por tipo de proyecto
## APLICA CUANDO
Generando la estructura inicial de un proyecto nuevo (fase 3: generación)

## PROPÓSITO
Inyectar configuraciones base probadas para cada tipo de proyecto,
evitando errores recurrentes y asegurando calidad desde el primer archivo.

## SEED: SaaS / Plataforma
```
Archivos obligatorios:
- .env.example (todas las vars documentadas)
- docker-compose.yml (postgres + redis + backend + frontend)
- backend/main.py (FastAPI + CORS + /health + logging)
- backend/auth.py (JWT con refresh tokens, bcrypt)
- backend/models.py (User, Tenant con UUID PKs, timestamps)
- frontend/src/app/layout.tsx (Next.js App Router + metadata)
- schema.sql (migrations con RLS, índices, triggers updated_at)
- README.md (setup, env vars, deploy instructions)

Patrones requeridos:
- Multi-tenant desde el inicio (tenant_id en todas las tablas)
- Rate limiting en API (30 req/min por defecto)
- Logging estructurado JSON en producción
- Health checks en todos los servicios
```

## SEED: E-commerce / Tienda
```
Archivos obligatorios:
- .env.example
- docker-compose.yml
- backend/main.py (FastAPI + CORS + /health)
- backend/products.py (CRUD productos con paginación)
- backend/cart.py (carrito con sesión)
- backend/payments.py (MercadoPago/Stripe webhook pattern)
- frontend/src/app/page.tsx (catálogo responsive)
- frontend/src/app/cart/page.tsx
- schema.sql (products, orders, order_items, payments)
- README.md

Patrones requeridos:
- Webhook de pagos idempotente (verificar signature + deduplicar)
- Stock con transacciones (SELECT FOR UPDATE)
- Imágenes optimizadas (next/image o CDN)
- SEO meta tags en productos
```

## SEED: Landing Page / Marketing
```
Archivos obligatorios:
- index.html o frontend/src/app/page.tsx
- styles.css o Tailwind config
- README.md

Patrones requeridos:
- Mobile-first responsive design
- Lighthouse score > 90 (lazy load, compressed assets)
- CTA visible above the fold
- Formulario de contacto con validación
- Meta tags Open Graph + Twitter Cards
```

## SEED: API / Microservicio
```
Archivos obligatorios:
- main.py (FastAPI + versioned routes /api/v1/)
- models.py (Pydantic v2 schemas)
- database.py (async SQLAlchemy o conexión directa)
- Dockerfile (multi-stage, non-root user)
- docker-compose.yml
- tests/test_api.py
- .env.example
- README.md

Patrones requeridos:
- OpenAPI docs automáticos (/docs)
- Paginación cursor-based para listados
- Retry con backoff exponencial para servicios externos
- Structured logging (JSON en prod, pretty en dev)
```

## SEED: Sistema de Reservas / Booking
```
Archivos obligatorios:
- backend/main.py
- backend/bookings.py (crear, cancelar, listar)
- backend/availability.py (slots libres con timezone)
- backend/notifications.py (email/SMS confirmación)
- frontend/src/app/book/page.tsx (calendario interactivo)
- schema.sql (bookings, time_slots, services, professionals)
- README.md

Patrones requeridos:
- Manejo de timezone (siempre UTC en DB, local en UI)
- Prevención de double-booking (constraints + locks)
- Recordatorios automáticos (cron o celery)
- Cancelación con política configurable
```

## REGLAS DE APLICACIÓN
1. Detectar tipo de proyecto desde solution_engine
2. Inyectar seed correspondiente en el system prompt del generador
3. Verificar que todos los archivos obligatorios se generan
4. El auditor debe validar presencia de archivos del seed
5. Seeds son aditivos — no reemplazan skills existentes, los complementan
