<div align="center">
  <img src="assets/banner.png" alt="OpenVPN Monitor" width="850" />
</div>

<br />

<p align="center">
  <a href="https://github.com/rodrigonza92/OpenVPN-Monitor/stargazers"><img src="https://badgen.net/github/stars/rodrigonza92/OpenVPN-Monitor?icon=github" alt="GitHub stars" /></a>
  &nbsp;
  <a href="https://github.com/rodrigonza92/OpenVPN-Monitor/commits/main"><img src="https://badgen.net/github/last-commit/rodrigonza92/OpenVPN-Monitor" alt="Last commit" /></a>
  &nbsp;
  <a href="https://github.com/rodrigonza92/OpenVPN-Monitor/blob/main/LICENSE"><img src="https://badgen.net/github/license/rodrigonza92/OpenVPN-Monitor" alt="License" /></a>
</p>

**OpenVPN Monitor** es un panel web para monitorear un servidor OpenVPN en tiempo real: sesiones activas, rutas, geolocalización de clientes, historial de conexiones, usuarios registrados y corte de sesiones desde el navegador.

Backend en **FastAPI** (Python 3.15), frontend en **React + TypeScript + MUI**, persistencia en **SQLite**, y acceso al servidor OpenVPN por **SSH** a la interfaz de management. Autenticación contra **LDAP/Active Directory** o un admin local.

> [!WARNING]
> Pensado para redes internas: no expongas backend ni frontend a internet sin un proxy TLS y reglas de firewall.

## Qué hace

- **Sesiones activas** — quién está conectado, desde qué IP, por qué interfaz y
  cuánto tráfico lleva cada cliente (WebSocket con refresco cada 30 s).
- **Rutas** — rutas que anuncia o recibe cada cliente.
- **Geolocalización** — país y ciudad de la IP pública de cada cliente, resueltos
  contra una base **MaxMind local** (`.mmdb`); ninguna IP sale de la red.
- **Historial** — log de conexiones con duración y tráfico, retención
  configurable y **export CSV**.
- **Usuarios registrados** — lee el `client-config-dir` (CCD) del servidor vía SSH
  y muestra qué clientes están dados de alta y cuándo se conectaron.
- **Corte de sesión** — `kill` de un cliente por `common_name`, con auditoría.
- **Autenticación** — LDAP/AD con verificación de grupos, o admin único por
  variables de entorno para instalaciones chicas.
- **Sesión segura** — JWT en cookie `HttpOnly` + `SameSite=strict`; los cambios
  de estado exigen token CSRF (double-submit).

## Previews

| | |
|---|---|
| ![Dashboard: clientes conectados](assets/screenshots/dashboard.png) | ![Mapa de conexiones](assets/screenshots/map.png) |
| ![Historial de conexiones](assets/screenshots/history.png) | ![Usuarios registrados](assets/screenshots/users.png) |
| ![Uso por usuario](assets/screenshots/usage.png) | |

Los nombres de clientes, las direcciones IP y los identificadores personales están difuminados. Un clic abre la captura a tamaño completo.

## Arquitectura

```
Navegador ──► Frontend (React/MUI, nginx :5173)
                  │ REST + WebSocket
                  ▼
              Backend (FastAPI :8001)
                  │ SSH 127.0.0.1:7505 ──► interfaz de management de OpenVPN
                  │ SSH (CCD)          ──► client-config-dir del servidor
                  │ SQLite (stats.db)  ──► estadísticas e historial
                  │ MaxMind .mmdb      ──► geolocalización local
```

Capas, flujos y decisiones en [ARCHITECTURE.md](ARCHITECTURE.md).

## Stack

| Capa | Tecnología |
|---|---|
| Backend | FastAPI 0.168 · Pydantic 2.14 · uvicorn 0.57 · SQLite |
| Auth | ldap3 (LDAP/AD) · bcrypt (admin local) · JWT · CSRF double-submit |
| Frontend | React 19 · TypeScript 7 · Vite 8 · MUI 9 · Leaflet · Recharts |
| Infra | Docker Compose · nginx · túnel SSH · `known_hosts` verificado (falla cerrado) |
| Geolocalización | MaxMind GeoLite2 (`.mmdb` local, sin llamadas externas) |

## Cómo se levanta

```bash
cp .env.docker.example .env
openssl rand -hex 32          # JWT_SECRET_KEY
# Editar .env: AUTH_MODE, SSH_HOST, SSH_USER, SSH_KEY_PATH, GEOIP_DB_PATH
chmod 600 .env

./start.sh              # valida SSH, abre el túnel y levanta los contenedores
./ssh_tunnel.sh status  # estado del túnel
docker compose ps       # estado de los servicios
```

A mano:

```bash
./check-ssh-config.sh    # valida host, usuario y clave
./ssh_tunnel.sh start    # 127.0.0.1:7505 → management del OpenVPN
docker compose up -d --build
```

