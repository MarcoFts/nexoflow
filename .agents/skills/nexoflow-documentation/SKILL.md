---
name: nexoflow-documentation
description: >-
  Estándares de documentación técnica para NexoFlow: ADRs en docs/decisions/, guías
  operativas, CHANGELOG.md e informes del Orchestrator. Usar al documentar decisiones,
  cerrar una fase o actualizar procedimientos de despliegue y desarrollo.
---

# Documentación Técnica de NexoFlow

## Idioma y estructura
- Toda documentación del proyecto se redacta en **español**.
- **ADRs (`docs/decisions/ADR-XXX-titulo.md`):** Contexto, Decisión, Alternativas descartadas y Consecuencias.
- **CHANGELOG.md:** Formato *Keep a Changelog* agrupado por versión/fase.
- **Comandos documentados:** Incluir siempre el comando exacto y su efecto (ej. migraciones, logs, superusuario) advirtiendo explícitamente cualquier comando que afecte datos.

## Informe de cierre de fase (Sección 21)
Incluir siempre los 9 apartados: `Resumen`, `Archivos`, `Arquitectura`, `Pruebas`, `Seguridad`, `Docker`, `Git`, `Pendientes` y `Siguiente fase`.
