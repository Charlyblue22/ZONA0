"""Vistas del perfil privado del jugador (datos personales, insignia, lema, participaciones e historial ELO)."""

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from ranking_elo.models import HistorialElo, PerfilElo
from torneo.forms import PerfilJugadorForm
from torneo.models import Inscripcion, PerfilUsuario, RolUsuario
from torneo.permissions import get_perfil
from torneo.services.elo import normalizar_clave_jugador


def _datos_perfil_jugador(user):
    perfil = get_perfil(user)
    if perfil is None:
        perfil = PerfilUsuario.objects.create(
            user=user,
            rol=RolUsuario.JUGADOR,
            nombre_completo=user.get_full_name() or user.username,
        )

    # Participaciones (por enlace directo o coincidencia exacta de nombre)
    nombre_actual = perfil.display_name
    inscripciones = (
        Inscripcion.objects.filter(
            Q(jugador_user=user) | Q(nombre_jugador__iexact=nombre_actual)
        )
        .select_related("torneo")
        .order_by("-torneo__fecha", "-id")
    )

    clave = normalizar_clave_jugador(nombre_actual, user.id)
    perfiles_elo = list(
        PerfilElo.objects.using("ranking_elo").filter(
            Q(jugador_user_id=user.id) | Q(jugador_clave=clave)
        )
    )
    historial_elo = list(
        HistorialElo.objects.using("ranking_elo")
        .filter(perfil_id__in=[p.id for p in perfiles_elo])
        .select_related("perfil")
        .order_by("-creado_en", "-id")[:50]
    )

    return perfil, inscripciones, perfiles_elo, historial_elo


@login_required
@require_http_methods(["GET", "POST"])
def mi_perfil_view(request):
    perfil, inscripciones, perfiles_elo, historial_elo = _datos_perfil_jugador(
        request.user
    )
    guardado = False
    form = PerfilJugadorForm(
        request.POST or None, instance=perfil, user=request.user
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        nuevo_email = form.cleaned_data["email"]
        if request.user.email != nuevo_email:
            request.user.email = nuevo_email
            request.user.save(update_fields=["email"])
        guardado = True
        perfil, inscripciones, perfiles_elo, historial_elo = _datos_perfil_jugador(
            request.user
        )

    return render(
        request,
        "torneo/perfil_jugador.html",
        {
            "perfil": perfil,
            "form": form,
            "guardado": guardado,
            "inscripciones": inscripciones,
            "perfiles_elo": perfiles_elo,
            "historial_elo": historial_elo,
        },
    )


@login_required
@require_http_methods(["GET"])
def api_mi_perfil(request):
    perfil, inscripciones, perfiles_elo, historial_elo = _datos_perfil_jugador(
        request.user
    )
    return JsonResponse(
        {
            "ok": True,
            "perfil": {
                "nombre_completo": perfil.display_name,
                "email": request.user.email,
                "club": perfil.club,
                "institucion": perfil.institucion,
                "telefono": perfil.telefono,
                "insignia": perfil.insignia,
                "lema": perfil.lema,
                "rol": perfil.rol,
            },
            "participaciones": [
                {
                    "torneo_id": i.torneo_id,
                    "torneo_nombre": i.torneo.nombre,
                    "institucion": i.torneo.institucion,
                    "categoria": i.torneo.categoria,
                    "fecha": i.torneo.fecha.isoformat(),
                    "club": i.club,
                    "estado_torneo": i.torneo.estado,
                    "podio_oro": i.torneo.podio_oro,
                }
                for i in inscripciones
            ],
            "ratings_elo": [
                {
                    "institucion": p.institucion,
                    "categoria": p.categoria,
                    "elo_actual": p.elo_actual,
                    "max_elo": p.max_elo,
                    "partidos_jugados": p.partidos_jugados,
                    "victorias": p.victorias,
                    "derrotas": p.derrotas,
                }
                for p in perfiles_elo
            ],
            "historial_elo": [
                {
                    "torneo_nombre": h.torneo_nombre,
                    "institucion": h.perfil.institucion,
                    "categoria": h.perfil.categoria,
                    "rival_nombre": h.rival_nombre,
                    "resultado": h.resultado,
                    "elo_anterior": h.elo_anterior,
                    "delta": h.delta,
                    "elo_nuevo": h.elo_nuevo,
                    "motivo": h.motivo,
                    "revertido": h.revertido,
                    "creado_en": h.creado_en.isoformat(),
                }
                for h in historial_elo
            ],
        }
    )