- Frontend: `http://localhost:5173`
- API: `http://localhost:8001` (el compose publica el 8001 sólo en `127.0.0.1`)
- Documentación de la API: deshabilitada por defecto; con `ENABLE_DOCS=true`
  queda en `http://localhost:8001/docs`.

### Desarrollo local

```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
SESSION_COOKIE_SECURE=false uvicorn app.main:app --reload --port 8001

cd frontend && npm install && npm run dev
```

> [!NOTE]
> El túnel SSH es obligatorio para el backend: sin `127.0.0.1:7505` no hay datos de sesiones.

## Configuración

Todas las variables están documentadas en `.env.docker.example`. Las que importan:

| Variable | Para qué |
|---|---|
| `AUTH_MODE` | `ldap` o `local` |
| `JWT_SECRET_KEY` | firma de la sesión; mínimo 32 caracteres |
| `SESSION_COOKIE_SECURE` | `auto` (Secure si llegó por https) o forzado |
| `AUTH_REVALIDATE_SECONDS` | revalidación de grupos AD para sesiones vivas |
| `OPENVPN_HOST`, `OPENVPN_PORT` | `127.0.0.1:7505` tras el túnel |
| `LDAP_SERVER`, `LDAP_BASE_DN`, `LDAP_TLS_CA_CERT` | LDAP/AD y su CA |
| `AUTHORIZED_GROUPS` | grupos que pueden entrar |
| `GEOIP_DB_PATH` | ruta de la `.mmdb` local |
| `ENABLE_DOCS` | expone `/docs` (dejar en `false` en producción) |
| `ENVIRONMENT` | `production` por defecto; sólo `development`/`test` habilitan opt-ins de laboratorio |
| `LDAP_ALLOW_INSECURE_TLS` | opt-in de laboratorio; se rechaza al arrancar salvo `ENVIRONMENT=development` o `test`; usar `LDAP_TLS_CA_CERT` |
| `CORS_ORIGINS` | orígenes permitidos, explícitos |

## API

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/health` | estado del servicio |
| GET | `/api/auth/mode` | modo de autenticación configurado |
| POST | `/api/auth/login` | abre la sesión (cookie `HttpOnly` + CSRF) |
| GET | `/api/auth/me` | usuario de la sesión actual |
| POST | `/api/auth/logout` | cierra la sesión |
| GET | `/api/status` | sesiones activas (status del management) |
| GET | `/api/routes` | rutas por cliente |
| GET | `/api/stats/global` | métricas globales agregadas |
| GET | `/api/stats/client/{common_name}` | métricas de un cliente |
| GET | `/api/logs/connections` | historial de conexiones |
| GET | `/api/logs/connections/export` | historial en CSV |
| GET | `/api/users` | usuarios registrados (CCD) |
| GET | `/api/users/{common_name}` | detalle de un usuario |
| GET | `/api/users/activity` | actividad por usuario |
| POST | `/api/kill` | corta la sesión de un cliente |
| GET | `/api/config/` | configuración pública para el frontend |
| WS | `/ws/clients` | actualización en vivo de sesiones |

## Tests

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest tests -q
```

98 tests: autenticación y sesión (cookie, CSRF, revalidación de grupos),
permisos, rate limit, parseo del management de OpenVPN, geolocalización local,
historial y export CSV, corte de sesión, `known_hosts` del túnel.

## Seguridad

Postura, controles y límites en [SECURITY.md](SECURITY.md). Resumen:

- JWT en cookie `HttpOnly` + `SameSite=strict`, CSRF double-submit en todo cambio
  de estado, rate limit en login (`5/min`).
- CSP sin `unsafe-inline` ni `unsafe-eval` en scripts.
- SSH con `StrictHostKeyChecking=yes`: el túnel verifica contra `SSH_KNOWN_HOSTS`
  (`~/.ssh/known_hosts` por defecto) y el backend contra `SSH_KNOWN_HOSTS_PATH`;
  los dos fallan cerrado si falta el archivo.
- Contenedores sin root; secretos sólo en `.env`.
- Geolocalización local: ninguna IP de cliente se consulta a un tercero.

## Límites conocidos

- Depende de la interfaz de management de OpenVPN (TCP 7505) y del acceso SSH al
  servidor; no lee archivos de log.
- Un solo servidor OpenVPN por instancia.
- No administra certificados ni altas: eso queda en el CCD.
- SQLite alcanza para el volumen esperado (miles de conexiones por día); no está
  pensado para varias instancias.
- Los tests cubren el backend; el frontend no tiene suite propia.

## Estructura

```
backend/     FastAPI: api/routes, auth, services, models, tests
frontend/    React + Vite + MUI: src/components, services, theme
docker-compose.yml, start.sh, stop.sh, ssh_tunnel.sh
```

## Licencia

Copyright (C) 2026 Rodrigo Gonza (rodrigonza92)

MIT — ver [LICENSE](LICENSE).
