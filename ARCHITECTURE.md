# Arquitectura

Cómo está construido OpenVPN Monitor Web y por qué. La operación está en
[README.md](README.md); la postura de seguridad en [SECURITY.md](SECURITY.md).

## Visión general

Dos procesos en Compose y una fuente de verdad externa: el servidor OpenVPN.

```mermaid
flowchart LR
    subgraph nav["Navegador"]
        UI["React + MUI<br/>:5173"]
    end

    subgraph box["Docker Compose"]
        FE["nginx<br/>sirve el bundle + proxy /api"]
        BE["FastAPI :8001"]
        DB[("SQLite<br/>stats.db")]
        GEO["MaxMind .mmdb<br/>local"]
    end

    subgraph vpn["Servidor OpenVPN"]
        MGMT["management<br/>TCP 7505"]
        CCD["client-config-dir"]
    end

    UI -->|"REST + WS"| FE
    FE -->|"/api, /ws"| BE
    BE --> DB
    BE --> GEO
    BE -->|"túnel SSH<br/>127.0.0.1:7505"| MGMT
    BE -->|"SSH 22"| CCD
```

Hay **dos conexiones SSH distintas** y las dos hacen falta:

1. **Túnel de management** (`ssh_tunnel.sh`): publica el puerto 7505 del servidor
   OpenVPN en `127.0.0.1:7505`. Por ahí se piden `status`, `show` y `kill`.
2. **Cliente SSH** (`app/services/ssh_client.py`): lee archivos del CCD para la
   tabla de usuarios registrados.

El backend se conecta siempre a `127.0.0.1:7505`; en Docker la entrada
`host.docker.internal` del compose resuelve al host. El bind local es deliberado:
la interfaz de management de OpenVPN no autentica, así que no se publica en
ninguna interfaz.

## Capas del backend

```
app/
  main.py               FastAPI, pipeline de middleware, WS /ws/clients, lifespan
  api/routes/           auth · status · routes · stats · logs · users · kill · config · health
  api/dependencies.py   sesión, CSRF, grupo autorizado
  auth/                 ldap_client · local_client · jwt_handler · dependencies
  services/             openvpn · stats_collector · connection_log_service
                        geolocation · ccd_service · ssh_client
  models/               Pydantic: client, route, stats, connection_log, usage, user, validation
  database.py           SQLite: esquema y conexión
  limiter.py            rate limit (slowapi)
  utils/audit_logger.py
```

**Pipeline de middleware**: request logging (con `X-Correlation-ID`) → security
headers → CORS (orígenes explícitos) → GZip → rate limiter.

- **API** sólo valida y arma respuestas; la lógica vive en `services/`.
- **Auth** es un proveedor intercambiable (`ldap_client` o `local_client`)
  detrás de `get_auth_provider()`.
- **Modelos** Pydantic en cada entrada; los nombres que viajan a comandos del
  management (`common_name`) pasan por `models/validation.py` antes de salir.

### Tareas de fondo (lifespan)

```
status_updater (30 s)      refresca sesiones activas y avisa por WebSocket
session_sync  (30 s)       cierra en SQLite las sesiones que ya no están
stats_collector (5 min)    snapshot de tráfico global y por cliente
cleanup_stats (24 h)       retención de global_stats / client_stats
cleanup_logs  (24 h)       retención de connection_log
cleanup_geo   (6 h)        purga entradas vencidas de geo_cache.json
```

## Autenticación y sesión

```mermaid
sequenceDiagram
    participant N as Navegador
    participant B as Backend
    participant A as LDAP / admin local

    N->>B: POST /api/auth/login {usuario, clave}
    B->>A: verificacion (ldap3 o bcrypt)
    A-->>B: usuario + grupos
    B->>B: JWT con grupos (exp: JWT_EXPIRATION_MINUTES)
    B-->>N: Set-Cookie ovpn_session (HttpOnly, SameSite=strict)
    Note over N,B: segunda cookie ovpn_csrf, legible por la pagina
    N->>B: POST /api/kill + X-CSRF-Token
    B->>B: valida cookie + CSRF + grupo autorizado
    B-->>N: 200
```

- El JWT **nunca** se devuelve en el cuerpo ni se guarda en `localStorage`.
- Las mutaciones exigen que el valor de la cookie CSRF viaje en `X-CSRF-Token`
  (double-submit).
- `AUTHORIZED_GROUPS` decide quién entra; en sesiones vivas los grupos se
  revalidan contra AD cada `AUTH_REVALIDATE_SECONDS`.
- `ldap_client` escapa los filtros (`escape_filter_chars`) y valida el
  certificado del servidor cuando hay CA configurada.
- El WebSocket se autentica con la cookie de sesión; el token no se acepta por
  query string (quedaría en los logs del proxy).

## Flujo de datos

