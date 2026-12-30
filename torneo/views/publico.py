"""
Vistas y endpoints públicos ("Modo Sapo") — solo lectura, sin cuenta.
SEGURIDAD OBLIGATORIA: Nunca exponer RUT, teléfonos, datos bancarios, correos,
usuarios admin, árbitros privados ni información de pagos/caja.
"""

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from ranking_elo.models import PerfilElo
from torneo.models import Torneo
from torneo.views.grupos import (
    _construir_resumen_grupos,
    sincronizar_partidos_grupos_auto,
)
from torneo.views.helpers import serialize_inscripcion, serialize_torneo
from torneo.views.llaves import _serializar_cuadro_llaves


def _limpiar_partidos_grupos_publico(resumen: dict) -> list[dict]:
    """Remueve cualquier referencia de usuario interno/árbitro antes de responder al público."""
    grupos_pub = []
    for g in resumen["grupos"]:
        partidos_pub = [
            {
                "id": p["id"],
                "orden_partido": p["orden_partido"],
                "jugador1_nombre": p["jugador1_nombre"],
                "jugador1_club": p["jugador1_club"],
                "jugador2_nombre": p["jugador2_nombre"],
                "jugador2_club": p["jugador2_club"],
                "sets": p["sets"],
                "sets_j1": p["sets_j1"],
                "sets_j2": p["sets_j2"],
                "ganador_nombre": p["ganador_nombre"],
                "mesa": p["mesa"],
                "estado": p["estado"],
                "estado_display": p["estado_display"],
            }
            for p in g["partidos"]
        ]
        grupos_pub.append(
            {
                "grupo_numero": g["grupo_numero"],
                "titulo": g["titulo"],
                "es_todos_contra_todos": g["es_todos_contra_todos"],
                "estado_luz": g["estado_luz"],
                "jugadores": g["jugadores"],
                "partidos": partidos_pub,
                "posiciones": g["posiciones"],
            }
        )
    return grupos_pub


@require_GET
def publico_inicio_view(request):
    torneos = Torneo.objects.filter(
        estado__in=[Torneo.Estado.ACTIVO, Torneo.Estado.ARCHIVADO]
    ).order_by("-fecha", "-id")
    torneo_sel = torneos.filter(estado=Torneo.Estado.ACTIVO).first() or torneos.first()
    return render(
        request,
        "torneo/publico.html",
        {
            "torneos": torneos,
            "torneo_seleccionado": torneo_sel,
        },
    )


@require_GET
def api_publico_torneos(request):
    torneos = Torneo.objects.filter(
        estado__in=[Torneo.Estado.ACTIVO, Torneo.Estado.ARCHIVADO]
    ).order_by("-fecha", "-id")
    return JsonResponse(
        {
            "ok": True,
            "torneos": [serialize_torneo(t, include_admin_meta=False) for t in torneos],
        }
    )


@require_GET
def api_publico_torneo_detalle(request, torneo_id: int):
    torneo = get_object_or_404(
        Torneo,
        pk=torneo_id,
        estado__in=[Torneo.Estado.ACTIVO, Torneo.Estado.ARCHIVADO],
    )
    sincronizar_partidos_grupos_auto(torneo)
    inscritos = [
        {
            "nombre_jugador": i.nombre_jugador,
            "seed_elo": i.seed_elo,
        }
        for i in torneo.inscripciones.all().order_by("-seed_elo", "nombre_jugador")
    ]
    resumen_grupos = _construir_resumen_grupos(torneo)
    cuadro_llaves = _serializar_cuadro_llaves(torneo, include_arbitro=False)

    final_partido = None
    if cuadro_llaves["rondas"]:
        ultima_ronda = cuadro_llaves["rondas"][-1]
        if ultima_ronda["partidos"]:
            final_partido = ultima_ronda["partidos"][0]

    return JsonResponse(
        {
            "ok": True,
            "torneo": serialize_torneo(torneo, include_admin_meta=False),
            "inscritos": inscritos,
            "grupos": _limpiar_partidos_grupos_publico(resumen_grupos),
            "llaves": cuadro_llaves["rondas"],
            "tercer_lugar": cuadro_llaves["tercer_lugar"],
            "final": final_partido,
            "podio": cuadro_llaves["podio"],
        }
    )


@require_GET
def api_publico_ranking_elo(request):
    institucion = (request.GET.get("institucion") or "").strip()
    categoria = (request.GET.get("categoria") or "").strip()
    qs = PerfilElo.objects.using("ranking_elo").all()
    if institucion:
        qs = qs.filter(institucion__iexact=institucion)
    if categoria:
        qs = qs.filter(categoria__iexact=categoria)
    qs = qs.order_by("-elo_actual", "jugador_nombre")[:200]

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

    return JsonResponse(
        {
            "ok": True,
            "instituciones": instituciones,
            "categorias": categorias,
            "ranking": [
                {
                    "jugador_nombre": p.jugador_nombre,
                    "club": p.club,
                    "institucion": p.institucion,
                    "categoria": p.categoria,
                    "elo_actual": p.elo_actual,
                    "partidos_jugados": p.partidos_jugados,
                    "victorias": p.victorias,
                    "derrotas": p.derrotas,
                }
                for p in qs
            ],
        }
    )
