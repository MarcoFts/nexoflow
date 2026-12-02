# Guía de Contribución a NexoFlow

## Flujo de ramas

- `main`: rama estable de producción. Prohibido trabajar o hacer push directo.
- `dev`: rama de integración. Prohibido hacer push directo.
- `feature/*`, `bugfix/*`, `chore/*`: ramas de trabajo creadas desde `dev`.

## Convenciones obligatorias

1. **Idioma:** Los mensajes de commit (Conventional Commits), comentarios de código, docstrings y documentación deben escribirse en **español**.
2. **Conventional Commits:**
   - `feat(scope): descripción en español`
   - `fix(scope): descripción en español`
   - `docs(scope): descripción en español`
   - `security(scope): descripción en español`
   - `ci(scope): descripción en español`
   - `chore(scope): descripción en español`
3. **Calidad antes de abrir Pull Request:**
   - Backend: `ruff check .`, `ruff format --check .`, `bandit -r apps config -q`, `pytest -v`.
   - Frontend: `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`, `npm run build`.
4. **Cero secretos en Git:** Nunca incluyas `.env`, claves privadas, tokens ni datos reales de clientes.
