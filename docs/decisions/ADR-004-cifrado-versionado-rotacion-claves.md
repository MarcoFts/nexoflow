# ADR-004: Cifrado Autenticado Versionado y Rotación de Claves

- **Estado:** Aceptada
- **Fecha:** 2026-12-02

## Contexto
Las credenciales de integraciones externas requieren cifrado en reposo con capacidad de rotación de claves sin tiempo de inactividad y protección frente a intercambio de registros entre organizaciones.

## Decisión
Implementar `apps/core/crypto.py` con `AES-256-GCM` (`cryptography`), nonce aleatorio de 96 bits y **AAD (Associated Authenticated Data)** igual a `f"{organization_id}:{record_id}:{field_name}"`. Cada secreto persiste `{ key_id, algorithm, nonce, ciphertext }` respaldado por `EnvKeyProvider` (interfaz adaptable a KMS en producción) y método `rotate()` para re-cifrado por lotes sin downtime.

## Consecuencias
- Un ciphertext copiado a otra organización o registro falla la verificación criptográfica (`InvalidTag`).
- Permite rotación gradual de claves manteniendo versiones anteriores en solo lectura durante la transición.
