"""Vistas y endpoints API para clasificación a llaves ITTF, resultados de llave, ELO automático y podio."""

from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from torneo.models import EstadoPartido, Inscripcion, PartidoLlave, RolUsuario, Torneo
from torneo.permissions import can_manage_torneo, can_operate_torneo, require_roles
from torneo.services.elo import aplicar_elo_partido_llave, revertir_elo_torneo
from torneo.services.posiciones import evaluar_sets_partido
from torneo.services.siembra_ittf import (
    ClasificadoGrupo,
    nombre_ronda,
    sembrar_llave_ittf,
)
from torneo.views.grupos import (
    _construir_resumen_grupos,
    sincronizar_partidos_grupos_auto,
)
from torneo.views.helpers import (
    get_torneo_or_404,
    parse_json_body,
    serialize_partido_llave,
)


def _serializar_cuadro_llaves(torneo: Torneo, include_arbitro: bool = True) -> dict:
    partidos = list(
        torneo.partidos_llave.select_related(
            "jugador1", "jugador2", "ganador", "arbitro", "arbitro__perfil"
        ).order_by("es_tercer_lugar", "ronda", "posicion", "id")
    )
    rondas_map: dict[int, dict] = {}
    tercer_lugar = None
    for p in partidos:
        s = serialize_partido_llave(p, include_arbitro=include_arbitro)
        if p.es_tercer_lugar:
            tercer_lugar = s
            continue
        if p.ronda not in rondas_map:
            rondas_map[p.ronda] = {
                "ronda": p.ronda,
                "ronda_nombre": p.ronda_nombre,
                "partidos": [],
            }
        rondas_map[p.ronda]["partidos"].append(s)

    rondas = [rondas_map[k] for k in sorted(rondas_map.keys())]
    return {
        "rondas": rondas,
        "tercer_lugar": tercer_lugar,
        "podio": {
            "oro": torneo.podio_oro,
            "plata": torneo.podio_plata,
            "bronce_1": torneo.podio_bronce_1,
            "bronce_2": torneo.podio_bronce_2,
        },
    }


def _actualizar_podio_desde_llaves(torneo: Torneo) -> None:
    """Actualiza el podio del torneo desde Final, 3er Lugar y Semifinales."""
    partidos = list(
        torneo.partidos_llave.select_related("jugador1", "jugador2", "ganador")
    )
    principales = [p for p in partidos if not p.es_tercer_lugar]
    if not principales:
        return
    max_ronda = max(p.ronda for p in principales)
    final = next((p for p in principales if p.ronda == max_ronda), None)
    semis = [p for p in principales if p.ronda == max_ronda - 1]
    tercer = next((p for p in partidos if p.es_tercer_lugar), None)

    oro = ""
    plata = ""
    bronce_1 = ""
    bronce_2 = ""

    if final and final.estado == EstadoPartido.TERMINADO and final.ganador:
        oro = final.ganador.nombre_jugador
        if final.jugador1_id == final.ganador_id and final.jugador2:
            plata = final.jugador2.nombre_jugador
        elif final.jugador2_id == final.ganador_id and final.jugador1:
            plata = final.jugador1.nombre_jugador

    perdedores_semi = []
    for sm in semis:
        if sm.estado == EstadoPartido.TERMINADO and sm.ganador and not sm.es_bye:
            perd = sm.jugador2 if sm.ganador_id == sm.jugador1_id else sm.jugador1
            if perd:
                perdedores_semi.append(perd.nombre_jugador)

    if tercer and tercer.estado == EstadoPartido.TERMINADO and tercer.ganador:
        bronce_1 = tercer.ganador.nombre_jugador
        otro = (
            tercer.jugador2
            if tercer.ganador_id == tercer.jugador1_id
            else tercer.jugador1
        )
        bronce_2 = otro.nombre_jugador if otro else ""
    else:
        if len(perdedores_semi) >= 1:
            bronce_1 = perdedores_semi[0]
        if len(perdedores_semi) >= 2:
            bronce_2 = perdedores_semi[1]

    torneo.podio_oro = oro
    torneo.podio_plata = plata
    torneo.podio_bronce_1 = bronce_1
    torneo.podio_bronce_2 = bronce_2
    torneo.save(
        update_fields=["podio_oro", "podio_plata", "podio_bronce_1", "podio_bronce_2"]
    )


