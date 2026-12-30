"""Context processors globales para templates de Zona Cero."""

from core.middleware import get_admin_session_remaining
from torneo.permissions import get_perfil


def zona_cero_context(request):
    perfil = get_perfil(getattr(request, "user", None))
    return {
        "perfil_usuario": perfil,
        "es_admin": bool(perfil and perfil.es_admin),
        "es_admin_principal": bool(perfil and perfil.es_admin_principal),
        "es_arbitro": bool(perfil and perfil.es_arbitro),
        "es_jugador": bool(perfil and perfil.es_jugador),
        "admin_session_remaining": get_admin_session_remaining(request),
    }
