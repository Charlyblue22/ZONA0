"""Vistas y endpoints API para gestión de torneos, permisos compartidos y árbitros."""

from datetime import date

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from torneo.models import RolUsuario, Torneo
from torneo.permissions import (
    can_manage_torneo,
    can_operate_torneo,
    can_share_torneo,
    get_perfil,
    is_main_admin,
    require_roles,
    torneos_visibles_para_usuario,
)
from torneo.services.elo import revertir_elo_torneo, sincronizar_elo_torneo
from torneo.views.helpers import (
    get_torneo_or_404,
    parse_json_body,
    serialize_torneo,
)

User = get_user_model()


def panel_principal(request):
    """Entrada principal según rol autenticado (o Modo Sapo si es espectador)."""
    if not request.user.is_authenticated:
        return redirect("torneo:publico_inicio")
    perfil = get_perfil(request.user)
    if not perfil:
        return redirect("torneo:publico_inicio")
    if perfil.rol == RolUsuario.JUGADOR:
        return redirect("torneo:mi_perfil")

    torneos = torneos_visibles_para_usuario(request.user).order_by("-fecha", "-id")
    torneo_activo = (
        torneos.filter(estado=Torneo.Estado.ACTIVO).first() or torneos.first()
    )
    admins_disponibles = User.objects.filter(
        perfil__rol__in=[RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION],
        is_active=True,
    ).select_related("perfil")
    arbitros_disponibles = User.objects.filter(
        perfil__rol=RolUsuario.ARBITRO, is_active=True
    ).select_related("perfil")

    return render(
        request,
        "torneo/panel.html",
        {
            "torneos": torneos,
            "torneo_activo": torneo_activo,
            "admins_disponibles": admins_disponibles,
            "arbitros_disponibles": arbitros_disponibles,
        },
    )


