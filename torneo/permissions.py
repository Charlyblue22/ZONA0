"""Control de acceso basado en roles (RBAC) verificado estrictamente en el servidor."""

from functools import wraps
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import redirect

from torneo.models import PerfilUsuario, RolUsuario, Torneo


def get_perfil(user) -> PerfilUsuario | None:
    if not user or not user.is_authenticated:
        return None
    try:
        return user.perfil
    except PerfilUsuario.DoesNotExist:
        return None


def is_main_admin(user) -> bool:
    perfil = get_perfil(user)
    return bool(perfil and perfil.rol == RolUsuario.ADMIN_PRINCIPAL)


def is_any_admin(user) -> bool:
    perfil = get_perfil(user)
    return bool(
        perfil and perfil.rol in {RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION}
    )


def is_referee(user) -> bool:
    perfil = get_perfil(user)
    return bool(perfil and perfil.rol == RolUsuario.ARBITRO)


def is_player(user) -> bool:
    perfil = get_perfil(user)
    return bool(perfil and perfil.rol == RolUsuario.JUGADOR)


def can_manage_torneo(user, torneo: Torneo) -> bool:
    """
    Admin principal: acceso total.
    Admin de institución: solo torneos propios o compartidos explícitamente con él.
    """
    perfil = get_perfil(user)
    if not perfil:
        return False
    if perfil.rol == RolUsuario.ADMIN_PRINCIPAL:
        return True
    if perfil.rol == RolUsuario.ADMIN_INSTITUCION:
        if torneo.creado_por_id == user.id:
            return True
        return torneo.admins_compartidos.filter(pk=user.id).exists()
    return False


def can_operate_torneo(user, torneo: Torneo) -> bool:
    """
    Admin con permisos de gestión O árbitro explícitamente asignado al torneo.
    (Aplica para operar grupos, resultados y llaves.)
    """
    if can_manage_torneo(user, torneo):
        return True
    perfil = get_perfil(user)
    if perfil and perfil.rol == RolUsuario.ARBITRO:
        return torneo.arbitros_asignados.filter(pk=user.id).exists()
    return False


def can_share_torneo(user, torneo: Torneo) -> bool:
    """Solo el admin principal o el creador del torneo puede otorgar permisos a otros admins."""
    if is_main_admin(user):
        return True
    perfil = get_perfil(user)
    return bool(
        perfil
        and perfil.rol == RolUsuario.ADMIN_INSTITUCION
        and torneo.creado_por_id == user.id
    )


def can_manage_institucion(user, institucion: str) -> bool:
    """Valida propiedad institucional para historial, chat, ELO y reseteos."""
    perfil = get_perfil(user)
    if not perfil:
        return False
    if perfil.rol == RolUsuario.ADMIN_PRINCIPAL:
        return True
    if perfil.rol == RolUsuario.ADMIN_INSTITUCION:
        return (
            bool(perfil.institucion.strip())
            and perfil.institucion.strip().lower() == (institucion or "").strip().lower()
        )
    return False


def torneos_visibles_para_usuario(user):
    """QuerySet de torneos accesibles según rol del usuario."""
    perfil = get_perfil(user)
    if not perfil:
        return Torneo.objects.none()
    if perfil.rol == RolUsuario.ADMIN_PRINCIPAL:
        return Torneo.objects.all()
    if perfil.rol == RolUsuario.ADMIN_INSTITUCION:
        from django.db.models import Q

        return Torneo.objects.filter(
            Q(creado_por=user) | Q(admins_compartidos=user)
        ).distinct()
    if perfil.rol == RolUsuario.ARBITRO:
        return Torneo.objects.filter(arbitros_asignados=user).distinct()
    return Torneo.objects.filter(
        estado__in=[Torneo.Estado.ACTIVO, Torneo.Estado.ARCHIVADO]
    )


def require_roles(*roles, api: bool = False):
    """Decorador estricto en servidor para restringir vistas/APIs por rol."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                if api or request.path.startswith("/api/"):
                    return JsonResponse(
                        {"ok": False, "error": "Autenticación requerida."}, status=401
                    )
                return redirect(f"{settings.LOGIN_URL}?next={request.path}")
            perfil = get_perfil(request.user)
            if not perfil or perfil.rol not in roles:
                if api or request.path.startswith("/api/"):
                    return JsonResponse(
                        {"ok": False, "error": "No tienes permisos para esta acción."},
                        status=403,
                    )
                return redirect("torneo:panel_principal")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


# ------------------------------------------------------------------------------
# Rate limiting de intentos de inicio de sesión (por IP + usuario)
# ------------------------------------------------------------------------------
def _client_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _rate_limit_keys(request, identifier: str) -> tuple[str, str]:
    ip = _client_ip(request)
    ident = (identifier or "").strip().lower()
    return f"zc_login_fail_ip:{ip}", f"zc_login_fail_id:{ip}:{ident}"


def is_login_locked(request, identifier: str) -> bool:
    max_attempts = getattr(settings, "LOGIN_MAX_ATTEMPTS", 5)
    ip_key, id_key = _rate_limit_keys(request, identifier)
    return (cache.get(id_key, 0) >= max_attempts) or (
        cache.get(ip_key, 0) >= max_attempts * 3
    )


def register_login_failure(request, identifier: str) -> int:
    lockout = getattr(settings, "LOGIN_LOCKOUT_SECONDS", 900)
    ip_key, id_key = _rate_limit_keys(request, identifier)
    id_count = cache.get(id_key, 0) + 1
    ip_count = cache.get(ip_key, 0) + 1
    cache.set(id_key, id_count, timeout=lockout)
    cache.set(ip_key, ip_count, timeout=lockout)
    return id_count


def clear_login_failures(request, identifier: str) -> None:
    _, id_key = _rate_limit_keys(request, identifier)
    cache.delete(id_key)
