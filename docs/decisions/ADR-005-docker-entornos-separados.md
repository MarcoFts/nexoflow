# ADR-005: Separación de Entornos Docker y Diferimiento de Celery Beat

- **Estado:** Aceptada
- **Fecha:** 2026-12-02

## Contexto
Mezclar configuraciones de desarrollo y producción en un mismo Compose aumenta el riesgo de exponer puertos internos, credenciales por defecto o bind mounts en producción. Además, levantar `celery_beat` sin tareas programadas reales consume recursos innecesarios en Fase 1.

## Decisión
1. Mantener archivos Compose independientes: `docker-compose.yml` (desarrollo), `docker-compose.prod.yml` (producción) y `docker-compose.test.yml` (pruebas aisladas), apoyados en Dockerfiles multi-stage (`dev` y `prod`) con usuarios no privilegiados.
2. Arrancar Fase 1 con 5 servicios (`db`, `redis`, `backend`, `celery_worker`, `frontend`) y diferir `celery_beat` hasta implementar tareas programadas reales.

## Consecuencias
- Entorno local limpio y rápido, y configuración de producción endurecida desde el inicio.
