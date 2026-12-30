# Zona Cero — Documentación Completa del Sistema y Guía de Despliegue

> **Sistema web full-stack de gestión integral de torneos de tenis de mesa** desarrollado en **Python + Django**, con arquitectura de doble base de datos (`default` para torneos y `ranking_elo` para el sistema ELO), control estricto de roles (RBAC), planillas de impresión A4, vista pública en vivo (**Modo Sapo**) y perfil privado de jugadores.

---

## Tabla de Contenidos

1. [Visión General y Stack Tecnológico](#1-visión-general-y-stack-tecnológico)
2. [Estructura del Proyecto](#2-estructura-del-proyecto)
3. [Arquitectura de Doble Base de Datos y Modelos](#3-arquitectura-de-doble-base-de-datos-y-modelos)
4. [Roles, Permisos (RBAC) y Seguridad](#4-roles-permisos-rbac-y-seguridad)
5. [Funcionamiento Detallado Módulo por Módulo](#5-funcionamiento-detallado-módulo-por-módulo)
6. [Catálogo Completo de Vistas HTML y Endpoints API](#6-catálogo-completo-de-vistas-html-y-endpoints-api)
7. [Frontend, Usabilidad y Experiencia Móvil](#7-frontend-usabilidad-y-experiencia-móvil)
8. [Guía de Despliegue en Hosting Empresarial](#8-guía-de-despliegue-en-hosting-empresarial)
9. [Comandos Útiles, Pruebas y Mantenimiento](#9-comandos-útiles-pruebas-y-mantenimiento)

---

## 1. Visión General y Stack Tecnológico

**Zona Cero** digitaliza el ciclo de vida completo de un torneo de tenis de mesa:

1. Creación y configuración del torneo (institución, categoría, formato de sets, mesas, grupos, cuota y modalidad).
2. Inscripción rápida de jugadores con control de pagos y asignación manual de grupos.
3. Generación automática de partidos round-robin en fase de grupos (o modo de emergencia *Todos contra Todos*) e impresión de planillas físicas A4.
4. Registro en vivo de puntajes set a set, cálculo automático de posiciones según criterios ITTF y tablero de mesas con luces de estado.
5. Clasificación automática (1° y 2° de cada grupo), siembra de llaves eliminatorias estilo ITTF, avance de ganadores/BYEs y generación de podio.
6. Cálculo automático de **Ranking ELO** en una base de datos independiente, únicamente con partidos reales de llaves finales.
7. Control financiero de **Caja (CLP)**, archivo en **Historial**, respaldo JSON, chat interno de administración y publicación instantánea en **Modo Sapo** para espectadores.

### Stack Tecnológico

| Componente | Tecnología |
| --- | --- |
| Lenguaje | Python 3.12+ (desarrollado y probado en Python 3.14.7) |
| Framework Backend | Django `>=6.1,<7.0` (actualmente 6.1.4) |
| Configuración segura | `python-dotenv` (carga estricta desde `.env`) |
| Bases de datos | Doble BD mediante `DATABASE_ROUTERS`: **SQLite** (local/simple) o **MySQL / MariaDB (`utf8mb4`)** (producción) |
| Frontend | Django Templates (HTML5), CSS3 moderno (*Dark Glass* responsive móvil), JavaScript Vanilla (`fetch` API con CSRF) |
| Interfaz WSGI / ASGI | `core/wsgi.py` y `core/asgi.py` |
| Zona horaria / Idioma | `America/Santiago` / `es-cl` |

---

## 2. Estructura del Proyecto

```text
Z0/
├── manage.py                       # CLI de administración de Django
├── requirements.txt                # Dependencias Python del proyecto
├── .env.example                    # Plantilla de variables de entorno (copiar a .env)
├── .env                            # Variables reales locales (NO subir al servidor/Git)
├── db_torneos.sqlite3              # BD local `default` (si DB_ENGINE=sqlite)
├── db_ranking_elo.sqlite3          # BD local `ranking_elo` (si DB_ENGINE=sqlite)
│
├── core/                           # Configuración global del proyecto Django
│   ├── settings.py                 # Settings, doble BD, seguridad, static, sesiones
│   ├── urls.py                     # Enrutador raíz (/django-admin/ y torneo.urls)
│   ├── db_routers.py               # Router que separa `ranking_elo` y `default`
│   ├── middleware.py               # Expiración sesión admin, presencia y manejo seguro de errores
│   ├── context_processors.py       # Variables globales de usuario/rol para templates
│   ├── wsgi.py                     # Punto de entrada WSGI para producción
│   └── asgi.py                     # Punto de entrada ASGI
│
├── ranking_elo/                    # App dedicada a la BD separada `ranking_elo`
│   ├── models.py                   # Modelos `PerfilElo` e `HistorialElo`
│   ├── admin.py                    # Registro en Django Admin
│   └── migrations/                 # Migraciones de `ranking_elo`
│
└── torneo/                         # App principal de negocio y UI
    ├── models.py                   # Modelos principales en BD `default`
    ├── permissions.py              # RBAC en servidor + rate limiting de login
    ├── forms.py                    # Formularios (login, registro jugador, perfil, RUT)
    ├── urls.py                     # Todas las vistas HTML y endpoints API JSON
    ├── management/commands/
    │   └── crear_admin_principal.py # Comando seguro para crear el Admin Principal
    ├── services/                   # Lógica de dominio desacoplada y testeada
    │   ├── posiciones.py           # Validación de sets, round-robin Berger y tabla de posiciones
    │   ├── siembra_ittf.py         # Algoritmo de siembra ITTF (BYEs y mitades opuestas)
    │   ├── elo.py                  # Motor ELO, sincronización, ajuste, depuración y reversión
    │   ├── caja.py                 # Cálculo financiero de caja por torneo (CLP)
    │   └── export_import.py        # Exportación/importación JSON segura sin sobrescribir terceros
    ├── views/                      # Controladores HTML y API agrupados por dominio
    │   ├── auth.py                 # Login, logout, registro jugador, estado/extensión de sesión
    │   ├── torneos.py              # Panel principal, CRUD torneos, estados y permisos
    │   ├── inscripciones.py        # Alta/edición/eliminación de inscritos y grupos
    │   ├── grupos.py               # Auto-sincronización de grupos, guardado en lote, mesas, A4
    │   ├── llaves.py               # Clasificación, generación de llaves ITTF, resultados y podio
    │   ├── caja_historial.py       # Caja CLP, movimientos e historial archivado
    │   ├── elo.py                  # Consulta ranking/historial, ajuste manual, sync y depuración
    │   ├── admin_panel.py          # Staff, chat admin, conectados, JSON y reseteos seguros
    │   ├── perfil.py               # Perfil privado del jugador
    │   ├── publico.py              # Modo Sapo (público, solo lectura, cero datos privados)
    │   └── helpers.py              # Parseo JSON y serializadores seguros
    ├── templates/torneo/           # Plantillas HTML
    │   ├── base.html               # Layout base, barra superior, temporizador admin, toasts
    │   ├── panel.html              # Panel operativo principal (9 módulos + navegación móvil)
    │   ├── imprimir_grupos_a4.html # Planillas A4 imprimibles (cuadrícula 2×2 con posiciones)
    │   ├── publico.html            # Vista pública Modo Sapo
    │   ├── perfil_jugador.html     # Perfil privado del jugador
    │   ├── login.html              # Inicio de sesión
    │   └── registro.html           # Auto-registro de jugadores
    ├── static/
    │   ├── css/zona_cero.css       # Estilos globales, responsive móvil y módulos
    │   ├── js/core.js              # `apiFetch` con CSRF, toasts, conectores de llaves, sesión
    │   ├── js/panel.js             # Lógica SPA del panel operativo
    │   ├── js/publico.js           # Lógica de carga en vivo del Modo Sapo
    │   └── img/                    # Imágenes estáticas (cabecera y login)
    └── tests/                      # Suite de 31 pruebas automatizadas
        ├── test_posiciones.py
        ├── test_siembra_ittf.py
        ├── test_elo.py
        ├── test_auth_rbac.py
        ├── test_flujos_y_seguridad.py
        └── test_vistas_html.py
```

---

## 3. Arquitectura de Doble Base de Datos y Modelos

El proyecto separa estrictamente la operación diaria de torneos del historial de **Ranking ELO** usando `core/db_routers.py` (`ZonaCeroDatabaseRouter`):

- **Base de datos `default`** (`DB_TORNEOS_*`): almacena usuarios, perfiles, torneos, inscripciones, partidos de grupo, partidos de llave, movimientos de caja, sesiones y chat de administración.
- **Base de datos `ranking_elo`** (`DB_ELO_*`): almacena exclusivamente `PerfilElo` e `HistorialElo`.
- No existen claves foráneas entre ambas bases de datos (`allow_relation` impide relaciones cruzadas); la vinculación se hace por identificadores lógicos (`torneo_id`, `partido_llave_id`, `jugador_user_id` y `jugador_clave`).

### 3.1 Modelos en BD `default` (`torneo/models.py`)

| Modelo | Propósito | Campos / Reglas principales |
| --- | --- | --- |
| `PerfilUsuario` | Extensión `OneToOne` de `User` con rol, institución y datos privados | `rol` (`ADMIN_PRINCIPAL`, `ADMIN_INSTITUCION`, `ARBITRO`, `JUGADOR`), `institucion`, `nombre_completo`, `club`, datos privados (`rut`, `telefono`, `banco`, `tipo_cuenta`, `numero_cuenta`), `insignia`, `lema`, `ultimo_acceso`. |
| `Torneo` | Entidad central de cada evento | `institucion`, `nombre`, `categoria`, `juez`, `fecha`, `mejor_de_sets` (3, 5 o 7), `cantidad_mesas` (1–30), `cantidad_grupos` (1–30), `modo` (`GRUPOS` / `TODOS_CONTRA_TODOS`), `estado` (`BORRADOR` / `ACTIVO` / `ARCHIVADO`), `cuota_inscripcion` (default `$5.000` CLP), `creado_por`, `admins_compartidos`, `arbitros_asignados`, snapshot de podio (`podio_oro`, `podio_plata`, `podio_bronce_1`, `podio_bronce_2`), `elo_sincronizado`. |
| `Inscripcion` | Jugador inscrito en un torneo | `torneo`, `jugador_user` (enlace opcional automático), `nombre_jugador` (único por torneo), `club`, `estado_pago` (`EFECTIVO`, `TRANSFERENCIA`, `PENDIENTE`, `BECADO`, `POR_ASIGNAR`), `monto_pagado`, `grupo_numero`, `orden_en_grupo`, `seed_elo`. |
| `PartidoGrupo` | Encuentro en fase de grupos o TCT | `torneo`, `grupo_numero`, `es_todos_contra_todos`, `orden_partido`, `jugador1`, `jugador2`, `sets_json` (lista `[{"p1": 11, "p2": 7}, ...]`), `sets_j1`, `sets_j2`, `puntos_j1`, `puntos_j2`, `ganador`, `mesa`, `arbitro`, `estado` (`POR_COMENZAR`, `EN_PROCESO`, `TERMINADO`). |
| `PartidoLlave` | Encuentro de llave eliminatoria ITTF | `torneo`, `ronda`, `ronda_nombre`, `posicion`, `es_tercer_lugar`, `es_bye`, `jugador1`, `jugador2`, `seed_j1`, `seed_j2`, `sets_json`, `sets_j1`, `sets_j2`, `puntos_j1`, `puntos_j2`, `ganador`, `mesa`, `arbitro`, `estado`, `siguiente_partido`, `siguiente_slot`, `elo_aplicado`. |
| `MovimientoCaja` | Ingresos extra, premios y egresos | `torneo`, `tipo` (`PREMIO`, `EGRESO`, `INGRESO_EXTRA`), `concepto`, `monto`, `registrado_por`, `creado_en`. |
| `MensajeAdmin` | Chat interno entre administradores | `autor`, `institucion`, `contenido`, `creado_en`. |

### 3.2 Modelos en BD `ranking_elo` (`ranking_elo/models.py`)

| Modelo | Propósito | Campos / Reglas principales |
| --- | --- | --- |
| `PerfilElo` | Rating actual de un jugador por `(institucion, categoria, jugador_clave)` | `elo_actual` (base 1200), `max_elo`, `partidos_jugados`, `victorias`, `derrotas`, `club`, `jugador_user_id`. Restricción única por `(institucion, categoria, jugador_clave)`. |
| `HistorialElo` | Libro mayor auditable de cada movimiento ELO | `perfil`, `tipo` (`LLAVE`, `AJUSTE_MANUAL`, `REVERSION`, `SINCRONIZACION`, `DEPURACION`), `torneo_id`, `torneo_nombre`, `partido_llave_id`, `rival_nombre`, `rival_elo_previo`, `resultado`, `elo_anterior`, `delta`, `elo_nuevo`, `factor_k`, `motivo`, `revertido`, `creado_por_user_id`. |

---

## 4. Roles, Permisos (RBAC) y Seguridad

Todas las autorizaciones se validan **estrictamente en el servidor** (`torneo/permissions.py`), nunca únicamente en el frontend.

### 4.1 Matriz de Roles

| Capacidad | Admin Principal | Admin de Institución | Árbitro | Jugador | Público (Modo Sapo) |
| --- | :---: | :---: | :---: | :---: | :---: |
| Ver torneos públicos, grupos, llaves, podio y ELO | Sí | Sí | Sí | Sí | Sí (solo `ACTIVO` y `ARCHIVADO`) |
| Editar su propio perfil (`insignia`, `lema`, club, correo) | Sí | Sí | Sí | Sí | No |
| Crear / editar / archivar / eliminar torneos | Todos | Propios y compartidos (solo su institución) | No | No | No |
| Compartir torneo con otros admins | Todos | Solo si es el creador | No | No | No |
| Asignar árbitros a un torneo | Sí | En sus torneos | No | No | No |
| Inscribir jugadores y gestionar pagos | Sí | En sus torneos | No (solo lectura sin pagos) | No | No |
| Operar grupos, mesas, clasificación, llaves e imprimir A4 | Sí | En sus torneos | Solo torneos asignados | No | No |
| Gestionar Caja (CLP) e Historial completo | Sí | En sus torneos | No | No | No |
| Ajustar / sincronizar / depurar ELO | Todas las instituciones | Solo su institución | Solo lectura | Solo lectura | Solo lectura |
| Crear / editar / borrar otros **Admins** | **Sí (exclusivo)** | No | No | No | No |
| Crear / editar / borrar **Árbitros** | Todos | Solo su institución | No | No | No |
| Chat interno, usuarios conectados, JSON, reseteos | Global | Solo su institución / torneos | No | No | No |

### 4.2 Controles de Seguridad Integrados

- **Secretos fuera del código**: `DJANGO_SECRET_KEY` y credenciales de BD se exigen obligatoriamente desde `.env` mediante `require_env()`; el sistema no arranca si falta alguno.
- **Expiración obligatoria de sesión para Admins** (`AdminSessionTimeoutMiddleware`):
  - Duración configurable por `ADMIN_SESSION_TIMEOUT_SECONDS` (por defecto `3600` segundos = 60 minutos).
  - La expiración se verifica en el **servidor** en cada petición. Si vence, cierra la sesión automáticamente (`401` en API o redirección a `/login/?expirada=1`).
  - El panel muestra un temporizador en vivo con botón para extender la sesión (`POST /api/auth/session/extend/`).
- **Bloqueo contra fuerza bruta en Login**:
  - Controlado por `LOGIN_MAX_ATTEMPTS` (default `5`) y `LOGIN_LOCKOUT_SECONDS` (default `900` s = 15 min) por combinación `IP + identificador` e `IP` global. Retorna HTTP `429`.
- **Protección de datos privados en Modo Sapo**:
  - Los endpoints `/api/publico/*` jamás exponen RUT, teléfonos, cuentas bancarias, correos, estado de pagos, caja ni usuarios internos/árbitros.
- **Manejo seguro de errores (`SafeApiExceptionMiddleware`)**:
  - Las rutas `/api/*` nunca filtran *tracebacks* ni excepciones internas al navegador; siempre responden JSON limpio con estado `500` y registran el detalle en logs del servidor.
- **Cookies y cabeceras HTTP**:
  - `SESSION_COOKIE_HTTPONLY = True`, `SameSite = "Lax"`, `X_FRAME_OPTIONS = "DENY"`, `SECURE_CONTENT_TYPE_NOSNIFF = True`, y cuando `DJANGO_DEBUG=False` se activan automáticamente `SESSION_COOKIE_SECURE = True` y `CSRF_COOKIE_SECURE = True` (requiere HTTPS).
- **Reseteos destructivos con contraseña**:
  - Cualquier reseteo desde Administración exige confirmar la contraseña actual del usuario autenticado (`request.user.check_password`).

---

## 5. Funcionamiento Detallado Módulo por Módulo

### Módulo 1: Torneos y Permisos (`#sec-torneos`)
- Permite crear o editar torneos configurando: **Institución**, **Nombre**, **Categoría**, **Juez general**, **Fecha**, **Formato de sets** (Mejor de 3, 5 o 7), **Mesas** (1–30), **Grupos** (1–30), **Modalidad** (`GRUPOS` o `TODOS_CONTRA_TODOS`) y **Cuota CLP**.
- Ciclo de estados:
  - `BORRADOR`: oculto al público.
  - `ACTIVO`: visible en Modo Sapo y editable.
  - `ARCHIVADO`: al archivar un torneo, el sistema registra `archivado_en` y **sincroniza automáticamente el ELO** de todas las llaves terminadas que aún no hayan puntuado.
- **Eliminación segura**: al borrar un torneo, el sistema ejecuta `revertir_elo_torneo()`, revirtiendo el impacto ELO en la BD `ranking_elo` y dejando auditoría.
- **Permisos compartidos**: el creador del torneo o el Admin Principal pueden autorizar a otros administradores (`admins_compartidos`) y asignar árbitros específicos (`arbitros_asignados`).

### Módulo 2: Inscripciones (`#sec-inscripciones`)
- Formulario de inscripción rápida optimizado para teclado (presionar `Enter` avanza entre **Jugador -> Club -> Estado de pago -> Grupo**).
- Reglas de negocio:
  - Nombre de jugador único por torneo (sin distinguir mayúsculas/minúsculas).
  - Máximo **3 jugadores por grupo** en modalidad `GRUPOS`.
  - Máximo **10 jugadores** en modalidad `TODOS_CONTRA_TODOS`.
  - Si existe un usuario con rol `JUGADOR` cuyo nombre coincide, se vincula automáticamente (`jugador_user`) y hereda su club si no se indicó uno.
  - Consulta automáticamente el ELO vigente del jugador en `(institucion, categoria)` para guardar su `seed_elo` (1200 si es nuevo).
- Permite editar estado de pago (`EFECTIVO`, `TRANSFERENCIA`, `PENDIENTE`, `BECADO`, `POR_ASIGNAR`), cambiar de grupo o eliminar inscritos.

### Módulo 3: Grupos / Todos contra Todos e Impresión A4 (`#sec-grupos`)
- **Sincronización automática (`sincronizar_partidos_grupos_auto`)**:
  - No hace falta apretar un botón manual para generar partidos: al asignar 2 o 3 jugadores a un grupo, los cruces *round-robin* (algoritmo de Berger; para 3 jugadores orden clásico `1v3, 2v3, 1v2`) se crean automáticamente conservando resultados previos si los jugadores permanecen en el grupo.
- **Interfaz Master-Detail (Planilla Unificada)**:
  - Columna izquierda: tarjetas de cada grupo con lista numerada de jugadores y semáforo (`POR COMENZAR`, `EN PROCESO`, `GRUPO TERMINADO`).
  - Columna derecha: planilla del grupo seleccionado con selector global de **Mesa** y **Árbitro**, botones **ASIGNAR**, **INICIAR**, **FINALIZAR** y **GUARDAR RESULTADOS**.
  - **Ingreso veloz de puntajes**: avance automático de foco al ingresar puntajes válidos, y bloqueo automático de sets sobrantes apenas se define un ganador (ej. en un 3-0 al mejor de 5, `S4` y `S5` se bloquean).
- **Validación estricta de sets (tenis de mesa)**:
  - Mejor de 3 -> gana quien llega a 2 sets; Mejor de 5 -> 3 sets; Mejor de 7 -> 4 sets.
  - Un set cerrado requiere al menos 11 puntos y ventaja mínima de 2; sobre 11 puntos la diferencia debe ser exactamente de 2 (ej. `12-10`, `13-11`).
- **Cálculo de posiciones (criterio ITTF 3.7.5)**:
  - 2 puntos por partido ganado, 1 punto por partido perdido (solo partidos `TERMINADO`).
  - Desempates en orden: 1) Puntos de tabla, 2) Diferencia de sets, 3) Diferencia de tantos, 4) Sets a favor, 5) Tantos a favor, 6) Nombre alfabético.
- **Impresión de Planillas A4 (`/torneos/<id>/grupos/imprimir/`)**:
  - Dos botones en la cabecera del módulo:
    - **Imprimir todos los grupos**: abre todas las planillas del torneo.
    - **Imprimir Grupo X / Imprimir grupo seleccionado**: abre únicamente la planilla del grupo activo (`?grupo=N`).
  - Diseño de hoja A4 en cuadrícula **2×2** (4 grupos por página) con borde punteado de corte, encabezado `TORNEO — CATEGORÍA` / `GRUPO X`, tabla de partidos (`PARTIDOS / JUGADOR`, `S1..Sn`, `RESULTADO`) y tabla inferior de posiciones (`LUGAR`, `POSICIONES DEL GRUPO X`, `PTS`, `SETS`, `TANTOS`). Si el grupo aún no tiene partidos terminados, deja las celdas de posiciones en blanco para llenarlas a mano.

### Módulo 3.5: Clasificación (`#sec-clasificacion`)
- Muestra la tabla consolidada con el **1° Lugar** y **2° Lugar** de cada grupo finalizado (y `POR DEFINIR` en grupos pendientes), además del contador de clasificados.
- Incluye el botón **SEMBRAR LLAVES**, que genera el cuadro eliminatorio ITTF.

### Módulo 4: Llaves Eliminatorias ITTF y Podio (`#sec-llaves`)
- **Algoritmo de siembra ITTF (`torneo/services/siembra_ittf.py`)**:
  1. Clasifican 1° y 2° de cada grupo (ordenados por `seed_elo`, puntos, diferencia de sets y tantos).
  2. El tamaño del cuadro es la siguiente potencia de 2 (`2, 4, 8, 16, 32, 64`).
  3. Todos los 1° ocupan las mejores cabezas de serie (`1..K`); los **BYEs** siempre benefician automáticamente a las mejores cabezas de serie y avanzan directo a Ronda 2.
  4. **Separación de grupo garantizada**: el 1° y el 2° de un mismo grupo siempre quedan en **mitades opuestas** del cuadro (solo podrían volver a encontrarse en la Final).
  5. Si hay al menos Semifinales, crea automáticamente el partido de **3er Lugar**, al cual pasan los perdedores de Semifinales.
- **Operación de llaves**:
  - Al terminar un partido de llave, el ganador avanza automáticamente al `siguiente_partido`, el podio se actualiza en tiempo real y el **ELO se aplica inmediatamente** en la BD `ranking_elo`.
  - Si se regeneran las llaves de un torneo que ya había puntuado ELO, primero se revierte automáticamente el ELO anterior del torneo.
  - En modalidad *Todos contra Todos*, existe un botón/endpoint (`api_fijar_podio_tct`) para fijar el podio directo desde la tabla general.

### Módulo 5: Mesas y Luces en Vivo (`#sec-mesas`)
- Muestra una barra superior de **luces de estado por grupo** (`SIN_PARTIDOS`, `POR_COMENZAR`, `EN_PROCESO`, `TERMINADO`) con conteo de partidos cerrados/totales.
- Tablero en tiempo real para cada mesa (`1..cantidad_mesas`) indicando si está `LIBRE`, `ASIGNADA` o `EN_JUEGO`, el partido actual (de grupo o de llave), el marcador y cuántos partidos hay en cola en esa mesa.

### Módulo 6: Caja en CLP (`#sec-caja`)
- Cuota de inscripción editable (default `$5.000` CLP).
- Resumen automático:
  - Recaudado en efectivo y transferencia (respeta `monto_pagado` personalizado o la cuota estándar).
  - Monto por cobrar (`PENDIENTE` y `POR_ASIGNAR`) y valor referencial de `BECADO`.
  - Registro de movimientos adicionales: **Premios**, **Egresos operativos** e **Ingresos extra**.
  - Cálculo en vivo de **Saldo actual** (`recaudado_total - premios - egresos`) y **Proyección** (`saldo + por_cobrar`).
- Permite cambiar estados de pago de los inscritos directamente desde la pestaña de Caja.

### Módulo 7: Historial (`#sec-historial`)
- Lista los torneos en estado `ARCHIVADO` con su podio y resumen de caja.
- Permite abrir el detalle completo (inscritos, grupos, llaves y caja) o borrar definitivamente un torneo archivado (revirtiendo su ELO de forma automática).

### Módulo 8: Ranking ELO (`#sec-elo`)
- Almacenado en la BD independiente `ranking_elo`, segmentado estrictamente por **Institución** y **Categoría**.
- **Reglas matemáticas (`torneo/services/elo.py`)**:
  - ELO inicial: **1200** | ELO mínimo (piso): **600**.
  - **Solo puntúan partidos reales de llaves eliminatorias** (nunca grupos, nunca BYEs).
  - Factor $K$: $K = 32$ si cualquiera de los dos jugadores tiene menos de 15 partidos jugados; de lo contrario $K = 24$.
  - Bono de llaves finales: $+6$ sobre $K$ (resultando en $K_{\text{efectivo}} = 38$ o $30$).
  - Probabilidad esperada del ganador:
    $$E_g = \frac{1}{1 + 10^{(R_p - R_g)/400}}$$
  - Variación: $\Delta = \max\left(2,\ \text{round}(K_{\text{efectivo}} \cdot (1 - E_g))\right)$.
- Funciones administrativas:
  - **Consultar historial detallado** por jugador (torneo, rival, factor K, delta, fecha, si fue revertido).
  - **Sincronizar torneo activo** (idempotente: nunca duplica puntos de un mismo partido).
  - **Ajuste manual** (por delta `+/-` o valor absoluto, siempre registrado en `HistorialElo`).
  - **Depurar institución**: recalcula todos los perfiles desde su historial activo y elimina perfiles huérfanos sin historial.

### Módulo 9: Administración Avanzada (`#sec-admin`)
- **Gestión de Staff**: crear, editar, desactivar o eliminar cuentas de árbitros (y administradores si eres Admin Principal), incluyendo datos privados (RUT normalizado, teléfono y datos bancarios).
- **Chat entre Admins**: mensajería interna filtrada por institución (o global para Admin Principal) con opción de limpieza controlada.
- **Usuarios Conectados**: muestra usuarios con actividad en los últimos 5 minutos (sin datos privados).
- **Respaldo JSON (Exportar / Importar)**: descarga los torneos accesibles en formato JSON y permite reimportarlos validando que **nunca se sobrescriban torneos pertenecientes a otro admin o institución**.
- **Reseteo de Sectores (con contraseña)**: permite limpiar de forma controlada `grupos_torneo`, `llaves_torneo` (revirtiendo ELO), `historial_institucion`, `chat_institucion` o `elo_institucion`.

### Vistas Adicionales
- **Modo Sapo (`/publico/`)**: acceso libre sin cuenta para jugadores y público. Permite seleccionar cualquier torneo activo o archivado y ver inscritos (nombre y seed ELO), fase de grupos con posiciones, llaves en vivo, partido final, podio y Ranking ELO público filtrable.
- **Registro (`/registro/`) y Perfil del Jugador (`/mi-perfil/`)**: los jugadores pueden crearse una cuenta con correo y contraseña, personalizar su club, institución, teléfono, insignia y lema, y consultar su historial de torneos participados, ratings ELO actuales y evolución detallada.

---

## 6. Catálogo Completo de Vistas HTML y Endpoints API

### 6.1 Vistas HTML

| Ruta | Vista | Acceso | Descripción |
| --- | --- | --- | --- |
| `/` | `panel_principal` | Admin / Árbitro (redirige según rol) | Panel operativo principal |
| `/publico/` | `publico_inicio_view` | Público | Modo Sapo en vivo |
| `/mi-perfil/` | `mi_perfil_view` | Autenticado | Perfil privado del jugador |
| `/login/` | `login_view` | Público | Inicio de sesión (usuario o correo) |
| `/logout/` | `logout_view` | POST | Cierre de sesión |
| `/registro/` | `registro_jugador_view` | Público | Auto-registro de jugadores |
| `/torneos/<id>/grupos/imprimir/` | `imprimir_grupos_a4` | Admin / Árbitro asignado | Planillas A4 (`?grupo=N` opcional) |
| `/django-admin/` | Django Admin | Staff / Superuser | Administración técnica de Django |

### 6.2 Endpoints API JSON (`/api/...`)

| Grupo | Endpoint | Métodos | Roles permitidos |
| --- | --- | --- | --- |
| **Sesión** | `/api/auth/session/status/` | `GET` | Admins |
| | `/api/auth/session/extend/` | `POST` | Admins |
| **Torneos** | `/api/torneos/` | `GET`, `POST` | GET: Admins/Árbitro · POST: Admins |
| | `/api/torneos/<id>/` | `GET`, `PATCH`, `PUT`, `DELETE` | GET: Operadores · Resto: Admins |
| | `/api/torneos/<id>/estado/` | `POST` | Admins |
| | `/api/torneos/<id>/permisos/` | `POST` | Admins (compartir solo creador/principal) |
| **Inscripciones** | `/api/torneos/<id>/inscripciones/` | `GET`, `POST` | GET: Operadores · POST: Admins |
| | `/api/torneos/<id>/inscripciones/<ins_id>/` | `PATCH`, `PUT`, `DELETE` | Admins |
| **Grupos y Mesas** | `/api/torneos/<id>/grupos/` | `GET` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/grupos/generar/` | `POST` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/grupos/<num>/guardar/` | `POST` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/grupos/partidos/<pid>/` | `POST` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/mesas/` | `GET` | Admins / Árbitro asignado |
| **Llaves y Podio** | `/api/torneos/<id>/clasificacion/` | `GET` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/llaves/` | `GET` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/llaves/generar/` | `POST` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/llaves/partidos/<pid>/` | `POST` | Admins / Árbitro asignado |
| | `/api/torneos/<id>/podio-tct/` | `POST` | Admins |
| **Caja e Historial** | `/api/torneos/<id>/caja/` | `GET` | Admins |
| | `/api/torneos/<id>/caja/cuota/` | `POST` | Admins |
| | `/api/torneos/<id>/caja/movimientos/` | `POST` | Admins |
| | `/api/torneos/<id>/caja/movimientos/<mid>/` | `DELETE` | Admins |
| | `/api/historial/` | `GET` | Admins |
| | `/api/historial/<id>/` | `GET` | Admins |
| | `/api/historial/<id>/borrar/` | `DELETE` | Admins |
| **Ranking ELO** | `/api/elo/ranking/` | `GET` | Todos los autenticados |
| | `/api/elo/perfil/<pid>/historial/` | `GET` | Todos los autenticados |
| | `/api/elo/perfil/<pid>/ajuste/` | `POST` | Admins (su institución) |
| | `/api/elo/torneo/<id>/sincronizar/` | `POST` | Admins |
| | `/api/elo/depurar/` | `POST` | Admins (su institución) |
| **Perfil** | `/api/mi-perfil/` | `GET` | Autenticado |
| **Administración** | `/api/admin/staff/` | `GET`, `POST` | Admins |
| | `/api/admin/staff/<uid>/` | `PATCH`, `PUT`, `DELETE` | Admins |
| | `/api/admin/chat/` | `GET`, `POST` | Admins |
| | `/api/admin/chat/limpiar/` | `POST` | Admins |
| | `/api/admin/conectados/` | `GET` | Admins |
| | `/api/admin/exportar/` | `GET` | Admins |
| | `/api/admin/importar/` | `POST` | Admins |
| | `/api/admin/resetear/` | `POST` | Admins (con contraseña) |
| **Público (Sapo)** | `/api/publico/torneos/` | `GET` | Público |
| | `/api/publico/torneos/<id>/` | `GET` | Público |
| | `/api/publico/elo/` | `GET` | Público |

---

## 7. Frontend, Usabilidad y Experiencia Móvil

- **Sin frameworks pesados**: JS Vanilla modularizado en `core.js`, `panel.js` y `publico.js`.
- **`core.js`**:
  - Wrapper `apiFetch()` que adjunta automáticamente la cabecera `X-CSRFToken` leyendo la cookie `csrftoken`, detecta sesiones expiradas (`401`) y unifica el manejo de errores.
  - Sistema de notificaciones *toast* (`showToast`), formateo de moneda chilena (`formatCLP`), escape XSS (`escapeHtml`) y trazado dinámico de líneas conectoras SVG para las llaves (`drawBracketConnectors`).
- **Diseño Responsive Móvil (`zona_cero.css`)**:
  - En pantallas de escritorio usa barra lateral fija.
  - En teléfonos muestra un selector rápido de torneo arriba, una **barra de navegación inferior flotante** (`mobile-bottom-nav`) y un **drawer deslizable** para acceder a los módulos secundarios, además de tablas convertibles en tarjetas (`table.responsive-cards`) y carrusel horizontal para tarjetas de grupo.

---

## 8. Guía de Despliegue en Hosting Empresarial

Subir una aplicación **Django** a un hosting requiere un servidor capaz de ejecutar **Python (WSGI)**. A diferencia de un sitio HTML/PHP tradicional, **no basta con subir los archivos por FTP a `public_html`**.

### 8.1 Qué debes verificar primero con el área de TI / Hosting de tu empresa

Antes de subir nada, confirma estos 5 puntos:

1. **Tipo de hosting**:
   - **Hosting compartido con cPanel / Plesk**: verifica que incluya la herramienta **"Setup Python App"** (Phusion Passenger).
   - **VPS / Servidor Linux (Ubuntu, Debian, CentOS/AlmaLinux)** con acceso SSH: es la opción más estable y recomendada (usa **Gunicorn + Nginx + Systemd**).
   - **Servidor Windows (IIS)**: usa **Waitress** o **IIS + reverse proxy**.
   - *(Importante: si el hosting de la empresa solo soporta PHP/HTML estático sin Python ni SSH, NO podrá ejecutar Django directamente; necesitarían un VPS, contenedor Docker o un plan con soporte Python).*
2. **Versión de Python disponible**:
   - Este proyecto usa `Django 6.1.x`, que requiere **Python 3.12 o superior**.
   - Si el hosting solo tiene Python 3.10 o 3.11, habría que bajar la dependencia a Django 5.2 LTS (`Django>=5.2,<5.3`) y probar la suite de tests antes de subir.
3. **Base de datos**:
   - En producción con múltiples usuarios simultáneos se recomienda **MySQL / MariaDB (`utf8mb4`)** (ya soportado nativamente en `core/settings.py`).
   - Deberás crear **2 bases de datos separadas** en el hosting (ej. `empresa_torneos` y `empresa_ranking_elo`) y su(s) usuario(s) con todos los privilegios.
   - *(También puede operar con las 2 bases SQLite si el volumen de tráfico concurrente es bajo y el disco del servidor es persistente).*
4. **Dominio y certificado SSL (HTTPS)**:
   - Cuando `DJANGO_DEBUG=False`, `core/settings.py` activa `SESSION_COOKIE_SECURE = True` y `CSRF_COOKIE_SECURE = True`.
   - Esto significa que **el sitio DEBE servirse por HTTPS** (con certificado SSL, por ejemplo Let's Encrypt), de lo contrario el navegador no enviará la cookie de sesión y no podrás iniciar sesión.
5. **Archivos que NO debes subir al hosting**:
   - NO subas la carpeta `env/` (el entorno virtual se crea nuevo en el servidor Linux/Windows).
   - NO subas tu `.env` local (se crea uno nuevo en el servidor con claves de producción).
   - NO subas carpetas `__pycache__/`.
   - Solo sube `db_torneos.sqlite3` y `db_ranking_elo.sqlite3` si vas a usar SQLite y quieres migrar exactamente tus datos actuales.

### 8.2 Ajustes recomendados antes de pasar a producción

1. **Agregar `CSRF_TRUSTED_ORIGINS` en `core/settings.py`** (recomendado cuando usas HTTPS detrás de Nginx/Apache/Cloudflare):
   ```python
   CSRF_TRUSTED_ORIGINS = [
       o.strip()
       for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
       if o.strip()
   ]
   ```
   Y en tu `.env` de producción:
   ```dotenv
   DJANGO_CSRF_TRUSTED_ORIGINS=https://torneos.tuempresa.cl,https://www.torneos.tuempresa.cl
   ```
2. **Archivos estáticos (`STATIC_ROOT`)**:
   - En producción (`DJANGO_DEBUG=False`), Django **no sirve** archivos estáticos (`/static/css/...`, `/static/js/...`, imágenes).
   - Debes ejecutar `python manage.py collectstatic` (genera la carpeta `staticfiles/`) y:
     - **Opción recomendada**: configurar Nginx/Apache para servir la ruta `/static/` apuntando a `<ruta_proyecto>/staticfiles/`.
     - **Alternativa sencilla (cPanel o sin configurar Nginx)**: instalar `whitenoise` (`pip install whitenoise`) y agregar `"whitenoise.middleware.WhiteNoiseMiddleware"` justo debajo de `SecurityMiddleware` en `MIDDLEWARE`.
3. **Driver MySQL (si usas `DB_ENGINE=mysql`)**:
   - Instala `mysqlclient` (`pip install mysqlclient`).
   - Si en cPanel falla la compilación de `mysqlclient`, puedes instalar `PyMySQL` (`pip install PyMySQL`) y agregar en `core/__init__.py`:
     ```python
     import pymysql
     pymysql.install_as_MySQLdb()
     ```

### 8.3 Archivo `.env` de Producción (ejemplo)

Crea un archivo `.env` en la raíz del proyecto en el servidor (con permisos restringidos `chmod 600 .env`):

```dotenv
# Generar con: python -c "import secrets; print(secrets.token_urlsafe(64))"
DJANGO_SECRET_KEY=AQUI_TU_CLAVE_LARGA_Y_ALEATORIA_DE_PRODUCCION
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=torneos.tuempresa.cl,www.torneos.tuempresa.cl
DJANGO_CSRF_TRUSTED_ORIGINS=https://torneos.tuempresa.cl,https://www.torneos.tuempresa.cl

ADMIN_SESSION_TIMEOUT_SECONDS=3600
LOGIN_MAX_ATTEMPTS=5
LOGIN_LOCKOUT_SECONDS=900

# Opción recomendada en hosting: MySQL / MariaDB (2 bases de datos separadas)
DB_ENGINE=mysql

DB_TORNEOS_NAME=empresa_zc_torneos
DB_TORNEOS_USER=empresa_zc_user
DB_TORNEOS_PASSWORD=CLAVE_SEGURA_TORNEOS
DB_TORNEOS_HOST=127.0.0.1
DB_TORNEOS_PORT=3306

DB_ELO_NAME=empresa_zc_ranking_elo
DB_ELO_USER=empresa_zc_user
DB_ELO_PASSWORD=CLAVE_SEGURA_TORNEOS
DB_ELO_HOST=127.0.0.1
DB_ELO_PORT=3306
```

---

### 8.4 Escenario A: Hosting Compartido con cPanel ("Setup Python App" / Passenger)

> El proyecto ya incluye los archivos listos para cPanel: `passenger_wsgi.py`, `requirements-cpanel.txt` (con `whitenoise` y `PyMySQL`), `core/__init__.py` (soporte automático de `PyMySQL`) y soporte de `DJANGO_CSRF_TRUSTED_ORIGINS` + `WhiteNoiseMiddleware` en `core/settings.py`.

1. **Crear las 2 bases de datos MySQL** en cPanel (*MySQL Databases*):
   - Crea `prefijo_torneos` y `prefijo_ranking_elo`.
   - Crea un usuario MySQL con contraseña fuerte y asígnale **Todos los privilegios** en ambas bases de datos.
2. **Subir el código del proyecto**:
   - Sube el proyecto (sin `env/`, sin `__pycache__/`, sin `.env` local) a una carpeta fuera de `public_html`, por ejemplo `/home/tuusuario/zona_cero/`.
3. **Configurar la aplicación Python en cPanel**:
   - Abre **Setup Python App** -> **Create Application**.
   - **Python version**: 3.12+ (la más alta compatible disponible).
   - **Application root**: `zona_cero`.
   - **Application URL**: tu dominio o subdominio (ej. `torneos.tuempresa.cl`).
   - **Application startup file**: `passenger_wsgi.py` (ya incluido en la raíz del proyecto).
   - **Application Entry point**: `application`.
   - En **Configuration files** agrega `requirements-cpanel.txt` y haz clic en **Run Pip Install**.
4. **Crear el `.env` de producción** en `/home/tuusuario/zona_cero/.env` (usando `.env.example` como base).
5. **Migrar ambas bases de datos, recopilar estáticos y crear el Admin Principal** (desde **Terminal** en cPanel, copiando primero el comando `source /home/.../bin/activate` que aparece arriba de *Setup Python App*):
   ```bash
   python manage.py migrate --database=default
   python manage.py migrate --database=ranking_elo
   python manage.py collectstatic --noinput

   python manage.py crear_admin_principal \
     --username admin \
     --email admin@tuempresa.cl \
     --nombre "Admin Principal" \
     --institucion "Zona Cero"
   ```
6. **Reiniciar la app** en cPanel (*Restart*) y verificar SSL (AutoSSL / Let's Encrypt) activo.

---

### 8.5 Escenario B: Servidor VPS Linux (Ubuntu / Debian) con Gunicorn + Nginx + SSL

Es la arquitectura estándar para empresas con servidor propio:

1. **Instalar paquetes del sistema**:
   ```bash
   sudo apt update
   sudo apt install -y python3 python3-venv python3-pip nginx mariadb-server libmariadb-dev build-essential certbot python3-certbot-nginx
   ```
2. **Crear las 2 bases de datos en MariaDB/MySQL** (`utf8mb4`):
   ```sql
   CREATE DATABASE zona_cero_torneos CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE DATABASE zona_cero_ranking_elo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'zonacero'@'localhost' IDENTIFIED BY 'CLAVE_SEGURA_AQUI';
   GRANT ALL PRIVILEGES ON zona_cero_torneos.* TO 'zonacero'@'localhost';
   GRANT ALL PRIVILEGES ON zona_cero_ranking_elo.* TO 'zonacero'@'localhost';
   FLUSH PRIVILEGES;
   ```
3. **Subir el código** (por Git o `scp`/`rsync`) a `/var/www/zona_cero`, crear entorno virtual e instalar dependencias:
   ```bash
   cd /var/www/zona_cero
   python3 -m venv env
   source env/bin/activate
   pip install -r requirements.txt gunicorn mysqlclient
   ```
4. **Crear `.env`**, correr migraciones, recopilar estáticos y crear el Admin Principal:
   ```bash
   python manage.py migrate --database=default
   python manage.py migrate --database=ranking_elo
   python manage.py collectstatic --noinput
   python manage.py check --deploy
   python manage.py crear_admin_principal --username admin --email admin@tuempresa.cl --nombre "Admin Principal" --institucion "Zona Cero"
   ```
5. **Crear servicio `systemd` para Gunicorn** (`/etc/systemd/system/zona_cero.service`):
   ```ini
   [Unit]
   Description=Gunicorn daemon for Zona Cero
   After=network.target

   [Service]
   User=www-data
   Group=www-data
   WorkingDirectory=/var/www/zona_cero
   ExecStart=/var/www/zona_cero/env/bin/gunicorn \
             --workers 3 \
             --bind unix:/run/zona_cero.sock \
             core.wsgi:application
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```
   Activar el servicio:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now zona_cero
   ```
6. **Configurar Nginx** (`/etc/nginx/sites-available/zona_cero`):
   ```nginx
   server {
       listen 80;
       server_name torneos.tuempresa.cl;

       client_max_body_size 10M;

       location /static/ {
           alias /var/www/zona_cero/staticfiles/;
       }

       location / {
           include proxy_params;
           proxy_pass http://unix:/run/zona_cero.sock;
       }
   }
   ```
   Activar sitio y emitir certificado HTTPS gratuito con Certbot:
   ```bash
   sudo ln -s /etc/nginx/sites-available/zona_cero /etc/nginx/sites-enabled/
   sudo nginx -t
   sudo systemctl reload nginx
   sudo certbot --nginx -d torneos.tuempresa.cl
   ```

---

### 8.6 Escenario C: Servidor Windows (IIS)

1. Instalar Python 3.12+ en el servidor Windows y crear el entorno virtual en `C:\inetpub\zona_cero\env`.
2. Instalar dependencias + `waitress`:
   ```powershell
   pip install -r requirements.txt waitress
   ```
3. Configurar `.env`, ejecutar las dos migraciones (`default` y `ranking_elo`) y `collectstatic`.
4. Ejecutar el servidor WSGI como servicio de Windows (usando NSSM):
   ```powershell
   C:\inetpub\zona_cero\env\Scripts\waitress-serve.exe --host=127.0.0.1 --port=8000 core.wsgi:application
   ```
5. En **IIS**, crear un sitio con certificado SSL (HTTPS), servir `/static` desde `C:\inetpub\zona_cero\staticfiles` y configurar **URL Rewrite + Application Request Routing (ARR)** como proxy inverso hacia `http://127.0.0.1:8000`.

---

### 8.7 Checklist Post-Despliegue

- [ ] `DJANGO_DEBUG=False` verificado en `.env`.
- [ ] Sitio accesible por **HTTPS** sin errores de certificado.
- [ ] Archivos CSS/JS/imágenes cargan correctamente (sin errores 404 en `/static/`).
- [ ] `/publico/` abre el **Modo Sapo** sin pedir inicio de sesión.
- [ ] `/login/` inicia sesión con el Admin Principal sin error de CSRF.
- [ ] Se puede crear un torneo, inscribir jugadores, registrar sets, imprimir planillas A4 y generar llaves ITTF actualizando ELO.
- [ ] Respaldo periódico programado para **ambas bases de datos** (`default` y `ranking_elo`).

---

## 9. Comandos Útiles, Pruebas y Mantenimiento

### Ejecutar la suite completa de pruebas automatizadas (31 pruebas)
```bash
python manage.py test torneo.tests --verbosity=2
```
Cobertura incluida:
- `test_posiciones.py`: validación de sets de tenis de mesa, round-robin Berger y desempates ITTF.
- `test_siembra_ittf.py`: siembra ITTF para 1 a 30 grupos, asignación de BYEs y separación en mitades opuestas.
- `test_elo.py`: cálculo ELO, piso 600, idempotencia, ajuste manual, depuración y reversión automática.
- `test_auth_rbac.py`: permisos por rol, aislamiento institucional, expiración de sesión admin y bloqueo por intentos fallidos.
- `test_flujos_y_seguridad.py`: flujos completos, doble BD, caja, exportación/importación segura y cero filtración en Modo Sapo.
- `test_vistas_html.py`: renderizado de panel, Modo Sapo, perfil, escape XSS, CSRF e impresión A4 (todos y por grupo).

### Respaldo manual de bases de datos (MySQL)
```bash
mysqldump -u zonacero -p zona_cero_torneos > backup_torneos_$(date +%F).sql
mysqldump -u zonacero -p zona_cero_ranking_elo > backup_elo_$(date +%F).sql
```
