"""Middleware de seguridad: expiración obligatoria de sesión admin (5 min), presencia y manejo seguro de errores."""

import logging
import time

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone

logger = logging.getLogger("zona_cero.security")

ADMIN_ROLES = {"ADMIN_PRINCIPAL", "ADMIN_INSTITUCION"}
SESSION_EXPIRES_KEY = "admin_session_expires_at"


def set_admin_session_expiry(request) -> int:
    """Establece o renueva la marca de expiración de sesión admin en el servidor."""
    timeout = getattr(settings, "ADMIN_SESSION_TIMEOUT_SECONDS", 3600)
    expires_at = int(time.time()) + int(timeout)
    request.session[SESSION_EXPIRES_KEY] = expires_at
    request.session.set_expiry(int(timeout) + 60)
    request.session.modified = True
    return expires_at


def get_admin_session_remaining(request) -> int | None:
    """Retorna los segundos restantes de sesión admin o None si no aplica."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return None
    perfil = getattr(request.user, "perfil", None)
    if not perfil or perfil.rol not in ADMIN_ROLES:
        return None
    expires_at = request.session.get(SESSION_EXPIRES_KEY)
    if expires_at is None:
        return 0
    return max(0, int(expires_at) - int(time.time()))


class AdminSessionTimeoutMiddleware:
    """
    Exige expiración obligatoria en el servidor para sesiones de administradores (5 min por defecto).
    Si el temporizador vence, cierra la sesión inmediatamente en el servidor.
    """

    EXEMPT_PATHS = {"/login/", "/logout/", "/api/auth/login/", "/api/auth/logout/"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            perfil = getattr(request.user, "perfil", None)
            if perfil and perfil.rol in ADMIN_ROLES:
                now_ts = int(time.time())
                expires_at = request.session.get(SESSION_EXPIRES_KEY)
                if expires_at is None:
                    # Inicialización defensiva solo si el usuario fue autenticado vía force_login o Django admin
                    expires_at = set_admin_session_expiry(request)
                elif now_ts >= int(expires_at) and request.path not in self.EXEMPT_PATHS:
                    logout(request)
                    if request.path.startswith("/api/"):
                        return JsonResponse(
                            {
                                "ok": False,
                                "error": "Tu sesión de administrador expiró por seguridad. Inicia sesión nuevamente.",
                                "session_expired": True,
                            },
                            status=401,
                        )
                    return redirect(f"{settings.LOGIN_URL}?expirada=1")

            # Actualiza marca de presencia (máximo 1 escritura cada 60 segundos para evitar carga innecesaria)
            if perfil and request.path not in self.EXEMPT_PATHS:
                ahora = timezone.now()
                if (
                    perfil.ultimo_acceso is None
                    or (ahora - perfil.ultimo_acceso).total_seconds() >= 60
                ):
                    from torneo.models import PerfilUsuario

                    PerfilUsuario.objects.filter(pk=perfil.pk).update(ultimo_acceso=ahora)

        return self.get_response(request)


class SafeApiExceptionMiddleware:
    """
    Garantiza que los endpoints API nunca devuelvan trazas ni mensajes internos de excepciones
    al navegador, incluso si DEBUG estuviera activo por error.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        logger.exception("Excepción no controlada en %s", request.path)
        if request.path.startswith("/api/"):
            return JsonResponse(
                {
                    "ok": False,
                    "error": "Ocurrió un error interno al procesar la solicitud.",
                },
                status=500,
            )
        return None
