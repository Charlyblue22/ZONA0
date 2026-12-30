"""Endpoints API de gestión de Ranking ELO (BD separada `ranking_elo`)."""

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from ranking_elo.models import HistorialElo, PerfilElo
from torneo.models import RolUsuario
from torneo.permissions import (
    can_manage_institucion,
    can_manage_torneo,
    get_perfil,
    is_main_admin,
    require_roles,
)
from torneo.services.elo import (
    ajuste_manual_elo,
    depurar_elo_institucion,
    sincronizar_elo_torneo,
)
from torneo.views.helpers import get_torneo_or_404, parse_json_body


@require_GET
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    RolUsuario.JUGADOR,
    api=True,
)
def api_elo_ranking(request):
    perfil_user = get_perfil(request.user)
    institucion = (request.GET.get("institucion") or "").strip()
    categoria = (request.GET.get("categoria") or "").strip()

    qs = PerfilElo.objects.using("ranking_elo").all()
    if perfil_user and perfil_user.rol == RolUsuario.ADMIN_INSTITUCION and not institucion:
        if perfil_user.institucion.strip():
            institucion = perfil_user.institucion.strip()

    if institucion:
        qs = qs.filter(institucion__iexact=institucion)
    if categoria:
        qs = qs.filter(categoria__iexact=categoria)

    qs = qs.order_by("-elo_actual", "jugador_nombre")

    instituciones = list(
        PerfilElo.objects.using("ranking_elo")
        .values_list("institucion", flat=True)
        .distinct()
        .order_by("institucion")
    )
    categorias_qs = PerfilElo.objects.using("ranking_elo").all()
    if institucion:
        categorias_qs = categorias_qs.filter(institucion__iexact=institucion)
    categorias = list(
        categorias_qs.values_list("categoria", flat=True)
        .distinct()
        .order_by("categoria")
    )

    perfiles = [
        {
            "id": p.id,
            "institucion": p.institucion,
            "categoria": p.categoria,
            "jugador_nombre": p.jugador_nombre,
            "club": p.club,
            "elo_actual": p.elo_actual,
            "max_elo": p.max_elo,
            "partidos_jugados": p.partidos_jugados,
            "victorias": p.victorias,
            "derrotas": p.derrotas,
        }
        for p in qs
    ]

    return JsonResponse(
        {
            "ok": True,
            "instituciones": instituciones,
            "categorias": categorias,
            "filtro": {"institucion": institucion, "categoria": categoria},
            "ranking": perfiles,
        }
    )


@require_GET
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    RolUsuario.JUGADOR,
    api=True,
)
def api_elo_historial_perfil(request, perfil_id: int):
    perfil_elo = get_object_or_404(
        PerfilElo.objects.using("ranking_elo"), pk=perfil_id
    )
    eventos = (
        HistorialElo.objects.using("ranking_elo")
        .filter(perfil=perfil_elo)
        .order_by("-creado_en", "-id")[:100]
    )
    return JsonResponse(
        {
            "ok": True,
            "perfil": {
                "id": perfil_elo.id,
                "institucion": perfil_elo.institucion,
                "categoria": perfil_elo.categoria,
                "jugador_nombre": perfil_elo.jugador_nombre,
                "club": perfil_elo.club,
                "elo_actual": perfil_elo.elo_actual,
                "max_elo": perfil_elo.max_elo,
                "partidos_jugados": perfil_elo.partidos_jugados,
                "victorias": perfil_elo.victorias,
                "derrotas": perfil_elo.derrotas,
            },
            "historial": [
                {
                    "id": e.id,
                    "tipo": e.tipo,
                    "tipo_display": e.get_tipo_display(),
                    "torneo_nombre": e.torneo_nombre,
                    "rival_nombre": e.rival_nombre,
                    "resultado": e.resultado,
                    "elo_anterior": e.elo_anterior,
                    "delta": e.delta,
                    "elo_nuevo": e.elo_nuevo,
                    "factor_k": e.factor_k,
                    "motivo": e.motivo,
                    "revertido": e.revertido,
                    "creado_en": e.creado_en.isoformat(),
                }
                for e in eventos
            ],
        }
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_elo_ajuste_manual(request, perfil_id: int):
    perfil_elo = get_object_or_404(
        PerfilElo.objects.using("ranking_elo"), pk=perfil_id
    )
    if not can_manage_institucion(request.user, perfil_elo.institucion):
        return JsonResponse(
            {
                "ok": False,
                "error": "No tienes permisos para ajustar ELO de otra institución.",
            },
            status=403,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    modo = data.get("modo", "delta")
    if modo not in {"delta", "absoluto"}:
        return JsonResponse({"ok": False, "error": "Modo de ajuste inválido."}, status=400)
    try:
        valor = int(data.get("valor"))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "Valor numérico inválido."}, status=400)
    motivo = str(data.get("motivo") or "Ajuste manual").strip()

    ev = ajuste_manual_elo(
        perfil=perfil_elo,
        valor=valor,
        motivo=motivo,
        actor_user_id=request.user.id,
        modo=modo,
    )
    perfil_elo.refresh_from_db(using="ranking_elo")
    return JsonResponse(
        {
            "ok": True,
            "elo_actual": perfil_elo.elo_actual,
            "delta": ev.delta,
            "mensaje": f"ELO actualizado a {perfil_elo.elo_actual}.",
        }
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_elo_sincronizar_torneo(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para sincronizar este torneo."},
            status=403,
        )
    aplicados = sincronizar_elo_torneo(torneo, actor_user_id=request.user.id)
    return JsonResponse(
        {
            "ok": True,
            "aplicados": aplicados,
            "mensaje": f"Sincronización completada ({aplicados} partidos de llave puntuados).",
        }
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_elo_depurar(request):
    data, err = parse_json_body(request)
    if err:
        return err

    perfil_user = get_perfil(request.user)
    institucion = str(data.get("institucion") or "").strip()
    if not is_main_admin(request.user):
        institucion = perfil_user.institucion.strip()
    if not institucion:
        return JsonResponse(
            {"ok": False, "error": "Debes especificar la institución a depurar."},
            status=400,
        )
    if not can_manage_institucion(request.user, institucion):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para depurar esa institución."},
            status=403,
        )
    categoria = str(data.get("categoria") or "").strip() or None
    res = depurar_elo_institucion(institucion, categoria=categoria)
    return JsonResponse(
        {
            "ok": True,
            **res,
            "mensaje": (
                f"Depuración completada: {res['recalculados']} perfiles recalculados, "
                f"{res['eliminados']} huérfanos eliminados."
            ),
        }
    )
