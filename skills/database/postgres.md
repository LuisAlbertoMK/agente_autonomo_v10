# SKILL: PostgreSQL + Supabase
## APLICA CUANDO
Generando schema.sql, modelos de base de datos, queries PostgreSQL

## REGLAS
- Siempre incluir id UUID PRIMARY KEY DEFAULT gen_random_uuid()
- Timestamps: created_at TIMESTAMPTZ DEFAULT NOW(), updated_at
- Índices en columnas de búsqueda frecuente
- Row Level Security (RLS) si usas Supabase
- Usar parámetros ($1, $2) NUNCA interpolación de strings

## PATRÓN - schema.sql
```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT UNIQUE NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_users_email ON users(email);

-- Trigger para updated_at automático
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$ BEGIN NEW.updated_at = NOW(); RETURN NEW; END; $$ LANGUAGE plpgsql;
CREATE TRIGGER users_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION update_updated_at();
```

## NUNCA HACER
- INSERT sin ON CONFLICT cuando puede haber duplicados
- Queries con interpolación directa de strings (SQL injection)
- Tablas sin índices en columnas de FK o búsqueda frecuente
