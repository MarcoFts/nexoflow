---
name: nexoflow-frontend
description: >-
  Estándares de desarrollo frontend para NexoFlow con React 19, TypeScript estricto,
  Vite, Tailwind CSS v4, TanStack Query y React Router. Usar al crear o editar vistas,
  componentes, hooks, servicios o estilos en frontend/dashboard/.
---

# Estándares Frontend de NexoFlow

## Stack y estructura
- React 19 + TypeScript (`strict: true`, `noUnusedLocals`, `noUnusedParameters`) + Vite + Tailwind CSS v4.
- Gestión de estado remoto con TanStack Query; validación de formularios y variables de entorno con Zod.
- Organización modular por dominio en `src/features/<modulo>/`, componentes compartidos en `src/components/`, servicios HTTP en `src/services/`.

## Reglas de calidad y UX
- Comentarios de código en **español**.
- Todo flujo de datos remotos debe implementar explícitamente estados de **carga**, **error** (con reintento) y **vacío**.
- Nunca almacenar `access_token` en `localStorage`; mantenerlo en memoria y usar `credentials: "include"` con CSRF para endpoints de sesión.
- Cumplir accesibilidad básica: etiquetas semánticas (`header`, `main`, `nav`), atributos `aria-*` en badges/botones interactivos y contraste adecuado.
- Diseño sobrio, limpio y profesional, acorde a un SaaS empresarial.

## Verificación antes de entregar
- `npm run lint`
- `npm run format:check`
- `npm run typecheck`
- `npm test` y `npm run build`
