"""Vistas y endpoints API para Caja ($5.000 CLP por defecto) e Historial de torneos archivados."""

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from torneo.models import MovimientoCaja, RolUsuario, Torneo
from torneo.permissions import (
    can_manage_torneo,
    require_roles,
    torneos_visibles_para_usuario,
)
from torneo.services.caja import calcular_resumen_caja
from torneo.services.elo import revertir_elo_torneo
from torneo.views.grupos import _construir_resumen_grupos
from torneo.views.helpers import (
    get_torneo_or_404,
    parse_json_body,
    serialize_inscripcion,
    serialize_torneo,
)
from torneo.views.llaves import _serializar_cuadro_llaves


@require_GET
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_caja_detalle(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para acceder a la caja de este torneo."},
            status=403,
        )
    resumen = calcular_resumen_caja(torneo)
    movimientos = [
        {
            "id": m.id,
            "tipo": m.tipo,
            "tipo_display": m.get_tipo_display(),
            "concepto": m.concepto,
            "monto": m.monto,
            "creado_en": m.creado_en.isoformat(),
        }
        for m in torneo.movimientos_caja.all()
    ]
    inscritos = [
        serialize_inscripcion(i, include_pago=True)
        for i in torneo.inscripciones.all().order_by("nombre_jugador")
    ]
    return JsonResponse(
        {
            "ok": True,
            "resumen": resumen,
            "movimientos": movimientos,
            "inscritos": inscritos,
        }
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_caja_cuota(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para editar la cuota."}, status=403
        )
    data, err = parse_json_body(request)
    if err:
        return err
    try:
        cuota = int(data.get("cuota_inscripcion"))
        if cuota < 0:
            raise ValueError
    except (TypeError, ValueError):
        return JsonResponse(
            {"ok": False, "error": "Cuota de inscripción inválida."}, status=400
        )

    torneo.cuota_inscripcion = cuota
    torneo.save(update_fields=["cuota_inscripcion"])
    return JsonResponse({"ok": True, "resumen": calcular_resumen_caja(torneo)})


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_caja_movimiento_crear(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para registrar movimientos."},
            status=403,
        )
    data, err = parse_json_body(request)
    if err:
        return err

    tipo = data.get("tipo", MovimientoCaja.Tipo.PREMIO)
    if tipo not in set(MovimientoCaja.Tipo.values):
        return JsonResponse({"ok": False, "error": "Tipo de movimiento inválido."}, status=400)
    concepto = str(data.get("concepto") or "").strip()[:160]
    if not concepto:
        return JsonResponse({"ok": False, "error": "El concepto es obligatorio."}, status=400)
    try:
        monto = int(data.get("monto"))
        if monto <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return JsonResponse(
            {"ok": False, "error": "El monto debe ser un entero positivo."}, status=400
        )

    mov = MovimientoCaja.objects.create(
        torneo=torneo,
        tipo=tipo,
        concepto=concepto,
        monto=monto,
        registrado_por=request.user,
    )
    return JsonResponse(
        {
            "ok": True,
            "movimiento": {
                "id": mov.id,
                "tipo": mov.tipo,
                "tipo_display": mov.get_tipo_display(),
                "concepto": mov.concepto,
                "monto": mov.monto,
                "creado_en": mov.creado_en.isoformat(),
            },
            "resumen": calcular_resumen_caja(torneo),
        },
        status=201,
    )


@require_http_methods(["DELETE"])
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_caja_movimiento_eliminar(request, torneo_id: int, mov_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos sobre esta caja."}, status=403
        )
    mov = get_object_or_404(MovimientoCaja, pk=mov_id, torneo=torneo)
    mov.delete()
    return JsonResponse({"ok": True, "resumen": calcular_resumen_caja(torneo)})


@require_GET
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_historial_torneos(request):
    """Lista torneos archivados visibles con podio y resumen de caja."""
    archivados = torneos_visibles_para_usuario(request.user).filter(
        estado=Torneo.Estado.ARCHIVADO
    )
    items = []
    for t in archivados:
        items.append(
            {
                **serialize_torneo(t, include_admin_meta=True),
                "caja": calcular_resumen_caja(t),
            }
        )
    return JsonResponse({"ok": True, "historial": items})


@require_GET
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_historial_detalle(request, torneo_id: int):
    """Detalle completo de un torneo archivado (podio, caja, inscritos, grupos y llaves)."""
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para ver este torneo."}, status=403
        )
    return JsonResponse(
        {
            "ok": True,
            "torneo": serialize_torneo(torneo, include_admin_meta=True),
            "caja": calcular_resumen_caja(torneo),
            "inscritos": [
                serialize_inscripcion(i, include_pago=True)
                for i in torneo.inscripciones.all()
            ],
            "grupos": _construir_resumen_grupos(torneo),
            "llaves": _serializar_cuadro_llaves(torneo, include_arbitro=True),
        }
    )


@require_http_methods(["DELETE"])
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_historial_borrar(request, torneo_id: int):
    """
    Elimina un torneo del historial validando propiedad/institución y revertiendo
    automáticamente su impacto en Ranking ELO.
    """
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No puedes borrar un torneo de otra institución o ajeno."},
            status=403,
        )
    if torneo.estado != Torneo.Estado.ARCHIVADO:
        return JsonResponse(
            {"ok": False, "error": "Solo se pueden borrar desde historial torneos archivados."},
            status=400,
        )
    revertidos = revertir_elo_torneo(torneo.id, actor_user_id=request.user.id)
    torneo.delete()
    return JsonResponse(
        {
            "ok": True,
            "mensaje": "Torneo archivado eliminado y ELO revertido correctamente.",
            "elo_revertidos": revertidos,
        }
    )
