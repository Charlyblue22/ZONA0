"""Vistas y endpoints API para inscripciones rápidas, estados de pago y asignación manual de grupo."""

from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from torneo.models import Inscripcion, PerfilUsuario, RolUsuario, Torneo
from torneo.permissions import can_manage_torneo, can_operate_torneo, require_roles
from torneo.services.elo import consultar_elo_actual
from torneo.views.helpers import (
    get_torneo_or_404,
    parse_json_body,
    serialize_inscripcion,
)

MAX_JUGADORES_POR_GRUPO = 3
MAX_JUGADORES_TODOS_CONTRA_TODOS = 10


@require_http_methods(["GET", "POST"])
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_inscripciones_list_create(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)

    if request.method == "GET":
        if not can_operate_torneo(request.user, torneo):
            return JsonResponse(
                {"ok": False, "error": "No tienes acceso a este torneo."}, status=403
            )
        es_adm = can_manage_torneo(request.user, torneo)
        inscripciones = torneo.inscripciones.all().order_by("grupo_numero", "orden_en_grupo", "id")
        return JsonResponse(
            {
                "ok": True,
                "inscripciones": [
                    serialize_inscripcion(i, include_pago=es_adm) for i in inscripciones
                ],
            }
        )

    # POST: solo admins inscriben jugadores y gestionan pagos
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "Solo administradores pueden registrar inscripciones."},
            status=403,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    nombre = str(data.get("nombre_jugador") or "").strip()[:150]
    if not nombre:
        return JsonResponse(
            {"ok": False, "error": "El nombre del jugador es obligatorio."}, status=400
        )

    if torneo.inscripciones.filter(nombre_jugador__iexact=nombre).exists():
        return JsonResponse(
            {"ok": False, "error": "Ese jugador ya está inscrito en este torneo."},
            status=400,
        )

    if (
        torneo.modo == Torneo.Modo.TODOS_CONTRA_TODOS
        and torneo.inscripciones.count() >= MAX_JUGADORES_TODOS_CONTRA_TODOS
    ):
        return JsonResponse(
            {
                "ok": False,
                "error": "El modo Todos contra Todos admite un máximo de 10 jugadores.",
            },
            status=400,
        )

    club = str(data.get("club") or "").strip()[:120]
    estado_pago = data.get("estado_pago", Inscripcion.EstadoPago.PENDIENTE)
    if estado_pago not in set(Inscripcion.EstadoPago.values):
        return JsonResponse(
            {"ok": False, "error": "Estado de pago inválido."}, status=400
        )

    monto_pagado = data.get("monto_pagado")
    if monto_pagado in ("", None):
        monto_pagado = None
    else:
        try:
            monto_pagado = int(monto_pagado)
            if monto_pagado < 0:
                raise ValueError
        except (TypeError, ValueError):
            return JsonResponse(
                {"ok": False, "error": "Monto pagado inválido."}, status=400
            )

    grupo_numero = data.get("grupo_numero")
    if grupo_numero in ("", None):
        grupo_numero = None
    else:
        try:
            grupo_numero = int(grupo_numero)
        except (TypeError, ValueError):
            return JsonResponse(
                {"ok": False, "error": "Número de grupo inválido."}, status=400
            )
        if not (1 <= grupo_numero <= torneo.cantidad_grupos):
            return JsonResponse(
                {
                    "ok": False,
                    "error": f"El grupo debe estar entre 1 y {torneo.cantidad_grupos}.",
                },
                status=400,
            )
        if torneo.modo == Torneo.Modo.GRUPOS:
            actuales = torneo.inscripciones.filter(grupo_numero=grupo_numero).count()
            if actuales >= MAX_JUGADORES_POR_GRUPO:
                return JsonResponse(
                    {
                        "ok": False,
                        "error": f"El Grupo {grupo_numero} ya alcanzó el máximo de 3 jugadores.",
                    },
                    status=400,
                )

    # Vincular automáticamente si coincide un jugador registrado
    jugador_user = None
    perfil_match = PerfilUsuario.objects.filter(
        rol=RolUsuario.JUGADOR, nombre_completo__iexact=nombre
    ).select_related("user").first()
    if perfil_match:
        jugador_user = perfil_match.user
        if not club and perfil_match.club:
            club = perfil_match.club

    seed_elo = consultar_elo_actual(torneo.institucion, torneo.categoria, nombre)
    orden = (
        torneo.inscripciones.filter(grupo_numero=grupo_numero).count() + 1
        if grupo_numero
        else 0
    )

    try:
        ins = Inscripcion.objects.create(
            torneo=torneo,
            jugador_user=jugador_user,
            nombre_jugador=nombre,
            club=club,
            estado_pago=estado_pago,
            monto_pagado=monto_pagado,
            grupo_numero=grupo_numero,
            orden_en_grupo=orden,
            seed_elo=seed_elo,
        )
    except IntegrityError:
        return JsonResponse(
            {"ok": False, "error": "Ese jugador ya está inscrito en este torneo."},
            status=400,
        )

    return JsonResponse(
        {"ok": True, "inscripcion": serialize_inscripcion(ins, include_pago=True)},
        status=201,
    )


