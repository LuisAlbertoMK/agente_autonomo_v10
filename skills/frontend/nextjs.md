# SKILL: Next.js 15 Frontend — TypeScript + Tailwind
## APLICA CUANDO
Generando archivos .tsx, page.tsx, components, frontend/

## REGLAS
- Next.js 15 App Router: Server Components por defecto
- Añadir 'use client' solo cuando necesites useState/useEffect
- Tailwind CSS para estilos — no CSS modules ni styled-components
- TypeScript estricto: siempre tipar props e interfaces
- Accesibilidad WCAG 2.1: aria-labels, roles semánticos, contraste
- Fetch en Server Components — no useEffect para data fetching inicial
- Error boundaries con error.tsx para rutas críticas

## PATRÓN - page.tsx
```tsx
// Sin 'use client' = Server Component (preferido)
interface PageProps { params: { id: string } }

export default async function Page({ params }: PageProps) {
  const data = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/items/${params.id}`)
  const item = await data.json()
  return <main className="container mx-auto p-4">{/* content */}</main>
}
```

## NUNCA HACER
- Fetch de datos en useEffect (usar Server Components)
- Estilos inline en lugar de Tailwind
- Importar sin tipos TypeScript
