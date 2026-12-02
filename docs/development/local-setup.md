# Guía de Desarrollo Local

## Prerrequisitos

- Docker Desktop (con soporte Linux containers y Docker Compose v2+).
- Git configurado con soporte TLS válido (`git config --global http.sslbackend openssl` en Windows si Schannel falla por certificados corporativos).

## Flujo de trabajo diario

1. Asegúrate de partir desde `dev` actualizada y crear tu rama de trabajo:
   ```bash
   git checkout dev
   git pull origin dev
   git checkout -b feature/mi-funcionalidad
   ```
2. Copia `.env.example` a `.env` si aún no existe.
3. Levanta el entorno con `docker compose up -d --build`.
4. Ejecuta controles de calidad antes de hacer commit:
   - Backend: `ruff check .`, `ruff format --check .`, `bandit -r apps config -q`, `pytest -v`.
   - Frontend: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`.
5. Usa **Conventional Commits en español** (ej. `feat(workflows): agregar validación de grafo DAG`).
