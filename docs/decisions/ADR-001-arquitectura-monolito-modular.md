# ADR-001: Arquitectura de Monolito Modular

- **Estado:** Aceptada
- **Fecha:** 2026-12-02

## Contexto
NexoFlow requiere evolucionar rápidamente desde una base sólida sin incurrir en la sobrecarga operativa, latencia de red y complejidad distribuida de microservicios prematuros.

## Decisión
Adoptar un **monolito modular** en Django 5.2 LTS (`backend/apps/`) con límites explícitos por dominio (`core`, `identity`, `organizations`, `workflows`, `execution`, `integrations`, `intelligence`, `data_engine`, `audit`, `analytics`, `billing`, `notifications`). La comunicación entre módulos debe realizarse a través de `services.py` y `selectors.py`.

## Consecuencias
- **Positivas:** Despliegue simple en Docker, transacciones ACID locales, menor costo de infraestructura y refactorización ágil.
- **Negativas / Mitigación:** Riesgo de acoplamiento accidental entre módulos; mitigado mediante reglas en `.agents/skills/nexoflow-architecture/` y revisiones de PR.
