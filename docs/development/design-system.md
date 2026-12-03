# Sistema de Diseño NexoFlow — Carbon & Signal Ember

## 1. Principios visuales (Anti-Slop)
NexoFlow evita la estética genérica `slate-950 + indigo + Inter` en favor de una interfaz técnica-editorial inspirada en herramientas de ingeniería como Linear, Vercel, Temporal y n8n:
- **Superficies carbón cálido:** fondo base `#0B0B0D`, paneles `#121215`, controles elevados `#18181C` y sidebar `#101013`.
- **Bordes hairline:** `border-white/[0.08]` en lugar de bordes azulados gruesos o sombras difusas.
- **Acento Signal Ember (`#F97316`):** reservado para indicadores activos, nodos clave, focos y señales operativas.
- **CTA primario de alto contraste:** `#FAFAFA` sobre `#0B0B0D`.

## 2. Tipografía
- **Display / Títulos:** `Space Grotesk` (`tracking-[-0.025em]`).
- **Cuerpo / UI:** `IBM Plex Sans`.
- **Datos técnicos, métricas y hashes:** `JetBrains Mono` con `font-variant-numeric: tabular-nums` (`.nf-tabular`).

## 3. Navegación y Autenticación
- **AppShell:** barra lateral agrupada (`Operaciones`, `Motor & IA`, `Organización`), emblema propio `BrandMark` y paleta de comandos rápida (`Ctrl+K` / `⌘K`).
- **AuthSplitLayout:** diseño asimétrico 60/40 con rejilla técnica `.nf-dot-grid`, diagrama real de pipeline DAG y pilares de seguridad verificados (`PostgreSQL RLS`, `AES-256-GCM`, `Anti-SSRF + HMAC`, `AI Guardrails`).
