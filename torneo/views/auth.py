"""Vistas y endpoints de autenticación, registro de jugadores y control de sesión admin."""

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.middleware import get_admin_session_remaining, set_admin_session_expiry
from torneo.forms import LoginForm, RegistroJugadorForm
from torneo.models import PerfilUsuario, RolUsuario
from torneo.permissions import (
    clear_login_failures,
    get_perfil,
    is_login_locked,
    register_login_failure,
    require_roles,
)

User = get_user_model()


def _resolver_usuario_por_identificador(identificador: str):
    ident = (identificador or "").strip()
    if not ident:
        return None
    user = User.objects.filter(username__iexact=ident).first()
    if user:
        return user
    return User.objects.filter(email__iexact=ident).first()


def _destino_post_login(user):
    perfil = get_perfil(user)
    if not perfil:
        return "torneo:publico_inicio"
    if perfil.rol == RolUsuario.JUGADOR:
        return "torneo:mi_perfil"
    return "torneo:panel_principal"


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect(_destino_post_login(request.user))

    error_msg = None
    if request.GET.get("expirada") == "1":
        error_msg = (
            "Tu sesión de administrador expiró tras 60 minutos de seguridad. "
            "Vuelve a iniciar sesión."
        )

    form = LoginForm(request.POST or None)
    if request.method == "POST":
        identificador = (request.POST.get("identificador") or "").strip()
        if is_login_locked(request, identificador):
            error_msg = (
                "Demasiados intentos fallidos. Espera unos minutos antes de volver a intentar."
            )
            return render(
                request,
                "torneo/login.html",
                {"form": form, "error_msg": error_msg},
                status=429,
            )

        if form.is_valid():
            ident = form.cleaned_data["identificador"].strip()
            password = form.cleaned_data["password"]
            candidate = _resolver_usuario_por_identificador(ident)
            user = (
                authenticate(request, username=candidate.username, password=password)
                if candidate
                else None
            )
            if user is not None and user.is_active:
                clear_login_failures(request, ident)
                login(request, user)
                perfil = get_perfil(user)
                if perfil is None:
                    # Defensa ante superusuarios creados vía createsuperuser sin perfil
                    rol_def = (
                        RolUsuario.ADMIN_PRINCIPAL
                        if user.is_superuser
                        else RolUsuario.JUGADOR
                    )
                    perfil = PerfilUsuario.objects.create(
                        user=user,
                        rol=rol_def,
                        nombre_completo=user.get_full_name() or user.username,
                    )
                PerfilUsuario.objects.filter(pk=perfil.pk).update(
                    ultimo_acceso=timezone.now()
                )
                if perfil.es_admin:
                    set_admin_session_expiry(request)
                next_url = request.POST.get("next") or request.GET.get("next")
                if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                return redirect(_destino_post_login(user))

            register_login_failure(request, ident)
            error_msg = "Credenciales inválidas. Verifica tu usuario/correo y contraseña."
            return render(
                request,
                "torneo/login.html",
                {"form": form, "error_msg": error_msg},
                status=401,
            )

    return render(
        request,
        "torneo/login.html",
        {"form": form, "error_msg": error_msg, "next": request.GET.get("next", "")},
    )


@require_POST
def logout_view(request):
    logout(request)
    return redirect("torneo:publico_inicio")


@require_http_methods(["GET", "POST"])
def registro_jugador_view(request):
    if request.user.is_authenticated:
        return redirect(_destino_post_login(request.user))

    form = RegistroJugadorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        nombre = form.cleaned_data["nombre_completo"].strip()
        club = form.cleaned_data.get("club", "").strip()
        institucion = form.cleaned_data.get("institucion", "").strip()
        password = form.cleaned_data["password1"]

        with transaction.atomic():
            # Doble verificación atómica contra toma de cuentas existentes
            if (
                User.objects.filter(email__iexact=email).exists()
                or User.objects.filter(username__iexact=email).exists()
            ):
                form.add_error(
                    "email", "Ya existe una cuenta registrada con ese correo electrónico."
                )
                return render(
                    request, "torneo/registro.html", {"form": form}, status=400
                )

            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
            )
            PerfilUsuario.objects.create(
                user=user,
                rol=RolUsuario.JUGADOR,
                nombre_completo=nombre,
                club=club,
                institucion=institucion,
                ultimo_acceso=timezone.now(),
            )
        login(request, user)
        return redirect("torneo:mi_perfil")

    status = 400 if request.method == "POST" else 200
    return render(request, "torneo/registro.html", {"form": form}, status=status)


@require_GET
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_session_status(request):
    remaining = get_admin_session_remaining(request)
    return JsonResponse({"ok": True, "remaining_seconds": remaining or 0})


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_session_extend(request):
    set_admin_session_expiry(request)
    remaining = get_admin_session_remaining(request)
    return JsonResponse(
        {
            "ok": True,
            "remaining_seconds": remaining or 0,
            "mensaje": "Sesión extendida por 60 minutos.",
        }
    )
