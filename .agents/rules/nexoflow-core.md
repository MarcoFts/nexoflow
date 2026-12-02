---
trigger: always_on
---

# Reglas Centrales de NexoFlow

1. **Idioma obligatorio:**
   - Todos los mensajes de commit (Conventional Commits: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `build`, `security`), comentarios de código, docstrings y documentación deben escribirse en **español**.
   - Los identificadores de código (clases, funciones, variables, modelos, endpoints) se mantienen en inglés estándar.

2. **Flujo Git y ramas:**
   - Nunca trabajar ni hacer push directo a `main` ni a `dev`.
   - Crear ramas `feature/*`, `bugfix/*` o `chore/*` desde `dev` e integrar mediante Pull Request.
   - No ejecutar `git push --force` ni eliminar ramas protegidas.

3. **Seguridad y secretos:**
   - Nunca almacenar secretos, contraseñas, tokens o archivos `.env` en Git ni en imágenes Docker.
   - Nunca registrar secretos ni credenciales en logs (`SensitiveDataFilter` obligatorio).
   - Nunca ejecutar código arbitrario proporcionado por usuarios (`eval`, `exec`, subprocesos sin sandbox).
   - Nunca desactivar validaciones de seguridad, TLS (`sslVerify`), CSRF o pruebas para hacer pasar cambios.

4. **Multi-tenancy obligatorio:**
   - Todo dato perteneciente a una organización debe estar aislado por `organization_id` y validado en el backend.
   - Usar siempre `tenant_transaction(organization_id)` para establecer `app.current_org_id` por transacción (`SET LOCAL`) para PostgreSQL RLS.

5. **Docker:**
   - No ejecutar `docker compose down -v` ni comandos destructivos sobre volúmenes sin autorización explícita.
   - Mantener separados los perfiles de desarrollo (`docker-compose.yml`), producción (`docker-compose.prod.yml`) y pruebas (`docker-compose.test.yml`).
