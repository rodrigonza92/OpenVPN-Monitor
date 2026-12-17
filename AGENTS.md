# Contexto para agentes

Notas para asistentes de IA que trabajen en este repositorio. Leer antes de tocar
código.

## Cómo está organizado

- **Backend** (`backend/app/`): FastAPI por capas — `api/routes` → `services` →
  `models` → `database`. La lógica de negocio vive en `services/`, las rutas
  sólo validan y arman respuestas.
- **Frontend** (`frontend/src/`): componentes con MUI, lógica de datos en
  `hooks/` y `services/`.
- **Decisiones y diagramas**: [ARCHITECTURE.md](ARCHITECTURE.md).

## Reglas

- No agregar dependencias sin justificarlas.
- No manejar el JWT en el frontend: vive en una cookie `HttpOnly`. Las mutaciones
  llevan el header `X-CSRF-Token`.
- Todo endpoint nuevo va protegido (salvo `/health` y los de auth) y pasa por el
  pipeline de middleware existente.
- Validar con Pydantic en cada entrada; `common_name` se sanea antes de mandarlo
  al management de OpenVPN.
- No commitear `backend/ssh_known_hosts`, `.env` ni bases `.mmdb`/`.db`.
- Los tests deben poder fallar: romper el invariante, ver rojo, restaurar.

## Tests

```bash
cd backend
.venv/bin/python -m pytest tests -q
```

98 tests. El frontend no tiene suite propia.

## Convenciones de commit

Conventional commits en español, minúscula: `feat:`, `fix:`, `docs:`, `chore:`.
Un cambio entendido = un commit.