@require_http_methods(["GET", "POST"])
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_torneos_list_create(request):
    perfil = get_perfil(request.user)
    if request.method == "GET":
        estado = request.GET.get("estado")
        qs = torneos_visibles_para_usuario(request.user)
        if estado in set(Torneo.Estado.values):
            qs = qs.filter(estado=estado)
        es_adm = perfil.es_admin
        return JsonResponse(
            {
                "ok": True,
                "torneos": [serialize_torneo(t, include_admin_meta=es_adm) for t in qs],
            }
        )

    # POST: solo admins crean torneos
    if not perfil.es_admin:
        return JsonResponse(
            {"ok": False, "error": "Solo los administradores pueden crear torneos."},
            status=403,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    nombre = str(data.get("nombre") or "").strip()
    categoria = str(data.get("categoria") or "").strip()
    institucion = str(data.get("institucion") or "").strip()
    if not is_main_admin(request.user):
        # Admin de institución crea solo en su propia institución
        if perfil.institucion.strip():
            institucion = perfil.institucion.strip()
    if not nombre or not categoria or not institucion:
        return JsonResponse(
            {
                "ok": False,
                "error": "Institución, nombre y categoría son campos obligatorios.",
            },
            status=400,
        )

    try:
        mejor_de_sets = int(data.get("mejor_de_sets", 5))
        cantidad_mesas = int(data.get("cantidad_mesas", 4))
        cantidad_grupos = int(data.get("cantidad_grupos", 4))
        cuota = int(data.get("cuota_inscripcion", 5000))
    except (TypeError, ValueError):
        return JsonResponse(
            {"ok": False, "error": "Parámetros numéricos inválidos."}, status=400
        )

    if mejor_de_sets not in {3, 5, 7}:
        return JsonResponse(
            {"ok": False, "error": "Los sets deben ser mejor de 3, 5 o 7."}, status=400
        )
    if not (1 <= cantidad_mesas <= 30):
        return JsonResponse(
            {"ok": False, "error": "Las mesas deben estar entre 1 y 30."}, status=400
        )
    if not (1 <= cantidad_grupos <= 30):
        return JsonResponse(
            {"ok": False, "error": "Los grupos deben estar entre 1 y 30."}, status=400
        )
    if cuota < 0:
        return JsonResponse(
            {"ok": False, "error": "La cuota no puede ser negativa."}, status=400
        )

    fecha_raw = data.get("fecha")
    try:
        fecha_val = date.fromisoformat(fecha_raw) if fecha_raw else timezone.localdate()
    except ValueError:
        return JsonResponse({"ok": False, "error": "Fecha inválida."}, status=400)

    modo = data.get("modo", Torneo.Modo.GRUPOS)
    if modo not in set(Torneo.Modo.values):
        modo = Torneo.Modo.GRUPOS

    torneo = Torneo.objects.create(
        institucion=institucion[:120],
        nombre=nombre[:160],
        categoria=categoria[:100],
        juez=str(data.get("juez") or "").strip()[:120],
        fecha=fecha_val,
        mejor_de_sets=mejor_de_sets,
        cantidad_mesas=cantidad_mesas,
        cantidad_grupos=cantidad_grupos,
        modo=modo,
        estado=Torneo.Estado.ACTIVO,
        cuota_inscripcion=cuota,
        creado_por=request.user,
    )
    return JsonResponse(
        {"ok": True, "torneo": serialize_torneo(torneo, include_admin_meta=True)},
        status=201,
    )


@require_http_methods(["GET", "PATCH", "PUT", "DELETE"])
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_torneo_detail_update_delete(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)

    if request.method == "GET":
        if not can_operate_torneo(request.user, torneo):
            return JsonResponse(
                {"ok": False, "error": "No tienes acceso a este torneo."}, status=403
            )
        es_adm = can_manage_torneo(request.user, torneo)
        return JsonResponse(
            {"ok": True, "torneo": serialize_torneo(torneo, include_admin_meta=es_adm)}
        )

    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos de gestión sobre este torneo."},
            status=403,
        )

    if request.method == "DELETE":
        torneo_id_del = torneo.id
        nombre_del = torneo.nombre
        # Reversión automática de ELO al eliminar el torneo
        revertidos = revertir_elo_torneo(torneo_id_del, actor_user_id=request.user.id)
        torneo.delete()
        return JsonResponse(
            {
                "ok": True,
                "mensaje": f"Torneo '{nombre_del}' eliminado. Movimientos ELO revertidos: {revertidos}.",
                "elo_revertidos": revertidos,
            }
        )

    # PATCH / PUT
    data, err = parse_json_body(request)
    if err:
        return err

    if "nombre" in data and str(data["nombre"]).strip():
        torneo.nombre = str(data["nombre"]).strip()[:160]
    if "categoria" in data and str(data["categoria"]).strip():
        torneo.categoria = str(data["categoria"]).strip()[:100]
    if "juez" in data:
        torneo.juez = str(data["juez"] or "").strip()[:120]
    if "institucion" in data and is_main_admin(request.user):
        inst = str(data["institucion"] or "").strip()
        if inst:
            torneo.institucion = inst[:120]
    if "fecha" in data and data["fecha"]:
        try:
            torneo.fecha = date.fromisoformat(str(data["fecha"]))
        except ValueError:
            return JsonResponse({"ok": False, "error": "Fecha inválida."}, status=400)
    if "mejor_de_sets" in data:
        sets_val = int(data["mejor_de_sets"])
        if sets_val not in {3, 5, 7}:
            return JsonResponse(
                {"ok": False, "error": "Los sets deben ser mejor de 3, 5 o 7."},
                status=400,
            )
        torneo.mejor_de_sets = sets_val
    if "cantidad_mesas" in data:
        mesas = int(data["cantidad_mesas"])
        if not (1 <= mesas <= 30):
            return JsonResponse(
                {"ok": False, "error": "Las mesas deben estar entre 1 y 30."}, status=400
            )
        torneo.cantidad_mesas = mesas
    if "cantidad_grupos" in data:
        grupos = int(data["cantidad_grupos"])
        if not (1 <= grupos <= 30):
            return JsonResponse(
                {"ok": False, "error": "Los grupos deben estar entre 1 y 30."},
                status=400,
            )
        torneo.cantidad_grupos = grupos
    if "modo" in data and data["modo"] in set(Torneo.Modo.values):
        torneo.modo = data["modo"]
    if "cuota_inscripcion" in data:
        cuota = int(data["cuota_inscripcion"])
        if cuota < 0:
            return JsonResponse(
                {"ok": False, "error": "La cuota no puede ser negativa."}, status=400
            )
        torneo.cuota_inscripcion = cuota

    torneo.save()
    return JsonResponse(
        {"ok": True, "torneo": serialize_torneo(torneo, include_admin_meta=True)}
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_torneo_estado(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para cambiar el estado."},
            status=403,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    nuevo_estado = data.get("estado")
    if nuevo_estado not in set(Torneo.Estado.values):
        return JsonResponse({"ok": False, "error": "Estado de torneo inválido."}, status=400)

    torneo.estado = nuevo_estado
    if nuevo_estado == Torneo.Estado.ARCHIVADO:
        torneo.archivado_en = timezone.now()
        sincronizar_elo_torneo(torneo, actor_user_id=request.user.id)
    elif nuevo_estado == Torneo.Estado.ACTIVO:
        torneo.archivado_en = None
    torneo.save()
    return JsonResponse(
        {"ok": True, "torneo": serialize_torneo(torneo, include_admin_meta=True)}
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_torneo_permisos(request, torneo_id: int):
    """
    Otorga permisos de edición a otros admins (solo creador o admin principal)
    y asigna árbitros explícitos al torneo (admins con gestión sobre el torneo).
    """
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos de gestión sobre este torneo."},
            status=403,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    with transaction.atomic():
        if "admins_compartidos" in data:
            if not can_share_torneo(request.user, torneo):
                return JsonResponse(
                    {
                        "ok": False,
                        "error": "Solo el creador del torneo o el Admin Principal puede compartir permisos.",
                    },
                    status=403,
                )
            ids_admins = [int(x) for x in (data.get("admins_compartidos") or [])]
            admins_qs = User.objects.filter(
                id__in=ids_admins,
                perfil__rol__in=[
                    RolUsuario.ADMIN_PRINCIPAL,
                    RolUsuario.ADMIN_INSTITUCION,
                ],
            )
            torneo.admins_compartidos.set(admins_qs)

        if "arbitros_asignados" in data:
            ids_arbs = [int(x) for x in (data.get("arbitros_asignados") or [])]
            arbs_qs = User.objects.filter(
                id__in=ids_arbs,
                perfil__rol=RolUsuario.ARBITRO,
            )
            torneo.arbitros_asignados.set(arbs_qs)

    return JsonResponse(
        {"ok": True, "torneo": serialize_torneo(torneo, include_admin_meta=True)}
    )
