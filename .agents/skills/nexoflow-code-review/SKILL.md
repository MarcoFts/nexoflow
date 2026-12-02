---
name: nexoflow-code-review
description: >-
  Lista de verificación para revisión de código y Pull Requests en NexoFlow: Conventional
  Commits en español, flujo de ramas, seguridad, multi-tenancy y cobertura de pruebas.
  Usar antes de hacer commit o aprobar un Pull Request.
---

# Revisión de Código y PRs en NexoFlow

## Checklist obligatorio
1. **Ramas y commits:** Rama creada desde `dev` (`feature/*`, `bugfix/*`); commits con formato Conventional Commits y mensaje en **español** (`feat(scope): ...`).
2. **Comentarios y docs:** Comentarios de código, docstrings y documentación redactados en **español**.
3. **Seguridad y secretos:** Sin `.env`, claves, tokens ni datos sensibles en el diff o en logs.
4. **Multi-tenancy:** Endpoints y tareas filtran por organización validada en backend y usan contexto transaccional RLS.
5. **Calidad:** Sin lógica duplicada innecesaria ni archivos vacíos; linters, typecheck y pruebas pasando tras el último cambio.
