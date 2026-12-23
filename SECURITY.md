# Seguridad

Postura de seguridad, controles implementados y límites conocidos de
**OpenVPN Monitor Web**.

## Reportar una vulnerabilidad

Abrí un issue **privado**. No publiques
detalles explotables antes de que exista una corrección.

## Controles implementados

| Área | Control |
|---|---|
| Autenticación | LDAP/AD (`ldap3`) o admin local (`bcrypt`), detrás de un proveedor intercambiable |
| Sesión | JWT en cookie `HttpOnly` + `SameSite=strict`; nunca en `localStorage` ni en el cuerpo de la respuesta |
| CSRF | Double-submit: el valor de la cookie CSRF viaja en `X-CSRF-Token` en toda mutación |
| Autorización | Grupos de AD (`AUTHORIZED_GROUPS`), revalidados cada `AUTH_REVALIDATE_SECONDS` |
| Login | Rate limit de 5 intentos por minuto; mensaje de error genérico (no distingue usuario de clave) |
| LDAP | Filtros escapados (`escape_filter_chars`); TLS con validación de certificado cuando hay CA configurada |
| SSH | `StrictHostKeyChecking=yes` con `known_hosts` explícito (`SSH_KNOWN_HOSTS` en el túnel, `SSH_KNOWN_HOSTS_PATH` en el backend); falla cerrado si el archivo falta; `BatchMode=yes`, sin password |
| Túnel | La interfaz de management (7505) se publica sólo en `127.0.0.1` |
| CSP | `script-src 'self'`, sin `unsafe-inline` ni `unsafe-eval`; `frame-ancestors 'self'` |
| Cabeceras | `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` restrictiva |
| CORS | Orígenes explícitos (`CORS_ORIGINS`), sin comodín ni credenciales |
| Documentación de API | `/docs`, `/redoc` y `/openapi.json` deshabilitados por defecto (`ENABLE_DOCS=false`) |
| WebSocket | Autenticado por la cookie de sesión; el token no viaja por la URL |
| Geolocalización | Resuelta contra una base MaxMind local (`.mmdb`): ninguna IP de cliente sale de la red |
| Contenedores | Backend como usuario `app` (`APP_UID`/`APP_GID`), frontend como `nginx`; sin root |
| Secretos | Sólo en `.env` del host (`chmod 600`); `.dockerignore` evita que entren a la imagen |
| Auditoría | Login, accesos no autorizados, acciones privilegiadas y conexiones WebSocket |
| Validación de entrada | Pydantic en todo endpoint; `common_name` saneado antes de enviarlo al management |

## Gestión de secretos

- Los secretos viven **sólo** en `.env` (gitignoreado). Nunca se commitean ni se
  hornean en las imágenes.
- `.env` con permisos `600`.
- `JWT_SECRET_KEY` aleatorio, mínimo 32 caracteres; rotarlo invalida todas las
  sesiones activas.
- Si un secreto se expone: **rotarlo**. Borrar el historial no invalida una
  credencial viva.

## Riesgos conocidos y límites

Lo que queda abierto o depende del despliegue:

| # | Tema | Estado |
|---|---|---|
| V1 | Terminación TLS, HSTS y exposición del backend | depende del despliegue: si no hay proxy TLS adelante, la cookie viaja sin `Secure` |
| V2 | Puertos 7505, 8001 y 5173 expuestos en la red | depende del firewall del host; el compose publica 8001 y 5173 |
| V3 | Autorización fail-open si AD está caído | comportamiento actual: una sesión viva sigue si LDAP no responde |
| V4 | Plantillas `.env` revisadas | pendiente de revisar contra el despliegue real |
| — | `local_client` hashea la clave del admin en el arranque | no aporta seguridad sobre el texto plano; es una única cuenta para instalaciones chicas |
| — | Sin suite de tests de frontend | las regresiones de UI no se detectan solas |

### Nota sobre TLS de LDAP

El código soporta `ldaps://`, `StartTLS` y validación contra una CA
(`LDAP_TLS_CA_CERT`). Si el controlador de dominio sólo negocia versiones viejas
de TLS, `ldap_client` puede correr con `LDAP_ALLOW_INSECURE_TLS=true`, que
deshabilita la validación **y lo advierte en el log**. En producción ese opt-in
se rechaza al arrancar (el default `ENABLE_DOCS=false` marca producción); sólo
se admite en laboratorios/entornos de prueba marcados explícitamente con
`ENABLE_DOCS=true`, donde las credenciales viajarían sin validación del
certificado. En producción, configurar `LDAP_TLS_CA_CERT` o validar el
certificado del DC.

## Buenas prácticas de despliegue

1. Poner el panel detrás de un proxy con TLS (Caddy, nginx con certificado) y no
   publicar 8001/5173 fuera de la red interna.
2. Mantener `SESSION_COOKIE_SECURE=true` (default seguro). Usar `auto` sólo con
   TLS adelante y el proxy listado en `FORWARDED_ALLOW_IPS`; `auto` ignora
   `X-Forwarded-Proto` de clientes directos no confiables.
3. Restringir `CORS_ORIGINS` al origen real del frontend.
4. Dejar `ENABLE_DOCS=false` y `ENVIRONMENT=production` (default), y exigir certificado LDAP válido.
5. Mantener la base `.mmdb` y el `known_hosts` fuera del repo (ya está en
   `.gitignore`).