@require_http_methods(["PATCH", "PUT", "DELETE"])
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_inscripcion_update_delete(request, torneo_id: int, inscripcion_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para modificar inscripciones."},
            status=403,
        )

    ins = get_object_or_404(Inscripcion, pk=inscripcion_id, torneo=torneo)

    if request.method == "DELETE":
        ins.delete()
        return JsonResponse({"ok": True, "mensaje": "Inscripción eliminada."})

    data, err = parse_json_body(request)
    if err:
        return err

    if "nombre_jugador" in data:
        nuevo_nombre = str(data["nombre_jugador"] or "").strip()[:150]
        if not nuevo_nombre:
            return JsonResponse(
                {"ok": False, "error": "El nombre del jugador no puede estar vacío."},
                status=400,
            )
        if (
            torneo.inscripciones.filter(nombre_jugador__iexact=nuevo_nombre)
            .exclude(pk=ins.pk)
            .exists()
        ):
            return JsonResponse(
                {"ok": False, "error": "Ya existe otro inscrito con ese nombre."},
                status=400,
            )
        ins.nombre_jugador = nuevo_nombre

    if "club" in data:
        ins.club = str(data["club"] or "").strip()[:120]

    if "estado_pago" in data:
        ep = data["estado_pago"]
        if ep not in set(Inscripcion.EstadoPago.values):
            return JsonResponse(
                {"ok": False, "error": "Estado de pago inválido."}, status=400
            )
        ins.estado_pago = ep

    if "monto_pagado" in data:
        mp = data["monto_pagado"]
        if mp in ("", None):
            ins.monto_pagado = None
        else:
            try:
                mp_int = int(mp)
                if mp_int < 0:
                    raise ValueError
                ins.monto_pagado = mp_int
            except (TypeError, ValueError):
                return JsonResponse(
                    {"ok": False, "error": "Monto pagado inválido."}, status=400
                )

    if "grupo_numero" in data:
        g_raw = data["grupo_numero"]
        if g_raw in ("", None, 0):
            ins.grupo_numero = None
            ins.orden_en_grupo = 0
        else:
            try:
                g_num = int(g_raw)
            except (TypeError, ValueError):
                return JsonResponse(
                    {"ok": False, "error": "Número de grupo inválido."}, status=400
                )
            if not (1 <= g_num <= torneo.cantidad_grupos):
                return JsonResponse(
                    {
                        "ok": False,
                        "error": f"El grupo debe estar entre 1 y {torneo.cantidad_grupos}.",
                    },
                    status=400,
                )
            if torneo.modo == Torneo.Modo.GRUPOS:
                ocupados = (
                    torneo.inscripciones.filter(grupo_numero=g_num)
                    .exclude(pk=ins.pk)
                    .count()
                )
                if ocupados >= MAX_JUGADORES_POR_GRUPO:
                    return JsonResponse(
                        {
                            "ok": False,
                            "error": f"El Grupo {g_num} ya tiene el máximo de 3 jugadores.",
                        },
                        status=400,
                    )
            ins.grupo_numero = g_num
            ins.orden_en_grupo = (
                torneo.inscripciones.filter(grupo_numero=g_num)
                .exclude(pk=ins.pk)
                .count()
                + 1
            )

    ins.save()
    return JsonResponse(
        {"ok": True, "inscripcion": serialize_inscripcion(ins, include_pago=True)}
    )
