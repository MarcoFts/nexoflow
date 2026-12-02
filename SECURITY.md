# Política de Seguridad de NexoFlow

La seguridad forma parte integral del diseño y operación de NexoFlow, tomando **OWASP ASVS** como referencia base.

## Reporte de vulnerabilidades

Si detectas una vulnerabilidad de seguridad:

1. **No** abras un Issue público con detalles explotables.
2. Reporta el hallazgo de forma privada al equipo responsable del repositorio (`MarcoFts/nexoflow`) indicando pasos de reproducción, impacto estimado y versión/commit afectado.

## Controles base implementados

- Aislamiento multi-tenant estricto con contexto PostgreSQL RLS por transacción (`SET LOCAL`).
- Cifrado autenticado `AES-256-GCM` con AAD por organización y soporte de rotación de claves sin tiempo de inactividad.
- Sanitización automática de logs (`SensitiveDataFilter`) y trazabilidad mediante `X-Correlation-ID`.
- Contenedores ejecutados con usuarios no privilegiados y redes internas segmentadas.
