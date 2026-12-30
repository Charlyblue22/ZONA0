"""Vistas y endpoints API para Grupos, Todos contra Todos, Mesas con luces e impresión A4."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from torneo.models import (
    EstadoPartido,
    Inscripcion,
    PartidoGrupo,
    PartidoLlave,
    RolUsuario,
    Torneo,
)
from torneo.permissions import can_manage_torneo, can_operate_torneo, require_roles
from torneo.services.posiciones import (
    calcular_posiciones,
    evaluar_sets_partido,
    generar_emparejamientos_round_robin,
)
from torneo.views.helpers import (
    get_torneo_or_404,
    parse_json_body,
    serialize_inscripcion,
    serialize_partido_grupo,
)

User = get_user_model()


def sincronizar_partidos_grupos_auto(torneo: Torneo) -> int:
    """
    Sincroniza y crea automáticamente los partidos de cada grupo (o Todos contra Todos)
    sin requerir pulsar un botón manual de generación.
    - Conserva resultados de partidos existentes cuyos jugadores siguen en el grupo.
    - Limpia partidos huérfanos si un jugador fue movido fuera del grupo.
    - Crea automáticamente todos los cruces round-robin faltantes cuando hay >= 2 jugadores.
    """
    creados = 0
    with transaction.atomic():
        if torneo.modo == Torneo.Modo.TODOS_CONTRA_TODOS:
            inscritos = list(torneo.inscripciones.all().order_by("id"))
            ids_actuales = [i.id for i in inscritos]
            ids_set = set(ids_actuales)
            existentes_qs = list(torneo.partidos_grupo.filter(es_todos_contra_todos=True))
            pares_existentes = set()
            for p in existentes_qs:
                if p.jugador1_id not in ids_set or p.jugador2_id not in ids_set:
                    p.delete()
                else:
                    pares_existentes.add(tuple(sorted((p.jugador1_id, p.jugador2_id))))

            if 2 <= len(ids_actuales) <= 10:
                pares = generar_emparejamientos_round_robin(ids_actuales)
                orden = len(pares_existentes) + 1
                for j1_id, j2_id in pares:
                    clave = tuple(sorted((j1_id, j2_id)))
                    if clave in pares_existentes:
                        continue
                    PartidoGrupo.objects.create(
                        torneo=torneo,
                        grupo_numero=1,
                        es_todos_contra_todos=True,
                        orden_partido=orden,
                        jugador1_id=j1_id,
                        jugador2_id=j2_id,
                    )
                    pares_existentes.add(clave)
                    orden += 1
                    creados += 1
            return creados

        # Modalidad GRUPOS
        inscripciones = list(
            torneo.inscripciones.filter(grupo_numero__isnull=False).order_by(
                "grupo_numero", "orden_en_grupo", "id"
            )
        )
        por_grupo: dict[int, list[int]] = {}
        for ins in inscripciones:
            por_grupo.setdefault(ins.grupo_numero, []).append(ins.id)

        partidos_actuales = list(
            torneo.partidos_grupo.filter(es_todos_contra_todos=False)
        )
        existentes_por_grupo: dict[int, set[tuple[int, int]]] = {}
        for p in partidos_actuales:
            ids_g = set(por_grupo.get(p.grupo_numero, []))
            if p.jugador1_id not in ids_g or p.jugador2_id not in ids_g:
                p.delete()
            else:
                existentes_por_grupo.setdefault(p.grupo_numero, set()).add(
                    tuple(sorted((p.jugador1_id, p.jugador2_id)))
                )

        for g_num, ids_g in por_grupo.items():
            if len(ids_g) < 2:
                continue
            pares_ex = existentes_por_grupo.setdefault(g_num, set())
            pares = generar_emparejamientos_round_robin(ids_g)
            orden = len(pares_ex) + 1
            for j1_id, j2_id in pares:
                clave = tuple(sorted((j1_id, j2_id)))
                if clave in pares_ex:
                    continue
                PartidoGrupo.objects.create(
                    torneo=torneo,
                    grupo_numero=g_num,
                    es_todos_contra_todos=False,
                    orden_partido=orden,
                    jugador1_id=j1_id,
                    jugador2_id=j2_id,
                )
                pares_ex.add(clave)
                orden += 1
                creados += 1

    return creados


def _construir_resumen_grupos(torneo: Torneo) -> dict:
    """Arma la estructura completa de grupos (o Todos contra Todos) con tablas y estado."""
    inscripciones = list(
        torneo.inscripciones.all().order_by("grupo_numero", "orden_en_grupo", "id")
    )
    partidos = list(
        torneo.partidos_grupo.select_related(
            "jugador1", "jugador2", "ganador", "arbitro", "arbitro__perfil"
        ).order_by("grupo_numero", "orden_partido", "id")
    )

    if torneo.modo == Torneo.Modo.TODOS_CONTRA_TODOS:
        jugs_dict = [
            {
                "id": i.id,
                "nombre_jugador": i.nombre_jugador,
                "club": i.club,
                "seed_elo": i.seed_elo,
            }
            for i in inscripciones
        ]
        parts_dict = [
            {
                "jugador1_id": p.jugador1_id,
                "jugador2_id": p.jugador2_id,
                "ganador_id": p.ganador_id,
                "sets_j1": p.sets_j1,
                "sets_j2": p.sets_j2,
                "puntos_j1": p.puntos_j1,
                "puntos_j2": p.puntos_j2,
                "estado": p.estado,
            }
            for p in partidos
            if p.es_todos_contra_todos
        ]
        tabla = [f.to_dict() for f in calcular_posiciones(jugs_dict, parts_dict)]
        parts_tct = [p for p in partidos if p.es_todos_contra_todos]
        estado_grupo = _estado_luz_grupo(parts_tct)
        mesa_grp = next((p.mesa for p in parts_tct if p.mesa is not None), None)
        arb_grp = next((p.arbitro_id for p in parts_tct if p.arbitro_id is not None), None)
        return {
            "modo": torneo.modo,
            "grupos": [
                {
                    "grupo_numero": 1,
                    "titulo": "Todos contra Todos",
                    "es_todos_contra_todos": True,
                    "estado_luz": estado_grupo,
                    "mesa_asignada": mesa_grp,
                    "arbitro_asignado_id": arb_grp,
                    "jugadores": [serialize_inscripcion(i, include_pago=False) for i in inscripciones],
                    "partidos": [serialize_partido_grupo(p) for p in parts_tct],
                    "posiciones": tabla,
                }
            ],
            "sin_grupo": [],
        }

    grupos_data = []
    sin_grupo = [
        serialize_inscripcion(i, include_pago=False)
        for i in inscripciones
        if i.grupo_numero is None
    ]

    for g in range(1, torneo.cantidad_grupos + 1):
        jugs_g = [i for i in inscripciones if i.grupo_numero == g]
        parts_g = [p for p in partidos if p.grupo_numero == g and not p.es_todos_contra_todos]
        if not jugs_g and not parts_g:
            continue
        jugs_dict = [
            {
                "id": i.id,
                "nombre_jugador": i.nombre_jugador,
                "club": i.club,
                "seed_elo": i.seed_elo,
            }
            for i in jugs_g
        ]
        parts_dict = [
            {
                "jugador1_id": p.jugador1_id,
                "jugador2_id": p.jugador2_id,
                "ganador_id": p.ganador_id,
                "sets_j1": p.sets_j1,
                "sets_j2": p.sets_j2,
                "puntos_j1": p.puntos_j1,
                "puntos_j2": p.puntos_j2,
                "estado": p.estado,
            }
            for p in parts_g
        ]
        tabla = [f.to_dict() for f in calcular_posiciones(jugs_dict, parts_dict)]
        mesa_grp = next((p.mesa for p in parts_g if p.mesa is not None), None)
        arb_grp = next((p.arbitro_id for p in parts_g if p.arbitro_id is not None), None)
        grupos_data.append(
            {
                "grupo_numero": g,
                "titulo": f"Grupo {g}",
                "es_todos_contra_todos": False,
                "estado_luz": _estado_luz_grupo(parts_g),
                "mesa_asignada": mesa_grp,
                "arbitro_asignado_id": arb_grp,
                "jugadores": [serialize_inscripcion(i, include_pago=False) for i in jugs_g],
                "partidos": [serialize_partido_grupo(p) for p in parts_g],
                "posiciones": tabla,
            }
        )

    return {
        "modo": torneo.modo,
        "grupos": grupos_data,
        "sin_grupo": sin_grupo,
    }


def _estado_luz_grupo(partidos: list[PartidoGrupo]) -> str:
    if not partidos:
        return "SIN_PARTIDOS"
    estados = {p.estado for p in partidos}
    if estados == {EstadoPartido.TERMINADO}:
        return "TERMINADO"
    if EstadoPartido.EN_PROCESO in estados or (
        EstadoPartido.TERMINADO in estados and EstadoPartido.POR_COMENZAR in estados
    ):
        return "EN_PROCESO"
    return "POR_COMENZAR"


@require_GET
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_grupos_detalle(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para operar este torneo."},
            status=403,
        )
    # Auto-sincroniza los partidos de todos los grupos con >=2 jugadores sin pulsar botón
    sincronizar_partidos_grupos_auto(torneo)
    resumen = _construir_resumen_grupos(torneo)
    arbitros = [
        {
            "id": u.id,
            "nombre": u.perfil.display_name if hasattr(u, "perfil") else u.username,
        }
        for u in torneo.arbitros_asignados.select_related("perfil")
    ]
    return JsonResponse(
        {
            "ok": True,
            "torneo_id": torneo.id,
            "torneo_nombre": torneo.nombre,
            "torneo_categoria": torneo.categoria,
            "mejor_de_sets": torneo.mejor_de_sets,
            "cantidad_mesas": torneo.cantidad_mesas,
            "cantidad_grupos": torneo.cantidad_grupos,
            "arbitros": arbitros,
            **resumen,
        }
    )


@require_POST
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_generar_partidos_grupo(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para generar partidos."},
            status=403,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    modo_solicitado = data.get("modo")
    if modo_solicitado in set(Torneo.Modo.values) and can_manage_torneo(
        request.user, torneo
    ):
        torneo.modo = modo_solicitado
        torneo.save(update_fields=["modo"])

    regenerar = bool(data.get("regenerar", False))

    with transaction.atomic():
        if torneo.modo == Torneo.Modo.TODOS_CONTRA_TODOS:
            inscritos = list(torneo.inscripciones.all().order_by("id"))
            if not (2 <= len(inscritos) <= 10):
                return JsonResponse(
                    {
                        "ok": False,
                        "error": "El modo Todos contra Todos requiere entre 2 y 10 jugadores inscritos.",
                    },
                    status=400,
                )
            if regenerar:
                torneo.partidos_grupo.filter(es_todos_contra_todos=True).delete()

            existentes = {
                tuple(sorted((p.jugador1_id, p.jugador2_id)))
                for p in torneo.partidos_grupo.filter(es_todos_contra_todos=True)
            }
            pares = generar_emparejamientos_round_robin([i.id for i in inscritos])
            creados = 0
            orden = len(existentes) + 1
            for j1_id, j2_id in pares:
                clave = tuple(sorted((j1_id, j2_id)))
                if clave in existentes:
                    continue
                PartidoGrupo.objects.create(
                    torneo=torneo,
                    grupo_numero=1,
                    es_todos_contra_todos=True,
                    orden_partido=orden,
                    jugador1_id=j1_id,
                    jugador2_id=j2_id,
                )
                orden += 1
                creados += 1
        else:
            grupo_filtro = data.get("grupo_numero")
            grupos_a_procesar = (
                [int(grupo_filtro)]
                if grupo_filtro
                else list(range(1, torneo.cantidad_grupos + 1))
            )
            creados = 0
            for g in grupos_a_procesar:
                jugs = list(
                    torneo.inscripciones.filter(grupo_numero=g).order_by(
                        "orden_en_grupo", "id"
                    )
                )
                if len(jugs) < 2:
                    continue
                if regenerar:
                    torneo.partidos_grupo.filter(
                        grupo_numero=g, es_todos_contra_todos=False
                    ).delete()
                existentes = {
                    tuple(sorted((p.jugador1_id, p.jugador2_id)))
                    for p in torneo.partidos_grupo.filter(
                        grupo_numero=g, es_todos_contra_todos=False
                    )
                }
                pares = generar_emparejamientos_round_robin([i.id for i in jugs])
                orden = len(existentes) + 1
                for j1_id, j2_id in pares:
                    clave = tuple(sorted((j1_id, j2_id)))
                    if clave in existentes:
                        continue
                    PartidoGrupo.objects.create(
                        torneo=torneo,
                        grupo_numero=g,
                        es_todos_contra_todos=False,
                        orden_partido=orden,
                        jugador1_id=j1_id,
                        jugador2_id=j2_id,
                    )
                    orden += 1
                    creados += 1

    resumen = _construir_resumen_grupos(torneo)
    return JsonResponse({"ok": True, "creados": creados, **resumen})


@require_POST
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_partido_grupo_actualizar(request, torneo_id: int, partido_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para registrar resultados."},
            status=403,
        )

    partido = get_object_or_404(
        PartidoGrupo.objects.select_related("jugador1", "jugador2", "arbitro"),
        pk=partido_id,
        torneo=torneo,
    )
    data, err = parse_json_body(request)
    if err:
        return err

    if "mesa" in data:
        mesa_raw = data["mesa"]
        if mesa_raw in ("", None, 0):
            partido.mesa = None
        else:
            try:
                mesa = int(mesa_raw)
            except (TypeError, ValueError):
                return JsonResponse({"ok": False, "error": "Mesa inválida."}, status=400)
            if not (1 <= mesa <= torneo.cantidad_mesas):
                return JsonResponse(
                    {
                        "ok": False,
                        "error": f"La mesa debe estar entre 1 y {torneo.cantidad_mesas}.",
                    },
                    status=400,
                )
            partido.mesa = mesa

    if "arbitro_id" in data:
        arb_raw = data["arbitro_id"]
        if arb_raw in ("", None, 0):
            partido.arbitro = None
        else:
            try:
                arb_id = int(arb_raw)
            except (TypeError, ValueError):
                return JsonResponse(
                    {"ok": False, "error": "Árbitro inválido."}, status=400
                )
            if not torneo.arbitros_asignados.filter(pk=arb_id).exists():
                return JsonResponse(
                    {
                        "ok": False,
                        "error": "El árbitro seleccionado no está asignado a este torneo.",
                    },
                    status=400,
                )
            partido.arbitro_id = arb_id

    if "sets" in data:
        try:
            evaluacion = evaluar_sets_partido(
                data["sets"], mejor_de_sets=torneo.mejor_de_sets
            )
        except ValueError as exc:
            return JsonResponse({"ok": False, "error": str(exc)}, status=400)

        partido.sets_json = evaluacion["sets"]
        partido.sets_j1 = evaluacion["sets_j1"]
        partido.sets_j2 = evaluacion["sets_j2"]
        partido.puntos_j1 = evaluacion["puntos_j1"]
        partido.puntos_j2 = evaluacion["puntos_j2"]

        if evaluacion["ganador_slot"] == 1:
            partido.ganador_id = partido.jugador1_id
            partido.estado = EstadoPartido.TERMINADO
        elif evaluacion["ganador_slot"] == 2:
            partido.ganador_id = partido.jugador2_id
            partido.estado = EstadoPartido.TERMINADO
        else:
            partido.ganador = None
            if evaluacion["sets"]:
                partido.estado = EstadoPartido.EN_PROCESO
            elif "estado" not in data:
                partido.estado = EstadoPartido.POR_COMENZAR

    if "estado" in data and data["estado"] in set(EstadoPartido.values):
        nuevo_est = data["estado"]
        if nuevo_est == EstadoPartido.TERMINADO and not partido.ganador_id:
            return JsonResponse(
                {
                    "ok": False,
                    "error": "Para marcar un partido como terminado debes completar los sets hasta definir un ganador.",
                },
                status=400,
            )
        if nuevo_est != EstadoPartido.TERMINADO and not partido.ganador_id:
            partido.estado = nuevo_est

    partido.save()
    partido.refresh_from_db()
    resumen = _construir_resumen_grupos(torneo)
    return JsonResponse(
        {
            "ok": True,
            "partido": serialize_partido_grupo(partido),
            **resumen,
        }
    )


@require_POST
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_grupo_guardar_lote(request, torneo_id: int, grupo_numero: int):
    """
    Operación en lote sobre un grupo completo desde la planilla unificada:
    - `accion='asignar'`: asigna mesa y árbitro a todos los partidos del grupo.
    - `accion='iniciar'`: asigna mesa/árbitro (si vienen) e inicia los partidos pendientes del grupo.
    - `accion='guardar'` o `'finalizar'`: valida y guarda en bloque los sets de todos los partidos
      del grupo y actualiza la tabla de posiciones.
    """
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para operar este torneo."},
            status=403,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    sincronizar_partidos_grupos_auto(torneo)
    es_tct = torneo.modo == Torneo.Modo.TODOS_CONTRA_TODOS
    partidos_qs = torneo.partidos_grupo.filter(
        es_todos_contra_todos=es_tct,
        grupo_numero=1 if es_tct else grupo_numero,
    ).select_related("jugador1", "jugador2")
    partidos_map = {p.id: p for p in partidos_qs}
    if not partidos_map:
        return JsonResponse(
            {"ok": False, "error": "Este grupo aún no tiene suficientes jugadores (mínimo 2)."},
            status=400,
        )

    accion = str(data.get("accion") or "guardar").strip().lower()

    # Validar mesa y árbitro a nivel de grupo si fueron enviados
    actualizar_mesa = "mesa" in data
    mesa_val = None
    if actualizar_mesa:
        m_raw = data.get("mesa")
        if m_raw not in ("", None, 0):
            try:
                mesa_val = int(m_raw)
            except (TypeError, ValueError):
                return JsonResponse({"ok": False, "error": "Mesa inválida."}, status=400)
            if not (1 <= mesa_val <= torneo.cantidad_mesas):
                return JsonResponse(
                    {
                        "ok": False,
                        "error": f"La mesa debe estar entre 1 y {torneo.cantidad_mesas}.",
                    },
                    status=400,
                )

    actualizar_arb = "arbitro_id" in data
    arb_val = None
    if actualizar_arb:
        a_raw = data.get("arbitro_id")
        if a_raw not in ("", None, 0):
            try:
                arb_val = int(a_raw)
            except (TypeError, ValueError):
                return JsonResponse({"ok": False, "error": "Árbitro inválido."}, status=400)
            if not torneo.arbitros_asignados.filter(pk=arb_val).exists():
                return JsonResponse(
                    {
                        "ok": False,
                        "error": "El árbitro seleccionado no está asignado a este torneo.",
                    },
                    status=400,
                )

    with transaction.atomic():
        if actualizar_mesa or actualizar_arb:
            for p in partidos_map.values():
                if actualizar_mesa:
                    p.mesa = mesa_val
                if actualizar_arb:
                    p.arbitro_id = arb_val
                p.save(update_fields=["mesa", "arbitro"])

        if accion == "iniciar":
            for p in partidos_map.values():
                if p.estado == EstadoPartido.POR_COMENZAR:
                    p.estado = EstadoPartido.EN_PROCESO
                    p.save(update_fields=["estado"])
            mensaje = f"Grupo {grupo_numero} iniciado."
        elif accion == "asignar":
            mensaje = f"Mesa y árbitro asignados al Grupo {grupo_numero}."
        elif accion in {"guardar", "finalizar"}:
            partidos_payload = data.get("partidos") or []
            for item in partidos_payload:
                pid = int(item.get("id", 0))
                p = partidos_map.get(pid)
                if not p:
                    continue
                try:
                    ev = evaluar_sets_partido(
                        item.get("sets") or [], mejor_de_sets=torneo.mejor_de_sets
                    )
                except ValueError as exc:
                    return JsonResponse(
                        {
                            "ok": False,
                            "error": f"{p.jugador1.nombre_jugador} vs {p.jugador2.nombre_jugador}: {exc}",
                        },
                        status=400,
                    )
                p.sets_json = ev["sets"]
                p.sets_j1 = ev["sets_j1"]
                p.sets_j2 = ev["sets_j2"]
                p.puntos_j1 = ev["puntos_j1"]
                p.puntos_j2 = ev["puntos_j2"]
                if ev["ganador_slot"] == 1:
                    p.ganador_id = p.jugador1_id
                    p.estado = EstadoPartido.TERMINADO
                elif ev["ganador_slot"] == 2:
                    p.ganador_id = p.jugador2_id
                    p.estado = EstadoPartido.TERMINADO
                else:
                    p.ganador = None
                    if ev["sets"]:
                        p.estado = EstadoPartido.EN_PROCESO
                    elif p.estado == EstadoPartido.TERMINADO:
                        p.estado = EstadoPartido.POR_COMENZAR
                p.save()

            if accion == "finalizar":
                incompletos = [
                    p for p in partidos_map.values() if p.estado != EstadoPartido.TERMINADO
                ]
                if incompletos:
                    return JsonResponse(
                        {
                            "ok": False,
                            "error": f"Faltan {len(incompletos)} partido(s) por completar para finalizar el Grupo {grupo_numero}.",
                        },
                        status=400,
                    )
                mensaje = f"Grupo {grupo_numero} finalizado correctamente."
            else:
                mensaje = f"Resultados del Grupo {grupo_numero} guardados."
        else:
            return JsonResponse({"ok": False, "error": "Acción de grupo inválida."}, status=400)

    resumen = _construir_resumen_grupos(torneo)
    arbitros = [
        {
            "id": u.id,
            "nombre": u.perfil.display_name if hasattr(u, "perfil") else u.username,
        }
        for u in torneo.arbitros_asignados.select_related("perfil")
    ]
    return JsonResponse(
        {
            "ok": True,
            "mensaje": mensaje,
            "torneo_id": torneo.id,
            "torneo_nombre": torneo.nombre,
            "torneo_categoria": torneo.categoria,
            "mejor_de_sets": torneo.mejor_de_sets,
            "cantidad_mesas": torneo.cantidad_mesas,
            "cantidad_grupos": torneo.cantidad_grupos,
            "arbitros": arbitros,
            **resumen,
        }
    )


@require_GET
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_mesas_tablero(request, torneo_id: int):
    """Tablero en vivo de mesas (1..cantidad_mesas) + luces de estado por grupo."""
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes acceso al tablero de mesas."}, status=403
        )
    sincronizar_partidos_grupos_auto(torneo)

    partidos_g = list(
        torneo.partidos_grupo.select_related("jugador1", "jugador2", "arbitro", "arbitro__perfil")
    )
    partidos_l = list(
        torneo.partidos_llave.select_related("jugador1", "jugador2", "arbitro", "arbitro__perfil")
    )

    mesas = []
    for m in range(1, torneo.cantidad_mesas + 1):
        activos_g = [p for p in partidos_g if p.mesa == m and p.estado == EstadoPartido.EN_PROCESO]
        activos_l = [p for p in partidos_l if p.mesa == m and p.estado == EstadoPartido.EN_PROCESO]
        pend_g = [p for p in partidos_g if p.mesa == m and p.estado == EstadoPartido.POR_COMENZAR]
        pend_l = [p for p in partidos_l if p.mesa == m and p.estado == EstadoPartido.POR_COMENZAR]

        actual = None
        estado_mesa = "LIBRE"
        if activos_l:
            p = activos_l[0]
            estado_mesa = "EN_JUEGO"
            actual = {
                "origen": p.ronda_nombre,
                "j1": p.jugador1.nombre_jugador if p.jugador1 else "",
                "j2": p.jugador2.nombre_jugador if p.jugador2 else "",
                "marcador": f"{p.sets_j1}-{p.sets_j2}",
            }
        elif activos_g:
            p = activos_g[0]
            estado_mesa = "EN_JUEGO"
            actual = {
                "origen": "TCT" if p.es_todos_contra_todos else f"Grupo {p.grupo_numero}",
                "j1": p.jugador1.nombre_jugador,
                "j2": p.jugador2.nombre_jugador,
                "marcador": f"{p.sets_j1}-{p.sets_j2}",
            }
        elif pend_l or pend_g:
            p = pend_l[0] if pend_l else pend_g[0]
            estado_mesa = "ASIGNADA"
            origen = (
                p.ronda_nombre
                if isinstance(p, PartidoLlave)
                else ("TCT" if p.es_todos_contra_todos else f"Grupo {p.grupo_numero}")
            )
            actual = {
                "origen": origen,
                "j1": p.jugador1.nombre_jugador if p.jugador1 else "",
                "j2": p.jugador2.nombre_jugador if p.jugador2 else "",
                "marcador": "0-0",
            }

        mesas.append(
            {
                "mesa": m,
                "estado": estado_mesa,
                "partido_actual": actual,
                "en_cola": len(pend_g) + len(pend_l),
            }
        )

    resumen = _construir_resumen_grupos(torneo)
    luces_grupos = [
        {
            "grupo_numero": g["grupo_numero"],
            "titulo": g["titulo"],
            "estado_luz": g["estado_luz"],
            "terminados": sum(
                1 for p in g["partidos"] if p["estado"] == EstadoPartido.TERMINADO
            ),
            "total": len(g["partidos"]),
        }
        for g in resumen["grupos"]
    ]

    return JsonResponse(
        {"ok": True, "mesas": mesas, "luces_grupos": luces_grupos}
    )


@require_GET
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
)
def imprimir_grupos_a4(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return redirect("torneo:panel_principal")
    sincronizar_partidos_grupos_auto(torneo)
    resumen = _construir_resumen_grupos(torneo)
    todos_grupos = resumen["grupos"]
    grupos = list(todos_grupos)
    grupo_seleccionado = None
    grupo_param = request.GET.get("grupo")
    if grupo_param:
        try:
            g_num = int(grupo_param)
            filtrados = [g for g in todos_grupos if g["grupo_numero"] == g_num]
            if filtrados:
                grupos = filtrados
                grupo_seleccionado = g_num
        except ValueError:
            pass

    for g in grupos:
        g["tiene_resultados"] = any(
            p.get("estado") == EstadoPartido.TERMINADO for p in g.get("partidos", [])
        )
        g["es_planilla_ancha"] = len(g.get("partidos", [])) > 6

    grupos_paginas = [grupos[i : i + 4] for i in range(0, len(grupos), 4)]

    return render(
        request,
        "torneo/imprimir_grupos_a4.html",
        {
            "torneo": torneo,
            "grupos": grupos,
            "grupos_paginas": grupos_paginas,
            "todos_grupos": todos_grupos,
            "grupo_seleccionado": grupo_seleccionado,
            "rango_sets": range(1, torneo.mejor_de_sets + 1),
            "colspan_partidos": torneo.mejor_de_sets + 2,
        },
    )