```mermaid
sequenceDiagram
    participant C as stats_collector
    participant M as management :7505
    participant S as SQLite
    participant A as API

    loop cada REFRESH_SECONDS
        C->>M: status
        M-->>C: clientes, IPs, interfaces, trafico
        C->>S: upsert sesiones + snapshots
        C-->>A: broadcast WS /ws/clients
    end
    A->>S: historial y agregados por cliente
    A->>M: show o kill (bajo demanda)
```

- `openvpn.py` habla el protocolo de management sobre TCP con pool de conexiones y
  timeouts configurables (`OPENVPN_TIMEOUT`, `OPENVPN_CONNECTION_POOL_SIZE`,
  `OPENVPN_CONNECTION_POOL_IDLE_SECONDS`).
- `connection_log_service.py` sincroniza altas y bajas para armar el historial,
  con paginación, filtros y export CSV.
- `geolocation.py` resuelve todas las IPs contra la `.mmdb` local, con caché en
  `geo_cache.json` y TTL (`GEO_TTL_SECONDS`). **No hace ninguna llamada de red.**
- `ccd_service.py` lista el `client-config-dir` por SSH y lo cruza con la
  actividad registrada.

## Datos

```mermaid
erDiagram
    global_stats {
        int id
        text timestamp
        int bytes_in
        int bytes_out
        int client_count
    }
    client_stats {
        int id
        text common_name
        text timestamp
        int bytes_received
        int bytes_sent
    }
    connection_log {
        int id
        text common_name
        text real_address
        text virtual_address
        text connected_since
        text disconnected_at
        int bytes
    }
```

- `global_stats` — totales por instante.
- `client_stats` — lo mismo por `common_name`.
- `connection_log` — una fila por sesión: cliente, IP de origen, IP asignada,
  inicio, fin, tráfico.
- CCD (archivos en el servidor) — alta y datos de los clientes del OpenVPN.

## Frontend

```
src/
  App.tsx            layout, rutas, guardia de sesión
  components/        Dashboard · ClientList · RoutesTable · MapViewer
                     ConnectionHistory · HistoryChart · RegisteredUsers
                     UserActivity · Login · ErrorBoundary
  services/          api.ts (axios + CSRF) · auth.ts · websocket.ts (reconexión)
  hooks/             useClients · useRegisteredUsers · useDebounce
  theme/             paleta y overrides de MUI
  utils/formatters.ts
```

- El panel pide el estado inicial por REST y después escucha `/ws/clients`.
- `api.ts` inyecta el header CSRF; `auth.ts` ya no guarda el token (vive en la
  cookie).
- Mapa (Leaflet) y gráficos (Recharts) se cargan en diferido.

## Despliegue

- **Compose**: `backend` (uvicorn como usuario `app`), `frontend` (nginx con el
  bundle compilado), red interna `openvpn-monitor-network`. El puerto 7505 no se
  publica: lo abre el túnel en el host.
- **Imágenes**: `python:3.15-slim` + `openssh-client`; `node:26-alpine` para el
  build del frontend; `nginx:alpine` para servir.
- **Scripts**: `start.sh` valida `.env`, corre `check-ssh-config.sh`, abre el
  túnel y levanta Compose; `stop.sh` hace lo inverso.
- **Secretos**: sólo en `.env` del host, `chmod 600`, fuera de la imagen
  (`.dockerignore`).

## Decisiones

**SQLite en lugar de un motor cliente-servidor.** El volumen es de miles de filas
por día y una sola instancia; SQLite evita un servicio más que operar. Si hiciera
falta correr varias instancias, esta es la pieza que se cambia primero.

**Geolocalización local.** Consultar un servicio público por cada IP de cliente
expone quién está conectado desde dónde. La `.mmdb` local cuesta una descarga
mensual y elimina esa fuga (hallazgo C6 de la auditoría, resuelto).

**Binding a loopback para el management.** La interfaz de management no
autentica. El túnel SSH es la barrera y las host keys se verifican contra un
archivo explícito (`SSH_KNOWN_HOSTS` en el túnel, `SSH_KNOWN_HOSTS_PATH` en el
backend): si la clave del servidor cambia, falla cerrado.

**El JWT vive en una cookie `HttpOnly`.** En la primera versión estaba en
`localStorage` (riesgo M5). Se movió a cookie `HttpOnly` + CSRF double-submit; el
frontend ya no ve el token.

## Deuda conocida

| Qué | Impacto |
|---|---|
| Sin suite de frontend | las regresiones de UI se detectan a mano |
| `local_client` hashea la clave del admin en el arranque | no aporta seguridad real sobre el texto plano |
| Un solo proceso collector | varias instancias necesitan sacar el estado compartido de SQLite |
| Hallazgos `V1`–`V4` de la auditoría | dependen del despliegue real (TLS, puertos expuestos, fail-open de AD) |