@require_GET
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_llaves_detalle(request, torneo_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para ver estas llaves."},
            status=403,
        )
    cuadro = _serializar_cuadro_llaves(torneo, include_arbitro=True)
    arbitros = [
        {
            "id": u.id,
            "nombre": u.perfil.display_name if hasattr(u, "perfil") else u.username,
        }
        for u in torneo.arbitros_asignados.select_related("perfil")
    ]
    return JsonResponse(
        {
            "ok": True,
            "torneo_id": torneo.id,
            "torneo_nombre": torneo.nombre,
            "mejor_de_sets": torneo.mejor_de_sets,
            "cantidad_mesas": torneo.cantidad_mesas,
            "arbitros": arbitros,
            **cuadro,
        }
    )


@require_GET
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_clasificacion_detalle(request, torneo_id: int):
    """
    Devuelve la tabla de Clasificación (1° y 2° de cada grupo 1..cantidad_grupos)
    para mostrar clasificados definidos, grupos 'POR DEFINIR' y total de clasificados.
    """
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para ver la clasificación."},
            status=403,
        )

    sincronizar_partidos_grupos_auto(torneo)
    resumen = _construir_resumen_grupos(torneo)
    grupos_map = {g["grupo_numero"]: g for g in resumen["grupos"]}

    filas = []
    total_clasificados = 0

    if torneo.modo == Torneo.Modo.TODOS_CONTRA_TODOS:
        g = grupos_map.get(1)
        pos = (g or {}).get("posiciones") or []
        terminado = bool(g and g.get("estado_luz") == "TERMINADO" and len(pos) >= 2)
        p1 = pos[0]["nombre_jugador"] if terminado else None
        p2 = pos[1]["nombre_jugador"] if terminado else None
        if terminado:
            total_clasificados += 2
        filas.append(
            {
                "grupo_numero": 1,
                "titulo": "TODOS CONTRA TODOS",
                "estado_luz": (g or {}).get("estado_luz", "SIN_PARTIDOS"),
                "definido": terminado,
                "primero": p1,
                "segundo": p2,
            }
        )
    else:
        for num in range(1, torneo.cantidad_grupos + 1):
            g = grupos_map.get(num)
            pos = (g or {}).get("posiciones") or []
            terminado = bool(g and g.get("estado_luz") == "TERMINADO" and len(pos) >= 2)
            p1 = pos[0]["nombre_jugador"] if terminado else None
            p2 = pos[1]["nombre_jugador"] if terminado else None
            if terminado:
                total_clasificados += 2
            filas.append(
                {
                    "grupo_numero": num,
                    "titulo": f"GRUPO {num}",
                    "estado_luz": (g or {}).get("estado_luz", "SIN_PARTIDOS"),
                    "definido": terminado,
                    "primero": p1,
                    "segundo": p2,
                }
            )

    return JsonResponse(
        {
            "ok": True,
            "torneo_id": torneo.id,
            "torneo_nombre": torneo.nombre,
            "modo": torneo.modo,
            "total_clasificados": total_clasificados,
            "filas": filas,
        }
    )


