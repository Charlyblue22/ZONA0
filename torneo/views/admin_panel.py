"""Panel de administración: gestión de admins/árbitros, chat, usuarios conectados, JSON y reseteos con contraseña."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from ranking_elo.models import PerfilElo
from torneo.forms import normalizar_rut
from torneo.models import MensajeAdmin, PerfilUsuario, RolUsuario, Torneo
from torneo.permissions import (
    can_manage_institucion,
    can_manage_torneo,
    get_perfil,
    is_main_admin,
    require_roles,
)
from torneo.services.elo import revertir_elo_torneo
from torneo.services.export_import import exportar_torneos_json, importar_torneos_json
from torneo.views.helpers import get_torneo_or_404, parse_json_body

User = get_user_model()

ADMIN_ROLES_SET = {RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION}


def _serialize_staff_user(u) -> dict:
    p = u.perfil
    return {
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "nombre_completo": p.display_name,
        "rol": p.rol,
        "rol_display": p.get_rol_display(),
        "institucion": p.institucion,
        "rut": p.rut,
        "telefono": p.telefono,
        "banco": p.banco,
        "tipo_cuenta": p.tipo_cuenta,
        "numero_cuenta": p.numero_cuenta,
        "is_active": u.is_active,
        "ultimo_acceso": p.ultimo_acceso.isoformat() if p.ultimo_acceso else None,
    }


@require_http_methods(["GET", "POST"])
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_staff_list_create(request):
    perfil_actor = get_perfil(request.user)
    es_principal = is_main_admin(request.user)

    if request.method == "GET":
        if es_principal:
            qs = (
                User.objects.filter(
                    perfil__rol__in=[
                        RolUsuario.ADMIN_PRINCIPAL,
                        RolUsuario.ADMIN_INSTITUCION,
                        RolUsuario.ARBITRO,
                    ]
                )
                .select_related("perfil")
                .order_by("perfil__rol", "username")
            )
        else:
            # Admin de institución ve solo árbitros de su institución (no otros admins)
            qs = (
                User.objects.filter(
                    perfil__rol=RolUsuario.ARBITRO,
                    perfil__institucion__iexact=perfil_actor.institucion.strip(),
                )
                .select_related("perfil")
                .order_by("username")
            )
        return JsonResponse(
            {
                "ok": True,
                "es_admin_principal": es_principal,
                "usuarios": [_serialize_staff_user(u) for u in qs],
            }
        )

    # POST: crear admin (SOLO admin principal) o árbitro
    data, err = parse_json_body(request)
    if err:
        return err

    rol = data.get("rol")
    if rol not in {
        RolUsuario.ADMIN_PRINCIPAL,
        RolUsuario.ADMIN_INSTITUCION,
        RolUsuario.ARBITRO,
    }:
        return JsonResponse({"ok": False, "error": "Rol inválido."}, status=400)

    # Regla de seguridad obligatoria: SOLO el admin principal puede crear otros admins
    if rol in ADMIN_ROLES_SET and not es_principal:
        return JsonResponse(
            {
                "ok": False,
                "error": "Solo el Admin Principal está autorizado para crear administradores.",
            },
            status=403,
        )

    username = str(data.get("username") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    nombre = str(data.get("nombre_completo") or "").strip()
    password = str(data.get("password") or "")
    institucion = str(data.get("institucion") or "").strip()
    if not es_principal:
        institucion = perfil_actor.institucion.strip()

    if not username or not nombre or not password:
        return JsonResponse(
            {
                "ok": False,
                "error": "Usuario, nombre completo y contraseña son obligatorios.",
            },
            status=400,
        )

    if User.objects.filter(username__iexact=username).exists():
        return JsonResponse(
            {"ok": False, "error": "Ya existe un usuario con ese nombre de usuario."},
            status=400,
        )
    if email and User.objects.filter(email__iexact=email).exists():
        return JsonResponse(
            {"ok": False, "error": "Ya existe un usuario con ese correo electrónico."},
            status=400,
        )

    try:
        validate_password(password)
    except ValidationError as exc:
        return JsonResponse(
            {"ok": False, "error": " ".join(exc.messages)}, status=400
        )

    rut_val = str(data.get("rut") or "").strip()
    if rut_val:
        rut_val = normalizar_rut(rut_val)

    with transaction.atomic():
        nuevo_user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_staff=(rol == RolUsuario.ADMIN_PRINCIPAL),
        )
        PerfilUsuario.objects.create(
            user=nuevo_user,
            rol=rol,
            institucion=institucion[:120],
            nombre_completo=nombre[:150],
            rut=rut_val[:20],
            telefono=str(data.get("telefono") or "").strip()[:30],
            banco=str(data.get("banco") or "").strip()[:80],
            tipo_cuenta=str(data.get("tipo_cuenta") or "").strip()[:50],
            numero_cuenta=str(data.get("numero_cuenta") or "").strip()[:60],
            creado_por=request.user,
        )

    return JsonResponse(
        {"ok": True, "usuario": _serialize_staff_user(nuevo_user)}, status=201
    )


@require_http_methods(["PATCH", "PUT", "DELETE"])
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_staff_update_delete(request, user_id: int):
    target = get_object_or_404(User.objects.select_related("perfil"), pk=user_id)
    target_perfil = get_perfil(target)
    if not target_perfil:
        return JsonResponse({"ok": False, "error": "Perfil no encontrado."}, status=404)

    es_principal = is_main_admin(request.user)

    # Regla de seguridad obligatoria: SOLO admin principal puede editar/borrar otros admins
    if target_perfil.rol in ADMIN_ROLES_SET and not es_principal:
        return JsonResponse(
            {
                "ok": False,
                "error": "Solo el Admin Principal puede editar o eliminar otros administradores.",
            },
            status=403,
        )

    if target_perfil.rol == RolUsuario.ARBITRO and not es_principal:
        if not can_manage_institucion(request.user, target_perfil.institucion):
            return JsonResponse(
                {
                    "ok": False,
                    "error": "No puedes gestionar árbitros de otra institución.",
                },
                status=403,
            )

    if target_perfil.rol == RolUsuario.JUGADOR and not es_principal:
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos sobre cuentas de jugador."},
            status=403,
        )

    if request.method == "DELETE":
        if target.id == request.user.id:
            return JsonResponse(
                {"ok": False, "error": "No puedes eliminar tu propia cuenta."}, status=400
            )
        if target.torneos_creados.exists():
            # Evitar romper PROTECT: desactivar cuenta en lugar de fallar
            target.is_active = False
            target.save(update_fields=["is_active"])
            return JsonResponse(
                {
                    "ok": True,
                    "mensaje": "Cuenta desactivada porque tiene torneos asociados.",
                }
            )
        target.delete()
        return JsonResponse({"ok": True, "mensaje": "Usuario eliminado correctamente."})

    # PATCH / PUT
    data, err = parse_json_body(request)
    if err:
        return err

    if "rol" in data:
        nuevo_rol = data["rol"]
        if nuevo_rol not in {
            RolUsuario.ADMIN_PRINCIPAL,
            RolUsuario.ADMIN_INSTITUCION,
            RolUsuario.ARBITRO,
        }:
            return JsonResponse({"ok": False, "error": "Rol inválido."}, status=400)
        if nuevo_rol in ADMIN_ROLES_SET and not es_principal:
            return JsonResponse(
                {
                    "ok": False,
                    "error": "Solo el Admin Principal puede asignar roles de administrador.",
                },
                status=403,
            )
        target_perfil.rol = nuevo_rol

    if "nombre_completo" in data and str(data["nombre_completo"]).strip():
        target_perfil.nombre_completo = str(data["nombre_completo"]).strip()[:150]
    if "email" in data:
        nuevo_email = str(data["email"] or "").strip().lower()
        if (
            nuevo_email
            and User.objects.filter(email__iexact=nuevo_email)
            .exclude(pk=target.pk)
            .exists()
        ):
            return JsonResponse(
                {"ok": False, "error": "Ese correo ya está en uso."}, status=400
            )
        target.email = nuevo_email
    if "institucion" in data and es_principal:
        target_perfil.institucion = str(data["institucion"] or "").strip()[:120]
    if "rut" in data:
        rut_v = str(data["rut"] or "").strip()
        target_perfil.rut = normalizar_rut(rut_v)[:20] if rut_v else ""
    if "telefono" in data:
        target_perfil.telefono = str(data["telefono"] or "").strip()[:30]
    if "banco" in data:
        target_perfil.banco = str(data["banco"] or "").strip()[:80]
    if "tipo_cuenta" in data:
        target_perfil.tipo_cuenta = str(data["tipo_cuenta"] or "").strip()[:50]
    if "numero_cuenta" in data:
        target_perfil.numero_cuenta = str(data["numero_cuenta"] or "").strip()[:60]
    if "is_active" in data and target.id != request.user.id:
        target.is_active = bool(data["is_active"])
    if data.get("password"):
        pwd = str(data["password"])
        try:
            validate_password(pwd, target)
        except ValidationError as exc:
            return JsonResponse(
                {"ok": False, "error": " ".join(exc.messages)}, status=400
            )
        target.set_password(pwd)

    with transaction.atomic():
        target.save()
        target_perfil.save()

    return JsonResponse({"ok": True, "usuario": _serialize_staff_user(target)})


@require_http_methods(["GET", "POST"])
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_chat_admin(request):
    perfil = get_perfil(request.user)
    es_principal = is_main_admin(request.user)

    if request.method == "GET":
        qs = MensajeAdmin.objects.select_related("autor", "autor__perfil")
        if not es_principal:
            qs = qs.filter(
                Q(institucion__iexact=perfil.institucion.strip()) | Q(institucion="")
            )
        mensajes = qs.order_by("-creado_en", "-id")[:80]
        return JsonResponse(
            {
                "ok": True,
                "mensajes": [
                    {
                        "id": m.id,
                        "autor": (
                            m.autor.perfil.display_name
                            if hasattr(m.autor, "perfil")
                            else m.autor.username
                        ),
                        "rol": m.autor.perfil.get_rol_display()
                        if hasattr(m.autor, "perfil")
                        else "",
                        "institucion": m.institucion or "Global",
                        "contenido": m.contenido,
                        "creado_en": m.creado_en.isoformat(),
                    }
                    for m in reversed(list(mensajes))
                ],
            }
        )

    data, err = parse_json_body(request)
    if err:
        return err
    contenido = str(data.get("contenido") or "").strip()
    if not contenido:
        return JsonResponse(
            {"ok": False, "error": "El mensaje no puede estar vacío."}, status=400
        )

    institucion_msg = (
        str(data.get("institucion") or "").strip()
        if es_principal
        else perfil.institucion.strip()
    )
    msg = MensajeAdmin.objects.create(
        autor=request.user,
        institucion=institucion_msg[:120],
        contenido=contenido[:1000],
    )
    return JsonResponse(
        {
            "ok": True,
            "mensaje": {
                "id": msg.id,
                "autor": perfil.display_name,
                "rol": perfil.get_rol_display(),
                "institucion": msg.institucion or "Global",
                "contenido": msg.contenido,
                "creado_en": msg.creado_en.isoformat(),
            },
        },
        status=201,
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_chat_limpiar(request):
    """Limpia mensajes del chat validando estrictamente propiedad/institución."""
    data, err = parse_json_body(request)
    if err:
        return err

    perfil = get_perfil(request.user)
    es_principal = is_main_admin(request.user)
    institucion_obj = str(data.get("institucion") or "").strip()

    if es_principal:
        if institucion_obj:
            borrados, _ = MensajeAdmin.objects.filter(
                institucion__iexact=institucion_obj
            ).delete()
        else:
            borrados, _ = MensajeAdmin.objects.all().delete()
    else:
        # Admin de institución solo puede limpiar mensajes de su propia institución
        if institucion_obj and not can_manage_institucion(request.user, institucion_obj):
            return JsonResponse(
                {
                    "ok": False,
                    "error": "No puedes limpiar el chat de otra institución.",
                },
                status=403,
            )
        mi_inst = perfil.institucion.strip()
        if not mi_inst:
            return JsonResponse(
                {"ok": False, "error": "Tu perfil no tiene institución asignada."},
                status=403,
            )
        borrados, _ = MensajeAdmin.objects.filter(
            institucion__iexact=mi_inst
        ).delete()

    return JsonResponse(
        {"ok": True, "borrados": borrados, "mensaje": f"Se eliminaron {borrados} mensajes."}
    )


@require_GET
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_usuarios_conectados(request):
    """Lista usuarios con actividad reciente (últimos 5 minutos), sin datos sensibles."""
    limite = timezone.now() - timedelta(minutes=5)
    perfil = get_perfil(request.user)
    qs = PerfilUsuario.objects.filter(ultimo_acceso__gte=limite).select_related("user")
    if not is_main_admin(request.user):
        qs = qs.filter(institucion__iexact=perfil.institucion.strip())

    return JsonResponse(
        {
            "ok": True,
            "conectados": [
                {
                    "id": p.user_id,
                    "nombre": p.display_name,
                    "rol": p.get_rol_display(),
                    "institucion": p.institucion,
                    "ultimo_acceso": p.ultimo_acceso.isoformat()
                    if p.ultimo_acceso
                    else None,
                }
                for p in qs.order_by("-ultimo_acceso")
            ],
        }
    )


@require_GET
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_exportar_json(request):
    data = exportar_torneos_json(request.user)
    resp = JsonResponse(data, json_dumps_params={"ensure_ascii": False, "indent": 2})
    resp["Content-Disposition"] = 'attachment; filename="zona_cero_respaldo.json"'
    return resp


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_importar_json(request):
    data, err = parse_json_body(request)
    if err:
        return err
    try:
        res = importar_torneos_json(request.user, data)
    except PermissionError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=403)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    return JsonResponse(
        {
            "ok": True,
            **res,
            "mensaje": (
                f"Importación finalizada: {res['creados']} creados, "
                f"{res['actualizados']} actualizados, "
                f"{res['omitidos_ajenos']} omitidos por pertenecer a terceros."
            ),
        }
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_resetear_sector(request):
    """
    Reseteo de sectores con confirmación obligatoria por contraseña y validación
    estricta de propiedad / institución.
    Sectores soportados:
    - `grupos_torneo` (requiere torneo_id)
    - `llaves_torneo` (requiere torneo_id, revierte ELO del torneo)
    - `historial_institucion` (borra torneos archivados de la institución y revierte su ELO)
    - `chat_institucion` (limpia chat de la institución)
    - `elo_institucion` (resetea ranking ELO de la institución)
    """
    data, err = parse_json_body(request)
    if err:
        return err

    password = str(data.get("password") or "")
    if not password or not request.user.check_password(password):
        return JsonResponse(
            {
                "ok": False,
                "error": "Confirmación de contraseña incorrecta. Operación cancelada.",
            },
            status=403,
        )

    sector = str(data.get("sector") or "").strip()
    perfil = get_perfil(request.user)
    es_principal = is_main_admin(request.user)

    if sector in {"grupos_torneo", "llaves_torneo"}:
        torneo_id = data.get("torneo_id")
        if not torneo_id:
            return JsonResponse(
                {"ok": False, "error": "Debes indicar el torneo a resetear."}, status=400
            )
        torneo = get_torneo_or_404(int(torneo_id))
        if not can_manage_torneo(request.user, torneo):
            return JsonResponse(
                {"ok": False, "error": "No tienes permisos sobre este torneo."},
                status=403,
            )
        if sector == "grupos_torneo":
            borrados, _ = torneo.partidos_grupo.all().delete()
            return JsonResponse(
                {"ok": True, "mensaje": f"Se resetearon {borrados} partidos de grupo."}
            )
        revertir_elo_torneo(torneo.id, actor_user_id=request.user.id)
        borrados, _ = torneo.partidos_llave.all().delete()
        torneo.podio_oro = ""
        torneo.podio_plata = ""
        torneo.podio_bronce_1 = ""
        torneo.podio_bronce_2 = ""
        torneo.elo_sincronizado = False
        torneo.save(
            update_fields=[
                "podio_oro",
                "podio_plata",
                "podio_bronce_1",
                "podio_bronce_2",
                "elo_sincronizado",
            ]
        )
        return JsonResponse(
            {
                "ok": True,
                "mensaje": f"Se resetearon {borrados} partidos de llave y se revirtió su ELO.",
            }
        )

    institucion = str(data.get("institucion") or "").strip()
    if not es_principal:
        if institucion and not can_manage_institucion(request.user, institucion):
            return JsonResponse(
                {"ok": False, "error": "No puedes resetear sectores de otra institución."},
                status=403,
            )
        institucion = perfil.institucion.strip()

    if not institucion:
        return JsonResponse(
            {"ok": False, "error": "Debes especificar la institución a resetear."},
            status=400,
        )

    if sector == "historial_institucion":
        qs = Torneo.objects.filter(
            institucion__iexact=institucion, estado=Torneo.Estado.ARCHIVADO
        )
        if not es_principal:
            qs = qs.filter(Q(creado_por=request.user) | Q(admins_compartidos=request.user)).distinct()
        ids = list(qs.values_list("id", flat=True))
        for tid in ids:
            revertir_elo_torneo(tid, actor_user_id=request.user.id)
        count = len(ids)
        Torneo.objects.filter(id__in=ids).delete()
        return JsonResponse(
            {
                "ok": True,
                "mensaje": f"Se eliminaron {count} torneos archivados de '{institucion}' y se revirtió su ELO.",
            }
        )

    if sector == "chat_institucion":
        borrados, _ = MensajeAdmin.objects.filter(
            institucion__iexact=institucion
        ).delete()
        return JsonResponse(
            {"ok": True, "mensaje": f"Se limpiaron {borrados} mensajes de '{institucion}'."}
        )

    if sector == "elo_institucion":
        borrados, _ = (
            PerfilElo.objects.using("ranking_elo")
            .filter(institucion__iexact=institucion)
            .delete()
        )
        return JsonResponse(
            {
                "ok": True,
                "mensaje": f"Se reinició el ranking ELO de '{institucion}' ({borrados} registros).",
            }
        )

    return JsonResponse({"ok": False, "error": "Sector de reseteo inválido."}, status=400)
