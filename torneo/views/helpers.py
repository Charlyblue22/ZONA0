"""Helpers comunes para vistas y serialización segura de Zona Cero."""

import json

from django.http import JsonResponse
from django.shortcuts import get_object_or_404

from torneo.models import Inscripcion, PartidoGrupo, PartidoLlave, Torneo


def parse_json_body(request) -> tuple[dict | None, JsonResponse | None]:
    """Parsea JSON de forma segura sin exponer trazas."""
    if not request.body:
        return {}, None
    try:
        data = json.loads(request.body.decode("utf-8"))
        if not isinstance(data, dict):
            return None, JsonResponse(
                {"ok": False, "error": "Se esperaba un objeto JSON válido."}, status=400
            )
        return data, None
    except (ValueError, UnicodeDecodeError):
        return None, JsonResponse(
            {"ok": False, "error": "El cuerpo de la solicitud no es un JSON válido."},
            status=400,
        )


def get_torneo_or_404(torneo_id: int) -> Torneo:
    return get_object_or_404(Torneo.objects.select_related("creado_por"), pk=torneo_id)


def serialize_torneo(torneo: Torneo, include_admin_meta: bool = False) -> dict:
    data = {
        "id": torneo.id,
        "institucion": torneo.institucion,
        "nombre": torneo.nombre,
        "categoria": torneo.categoria,
        "juez": torneo.juez,
        "fecha": torneo.fecha.isoformat(),
        "mejor_de_sets": torneo.mejor_de_sets,
        "sets_para_ganar": torneo.sets_para_ganar,
        "cantidad_mesas": torneo.cantidad_mesas,
        "cantidad_grupos": torneo.cantidad_grupos,
        "modo": torneo.modo,
        "estado": torneo.estado,
        "total_inscritos": torneo.inscripciones.count(),
        "podio": {
            "oro": torneo.podio_oro,
            "plata": torneo.podio_plata,
            "bronce_1": torneo.podio_bronce_1,
            "bronce_2": torneo.podio_bronce_2,
        },
        "archivado_en": torneo.archivado_en.isoformat() if torneo.archivado_en else None,
    }
    if include_admin_meta:
        data.update(
            {
                "cuota_inscripcion": torneo.cuota_inscripcion,
                "elo_sincronizado": torneo.elo_sincronizado,
                "creado_por_id": torneo.creado_por_id,
                "creado_por": (
                    torneo.creado_por.perfil.display_name
                    if hasattr(torneo.creado_por, "perfil")
                    else torneo.creado_por.username
                ),
                "admins_compartidos": list(
                    torneo.admins_compartidos.values_list("id", flat=True)
                ),
                "arbitros_asignados": list(
                    torneo.arbitros_asignados.values_list("id", flat=True)
                ),
            }
        )
    return data


def serialize_inscripcion(ins: Inscripcion, include_pago: bool = False) -> dict:
    """
    Serializa una inscripción.
    `include_pago` DEBE ser False en endpoints públicos (Modo Sapo) y vistas de árbitro.
    """
    data = {
        "id": ins.id,
        "nombre_jugador": ins.nombre_jugador,
        "club": ins.club,
        "grupo_numero": ins.grupo_numero,
        "orden_en_grupo": ins.orden_en_grupo,
        "seed_elo": ins.seed_elo,
    }
    if include_pago:
        data.update(
            {
                "estado_pago": ins.estado_pago,
                "estado_pago_display": ins.get_estado_pago_display(),
                "monto_pagado": ins.monto_pagado,
                "monto_efectivo": ins.monto_efectivo,
                "jugador_user_id": ins.jugador_user_id,
            }
        )
    return data


def serialize_partido_grupo(p: PartidoGrupo, include_arbitro: bool = True) -> dict:
    data = {
        "id": p.id,
        "grupo_numero": p.grupo_numero,
        "es_todos_contra_todos": p.es_todos_contra_todos,
        "orden_partido": p.orden_partido,
        "jugador1_id": p.jugador1_id,
        "jugador1_nombre": p.jugador1.nombre_jugador,
        "jugador1_club": p.jugador1.club,
        "jugador2_id": p.jugador2_id,
        "jugador2_nombre": p.jugador2.nombre_jugador,
        "jugador2_club": p.jugador2.club,
        "sets": p.sets_json or [],
        "sets_j1": p.sets_j1,
        "sets_j2": p.sets_j2,
        "puntos_j1": p.puntos_j1,
        "puntos_j2": p.puntos_j2,
        "ganador_id": p.ganador_id,
        "ganador_nombre": p.ganador.nombre_jugador if p.ganador else "",
        "mesa": p.mesa,
        "estado": p.estado,
        "estado_display": p.get_estado_display(),
    }
    if include_arbitro:
        arb_nombre = ""
        if p.arbitro:
            arb_nombre = (
                p.arbitro.perfil.display_name
                if hasattr(p.arbitro, "perfil")
                else p.arbitro.username
            )
        data["arbitro_id"] = p.arbitro_id
        data["arbitro_nombre"] = arb_nombre
    return data


def serialize_partido_llave(p: PartidoLlave, include_arbitro: bool = True) -> dict:
    data = {
        "id": p.id,
        "ronda": p.ronda,
        "ronda_nombre": p.ronda_nombre,
        "posicion": p.posicion,
        "es_tercer_lugar": p.es_tercer_lugar,
        "es_bye": p.es_bye,
        "jugador1_id": p.jugador1_id,
        "jugador1_nombre": p.jugador1.nombre_jugador if p.jugador1 else ("BYE" if p.es_bye else "Por definir"),
        "jugador1_club": p.jugador1.club if p.jugador1 else "",
        "jugador2_id": p.jugador2_id,
        "jugador2_nombre": p.jugador2.nombre_jugador if p.jugador2 else ("BYE" if p.es_bye else "Por definir"),
        "jugador2_club": p.jugador2.club if p.jugador2 else "",
        "seed_j1": p.seed_j1,
        "seed_j2": p.seed_j2,
        "sets": p.sets_json or [],
        "sets_j1": p.sets_j1,
        "sets_j2": p.sets_j2,
        "puntos_j1": p.puntos_j1,
        "puntos_j2": p.puntos_j2,
        "ganador_id": p.ganador_id,
        "ganador_nombre": p.ganador.nombre_jugador if p.ganador else "",
        "mesa": p.mesa,
        "estado": p.estado,
        "estado_display": p.get_estado_display(),
        "siguiente_partido_id": p.siguiente_partido_id,
        "siguiente_slot": p.siguiente_slot,
        "elo_aplicado": p.elo_aplicado,
    }
    if include_arbitro:
        arb_nombre = ""
        if p.arbitro:
            arb_nombre = (
                p.arbitro.perfil.display_name
                if hasattr(p.arbitro, "perfil")
                else p.arbitro.username
            )
        data["arbitro_id"] = p.arbitro_id
        data["arbitro_nombre"] = arb_nombre
    return data