@require_POST
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_generar_llaves(request, torneo_id: int):
    """
    Clasifica automáticamente a 1° y 2° de cada grupo y siembra el cuadro estilo ITTF:
    - BYEs para mejores cabezas de serie.
    - 1° y 2° del mismo grupo en mitades opuestas.
    - Avance automático de BYEs a Ronda 2.
    """
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para generar llaves."},
            status=403,
        )

    resumen = _construir_resumen_grupos(torneo)
    clasificados: list[ClasificadoGrupo] = []

    if torneo.modo == Torneo.Modo.TODOS_CONTRA_TODOS:
        # En emergencia Todos contra Todos se puede fijar podio directo o generar llave de los top 2/4
        grupos = resumen["grupos"]
        if not grupos or len(grupos[0]["posiciones"]) < 2:
            return JsonResponse(
                {"ok": False, "error": "Se requieren al menos 2 jugadores en la tabla."},
                status=400,
            )
        posiciones = grupos[0]["posiciones"]
        top_n = 4 if len(posiciones) >= 4 else 2
        for idx, fila in enumerate(posiciones[:top_n]):
            clasificados.append(
                ClasificadoGrupo(
                    inscripcion_id=fila["inscripcion_id"],
                    nombre_jugador=fila["nombre_jugador"],
                    club=fila["club"],
                    grupo_numero=(idx % 2) + 1,
                    puesto_grupo=1 if idx < (top_n // 2) else 2,
                    puntos_tabla=fila["puntos_tabla"],
                    diff_sets=fila["diff_sets"],
                    diff_tantos=fila["diff_tantos"],
                    seed_elo=fila["seed_elo"],
                )
            )
    else:
        for g in resumen["grupos"]:
            pos = g["posiciones"]
            if len(pos) < 2:
                continue
            for puesto in (1, 2):
                fila = pos[puesto - 1]
                clasificados.append(
                    ClasificadoGrupo(
                        inscripcion_id=fila["inscripcion_id"],
                        nombre_jugador=fila["nombre_jugador"],
                        club=fila["club"],
                        grupo_numero=g["grupo_numero"],
                        puesto_grupo=puesto,
                        puntos_tabla=fila["puntos_tabla"],
                        diff_sets=fila["diff_sets"],
                        diff_tantos=fila["diff_tantos"],
                        seed_elo=fila["seed_elo"],
                    )
                )

    if len(clasificados) < 2:
        return JsonResponse(
            {
                "ok": False,
                "error": "No hay suficientes clasificados (se requieren al menos 2 jugadores en grupos).",
            },
            status=400,
        )

    try:
        siembra = sembrar_llave_ittf(clasificados)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    tamano = siembra["tamano_cuadro"]
    total_rondas = siembra["total_rondas"]

    # Si ya existía ELO aplicado a llaves de este torneo, revertir antes de regenerar
    if torneo.partidos_llave.filter(elo_aplicado=True).exists():
        revertir_elo_torneo(torneo.id, actor_user_id=request.user.id)

    with transaction.atomic():
        torneo.partidos_llave.all().delete()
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

        # Crear todas las rondas desde la Final hacia atrás para enlazar `siguiente_partido`
        rondas_objs: dict[int, list[PartidoLlave]] = {}
        for r in range(total_rondas, 0, -1):
            tamano_ronda = 1 << (total_rondas - r + 1)
            cant_partidos = tamano_ronda // 2
            r_nombre = nombre_ronda(tamano_ronda)
            lista_r = []
            for pos in range(1, cant_partidos + 1):
                sig = None
                sig_slot = None
                if r < total_rondas:
                    sig = rondas_objs[r + 1][(pos - 1) // 2]
                    sig_slot = 1 if (pos % 2 == 1) else 2
                p_obj = PartidoLlave.objects.create(
                    torneo=torneo,
                    ronda=r,
                    ronda_nombre=r_nombre,
                    posicion=pos,
                    siguiente_partido=sig,
                    siguiente_slot=sig_slot,
                )
                lista_r.append(p_obj)
            rondas_objs[r] = lista_r

        # Partido de 3er lugar cuando hay al menos semifinales
        if total_rondas >= 2:
            PartidoLlave.objects.create(
                torneo=torneo,
                ronda=total_rondas,
                ronda_nombre="3er Lugar",
                posicion=2,
                es_tercer_lugar=True,
            )

        # Poblar Ronda 1 con la siembra ITTF y avanzar BYEs automáticamente
        for idx, p_sem in enumerate(siembra["partidos_ronda_1"]):
            p_db = rondas_objs[1][idx]
            p_db.jugador1_id = p_sem.jugador1.inscripcion_id if p_sem.jugador1 else None
            p_db.jugador2_id = p_sem.jugador2.inscripcion_id if p_sem.jugador2 else None
            p_db.seed_j1 = p_sem.seed_j1
            p_db.seed_j2 = p_sem.seed_j2
            p_db.es_bye = p_sem.es_bye

            if p_sem.es_bye:
                ganador_id = p_db.jugador1_id or p_db.jugador2_id
                ganador_seed = p_db.seed_j1 if p_db.jugador1_id else p_db.seed_j2
                p_db.ganador_id = ganador_id
                p_db.estado = EstadoPartido.TERMINADO
                if p_db.siguiente_partido_id:
                    sig = p_db.siguiente_partido
                    if p_db.siguiente_slot == 1:
                        sig.jugador1_id = ganador_id
                        sig.seed_j1 = ganador_seed
                    else:
                        sig.jugador2_id = ganador_id
                        sig.seed_j2 = ganador_seed
                    sig.save(update_fields=["jugador1", "jugador2", "seed_j1", "seed_j2"])
            p_db.save()

    cuadro = _serializar_cuadro_llaves(torneo, include_arbitro=True)
    return JsonResponse(
        {
            "ok": True,
            "tamano_cuadro": tamano,
            "clasificados": len(clasificados),
            **cuadro,
        }
    )


@require_POST
@require_roles(
    RolUsuario.ADMIN_PRINCIPAL,
    RolUsuario.ADMIN_INSTITUCION,
    RolUsuario.ARBITRO,
    api=True,
)
def api_partido_llave_actualizar(request, torneo_id: int, partido_id: int):
    torneo = get_torneo_or_404(torneo_id)
    if not can_operate_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos para operar esta llave."},
            status=403,
        )

    partido = get_object_or_404(
        PartidoLlave.objects.select_related(
            "torneo", "jugador1", "jugador2", "siguiente_partido"
        ),
        pk=partido_id,
        torneo=torneo,
    )
    if partido.es_bye:
        return JsonResponse(
            {"ok": False, "error": "Los partidos BYE avanzan automáticamente y no se editan."},
            status=400,
        )
    if not partido.jugador1_id or not partido.jugador2_id:
        return JsonResponse(
            {"ok": False, "error": "Ambos jugadores deben estar definidos para registrar resultado."},
            status=400,
        )

    data, err = parse_json_body(request)
    if err:
        return err

    if "mesa" in data:
        mesa_raw = data["mesa"]
        if mesa_raw in ("", None, 0):
            partido.mesa = None
        else:
            try:
                mesa = int(mesa_raw)
            except (TypeError, ValueError):
                return JsonResponse({"ok": False, "error": "Mesa inválida."}, status=400)
            if not (1 <= mesa <= torneo.cantidad_mesas):
                return JsonResponse(
                    {
                        "ok": False,
                        "error": f"La mesa debe estar entre 1 y {torneo.cantidad_mesas}.",
                    },
                    status=400,
                )
            partido.mesa = mesa

    if "arbitro_id" in data:
        arb_raw = data["arbitro_id"]
        if arb_raw in ("", None, 0):
            partido.arbitro = None
        else:
            try:
                arb_id = int(arb_raw)
            except (TypeError, ValueError):
                return JsonResponse(
                    {"ok": False, "error": "Árbitro inválido."}, status=400
                )
            if not torneo.arbitros_asignados.filter(pk=arb_id).exists():
                return JsonResponse(
                    {
                        "ok": False,
                        "error": "El árbitro seleccionado no está asignado a este torneo.",
                    },
                    status=400,
                )
            partido.arbitro_id = arb_id

    if "sets_j1" in data or "sets_j2" in data:
        try:
            s1 = int(data.get("sets_j1") if data.get("sets_j1") not in ("", None) else 0)
            s2 = int(data.get("sets_j2") if data.get("sets_j2") not in ("", None) else 0)
        except (TypeError, ValueError):
            return JsonResponse(
                {"ok": False, "error": "Los sets deben ser números enteros válidos."},
                status=400,
            )

        sets_para_ganar = torneo.sets_para_ganar
        if s1 < 0 or s2 < 0 or s1 > sets_para_ganar or s2 > sets_para_ganar:
            return JsonResponse(
                {
                    "ok": False,
                    "error": f"En formato mejor de {torneo.mejor_de_sets}, cada jugador puede tener entre 0 y {sets_para_ganar} sets.",
                },
                status=400,
            )
        if s1 == sets_para_ganar and s2 == sets_para_ganar:
            return JsonResponse(
                {
                    "ok": False,
                    "error": f"No pueden empatar en {sets_para_ganar}-{sets_para_ganar} sets.",
                },
                status=400,
            )
        if s1 + s2 > torneo.mejor_de_sets:
            return JsonResponse(
                {
                    "ok": False,
                    "error": f"La suma de sets no puede superar {torneo.mejor_de_sets}.",
                },
                status=400,
            )

        partido.sets_json = []
        partido.sets_j1 = s1
        partido.sets_j2 = s2
        partido.puntos_j1 = 0
        partido.puntos_j2 = 0

        if s1 == sets_para_ganar:
            partido.ganador_id = partido.jugador1_id
            partido.estado = EstadoPartido.TERMINADO
        elif s2 == sets_para_ganar:
            partido.ganador_id = partido.jugador2_id
            partido.estado = EstadoPartido.TERMINADO
        else:
            partido.ganador = None
            if s1 > 0 or s2 > 0:
                partido.estado = EstadoPartido.EN_PROCESO
            elif "estado" not in data:
                partido.estado = EstadoPartido.POR_COMENZAR
    elif "sets" in data:
        try:
            evaluacion = evaluar_sets_partido(
                data["sets"], mejor_de_sets=torneo.mejor_de_sets
            )
        except ValueError as exc:
            return JsonResponse({"ok": False, "error": str(exc)}, status=400)

        partido.sets_json = evaluacion["sets"]
        partido.sets_j1 = evaluacion["sets_j1"]
        partido.sets_j2 = evaluacion["sets_j2"]
        partido.puntos_j1 = evaluacion["puntos_j1"]
        partido.puntos_j2 = evaluacion["puntos_j2"]

        if evaluacion["ganador_slot"] == 1:
            partido.ganador_id = partido.jugador1_id
            partido.estado = EstadoPartido.TERMINADO
        elif evaluacion["ganador_slot"] == 2:
            partido.ganador_id = partido.jugador2_id
            partido.estado = EstadoPartido.TERMINADO
        else:
            partido.ganador = None
            if evaluacion["sets"]:
                partido.estado = EstadoPartido.EN_PROCESO
            elif "estado" not in data:
                partido.estado = EstadoPartido.POR_COMENZAR

    if "estado" in data and data["estado"] in set(EstadoPartido.values):
        nuevo_est = data["estado"]
        if nuevo_est == EstadoPartido.TERMINADO and not partido.ganador_id:
            return JsonResponse(
                {
                    "ok": False,
                    "error": "Completa los sets hasta definir ganador para terminar el partido.",
                },
                status=400,
            )
        if nuevo_est != EstadoPartido.TERMINADO and not partido.ganador_id:
            partido.estado = nuevo_est

    with transaction.atomic():
        partido.save()

        if partido.estado == EstadoPartido.TERMINADO and partido.ganador_id:
            # Avanzar ganador al siguiente partido
            gan_seed = (
                partido.seed_j1
                if partido.ganador_id == partido.jugador1_id
                else partido.seed_j2
            )
            if partido.siguiente_partido_id:
                sig = partido.siguiente_partido
                if partido.siguiente_slot == 1:
                    sig.jugador1_id = partido.ganador_id
                    sig.seed_j1 = gan_seed
                else:
                    sig.jugador2_id = partido.ganador_id
                    sig.seed_j2 = gan_seed
                sig.save(update_fields=["jugador1", "jugador2", "seed_j1", "seed_j2"])

            # Si es semifinal, enviar perdedor al partido de 3er lugar
            if not partido.es_tercer_lugar and partido.ronda_nombre == "Semifinal":
                tercer = torneo.partidos_llave.filter(es_tercer_lugar=True).first()
                if tercer:
                    perdedor_id = (
                        partido.jugador2_id
                        if partido.ganador_id == partido.jugador1_id
                        else partido.jugador1_id
                    )
                    perd_seed = (
                        partido.seed_j2
                        if partido.ganador_id == partido.jugador1_id
                        else partido.seed_j1
                    )
                    if partido.posicion == 1:
                        tercer.jugador1_id = perdedor_id
                        tercer.seed_j1 = perd_seed
                    else:
                        tercer.jugador2_id = perdedor_id
                        tercer.seed_j2 = perd_seed
                    tercer.save(update_fields=["jugador1", "jugador2", "seed_j1", "seed_j2"])

            _actualizar_podio_desde_llaves(torneo)

    # Aplicar ELO fuera de la transacción de `default` (usa BD separada `ranking_elo`)
    elo_aplicado_ahora = False
    if partido.estado == EstadoPartido.TERMINADO and partido.ganador_id:
        elo_aplicado_ahora = aplicar_elo_partido_llave(
            partido, actor_user_id=request.user.id
        )

    partido.refresh_from_db()
    torneo.refresh_from_db()
    cuadro = _serializar_cuadro_llaves(torneo, include_arbitro=True)
    return JsonResponse(
        {
            "ok": True,
            "partido": serialize_partido_llave(partido),
            "elo_aplicado_ahora": elo_aplicado_ahora,
            **cuadro,
        }
    )


@require_POST
@require_roles(RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION, api=True)
def api_fijar_podio_tct(request, torneo_id: int):
    """En modo Todos contra Todos, guarda el podio directo desde la tabla de posiciones."""
    torneo = get_torneo_or_404(torneo_id)
    if not can_manage_torneo(request.user, torneo):
        return JsonResponse(
            {"ok": False, "error": "No tienes permisos sobre este torneo."}, status=403
        )
    resumen = _construir_resumen_grupos(torneo)
    if not resumen["grupos"]:
        return JsonResponse(
            {"ok": False, "error": "No hay tabla de posiciones generada."}, status=400
        )
    pos = resumen["grupos"][0]["posiciones"]
    torneo.podio_oro = pos[0]["nombre_jugador"] if len(pos) >= 1 else ""
    torneo.podio_plata = pos[1]["nombre_jugador"] if len(pos) >= 2 else ""
    torneo.podio_bronce_1 = pos[2]["nombre_jugador"] if len(pos) >= 3 else ""
    torneo.podio_bronce_2 = pos[3]["nombre_jugador"] if len(pos) >= 4 else ""
    torneo.save(
        update_fields=["podio_oro", "podio_plata", "podio_bronce_1", "podio_bronce_2"]
    )
    return JsonResponse(
        {
            "ok": True,
            "podio": {
                "oro": torneo.podio_oro,
                "plata": torneo.podio_plata,
                "bronce_1": torneo.podio_bronce_1,
                "bronce_2": torneo.podio_bronce_2,
            },
        }
    )
