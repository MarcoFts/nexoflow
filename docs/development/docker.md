# Guía de Docker y Operaciones de NexoFlow

NexoFlow utiliza Docker Compose con separación estricta de entornos:

- `docker-compose.yml`: entorno de **desarrollo** (5 servicios: `db`, `redis`, `backend`, `celery_worker`, `frontend`). `celery_beat` se incorporará cuando existan tareas programadas reales.
- `docker-compose.prod.yml`: entorno de **producción** (Gunicorn, Nginx no-root, sin bind mounts ni valores por defecto inseguros).
- `docker-compose.test.yml`: entorno **aislado de pruebas** con almacenamiento efímero `tmpfs`.

## Comandos principales y sus efectos

| Acción | Comando exacto | Consecuencia / Nota |
|---|---|---|
| Levantar servicios | `docker compose up -d --build` | Construye imágenes dev, crea redes/volúmenes si no existen y arranca los 5 servicios en segundo plano. |
| Detener servicios | `docker compose down` | Detiene y elimina contenedores y redes; **conserva** los volúmenes persistentes `pgdata` y `redisdata`. |
| Ver estado | `docker compose ps` | Muestra el estado (`running`, `healthy`) de cada contenedor. |
| Consultar logs | `docker compose logs -f --tail=100` | Muestra los últimos 100 eventos de cada servicio en tiempo real. |
| Ejecutar migraciones | `docker compose exec backend python manage.py migrate --noinput` | Aplica migraciones pendientes en PostgreSQL. |
| Crear superusuario | `docker compose exec backend python manage.py createsuperuser` | Crea un usuario administrador interactivo (disponible al activar `identity`). |
| Ejecutar pruebas backend | `docker compose exec -T backend pytest -v` | Corre la suite Pytest dentro del contenedor `backend`. |
| Ejecutar pruebas frontend | `docker compose exec -T frontend npm test` | Corre las pruebas unitarias Vitest en `frontend`. |
| Reconstruir imágenes | `docker compose build --no-cache` | Reconstruye desde cero las imágenes sin borrar volúmenes de datos. |
| Reiniciar un servicio | `docker compose restart backend` | Reinicia únicamente el servicio indicado. |

> **Advertencia:** No ejecutes `docker compose down -v` en entornos con datos persistentes, ya que elimina los volúmenes `pgdata` y `redisdata` de forma irreversible.
