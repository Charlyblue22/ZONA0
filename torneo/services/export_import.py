"""Servicio seguro de exportación e importación JSON de torneos (solo admins, sin sobrescribir torneos ajenos)."""

from datetime import date

from django.db import transaction

from torneo.models import Inscripcion, MovimientoCaja, Torneo
from torneo.permissions import (
    can_manage_torneo,
    get_perfil,
    is_main_admin,
    torneos_visibles_para_usuario,
)


def exportar_torneos_json(user) -> dict:
    """Exporta únicamente los torneos a los que el admin tiene acceso."""
    torneos = torneos_visibles_para_usuario(user).prefetch_related(
        "inscripciones", "movimientos_caja"
    )
    items = []
    for t in torneos:
        items.append(
            {
                "id_origen": t.id,
                "institucion": t.institucion,
                "nombre": t.nombre,
                "categoria": t.categoria,
                "juez": t.juez,
                "fecha": t.fecha.isoformat(),
                "mejor_de_sets": t.mejor_de_sets,
                "cantidad_mesas": t.cantidad_mesas,
                "cantidad_grupos": t.cantidad_grupos,
                "modo": t.modo,
                "estado": t.estado,
                "cuota_inscripcion": t.cuota_inscripcion,
                "podio": {
                    "oro": t.podio_oro,
                    "plata": t.podio_plata,
                    "bronce_1": t.podio_bronce_1,
                    "bronce_2": t.podio_bronce_2,
                },
                "inscripciones": [
                    {
                        "nombre_jugador": i.nombre_jugador,
                        "club": i.club,
                        "estado_pago": i.estado_pago,
                        "monto_pagado": i.monto_pagado,
                        "grupo_numero": i.grupo_numero,
                        "orden_en_grupo": i.orden_en_grupo,
                        "seed_elo": i.seed_elo,
                    }
                    for i in t.inscripciones.all()
                ],
                "movimientos_caja": [
                    {
                        "tipo": m.tipo,
                        "concepto": m.concepto,
                        "monto": m.monto,
                    }
                    for m in t.movimientos_caja.all()
                ],
            }
        )
    return {"version": 1, "sistema": "Zona Cero", "torneos": items}


def importar_torneos_json(user, payload: dict) -> dict:
    """
    Importa torneos desde JSON validando estrictamente:
    - Solo admins pueden importar (verificado también en la vista).
    - NUNCA sobrescribe un torneo existente que pertenezca a otro admin/institución.
    - Si un admin de institución intenta importar un `id_origen` ajeno o de otra institución, se rechaza.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("torneos"), list):
        raise ValueError("El archivo JSON debe contener una lista válida en la clave 'torneos'.")

    perfil = get_perfil(user)
    if not perfil or not perfil.es_admin:
        raise PermissionError("Solo administradores pueden importar datos JSON.")

    es_principal = is_main_admin(user)
    creados = 0
    actualizados = 0
    omitidos_ajenos = 0

    with transaction.atomic():
        for raw in payload["torneos"]:
            if not isinstance(raw, dict):
                continue

            institucion = str(raw.get("institucion") or perfil.institucion or "").strip()
            nombre = str(raw.get("nombre") or "").strip()
            categoria = str(raw.get("categoria") or "General").strip()
            if not nombre or not institucion:
                raise ValueError("Cada torneo debe incluir 'nombre' e 'institucion'.")

            # Admin de institución no puede crear ni importar torneos en otra institución
            if not es_principal and institucion.lower() != perfil.institucion.strip().lower():
                omitidos_ajenos += 1
                continue

            sets_val = int(raw.get("mejor_de_sets", 5))
            if sets_val not in {3, 5, 7}:
                raise ValueError("mejor_de_sets inválido (solo 3, 5 o 7).")
            mesas_val = int(raw.get("cantidad_mesas", 4))
            grupos_val = int(raw.get("cantidad_grupos", 4))
            if not (1 <= mesas_val <= 30) or not (1 <= grupos_val <= 30):
                raise ValueError("Mesas y grupos deben estar entre 1 y 30.")

            fecha_str = raw.get("fecha")
            try:
                fecha_val = date.fromisoformat(fecha_str) if fecha_str else date.today()
            except ValueError as exc:
                raise ValueError(f"Fecha inválida: {fecha_str}") from exc

            id_origen = raw.get("id_origen")
            torneo_obj = None
            if id_origen:
                existente = Torneo.objects.filter(pk=id_origen).first()
                if existente is not None:
                    # Regla de seguridad obligatoria: jamás sobrescribir torneos ajenos
                    if not can_manage_torneo(user, existente):
                        omitidos_ajenos += 1
                        continue
                    torneo_obj = existente

            podio = raw.get("podio") or {}
            campos = {
                "institucion": institucion,
                "nombre": nombre[:160],
                "categoria": categoria[:100],
                "juez": str(raw.get("juez") or "")[:120],
                "fecha": fecha_val,
                "mejor_de_sets": sets_val,
                "cantidad_mesas": mesas_val,
                "cantidad_grupos": grupos_val,
                "modo": raw.get("modo")
                if raw.get("modo") in {Torneo.Modo.GRUPOS, Torneo.Modo.TODOS_CONTRA_TODOS}
                else Torneo.Modo.GRUPOS,
                "estado": raw.get("estado")
                if raw.get("estado")
                in {Torneo.Estado.BORRADOR, Torneo.Estado.ACTIVO, Torneo.Estado.ARCHIVADO}
                else Torneo.Estado.ACTIVO,
                "cuota_inscripcion": max(0, int(raw.get("cuota_inscripcion", 5000))),
                "podio_oro": str(podio.get("oro") or "")[:150],
                "podio_plata": str(podio.get("plata") or "")[:150],
                "podio_bronce_1": str(podio.get("bronce_1") or "")[:150],
                "podio_bronce_2": str(podio.get("bronce_2") or "")[:150],
            }

            if torneo_obj is None:
                torneo_obj = Torneo.objects.create(creado_por=user, **campos)
                creados += 1
            else:
                for k, v in campos.items():
                    setattr(torneo_obj, k, v)
                torneo_obj.save()
                actualizados += 1

            # Importar inscripciones respetando límite de 3 por grupo
            inscripciones_raw = raw.get("inscripciones") or []
            conteo_grupos: dict[int, int] = {}
            for ins in inscripciones_raw:
                if not isinstance(ins, dict):
                    continue
                j_nombre = str(ins.get("nombre_jugador") or "").strip()[:150]
                if not j_nombre:
                    continue
                g_num = ins.get("grupo_numero")
                if g_num is not None:
                    g_num = int(g_num)
                    if not (1 <= g_num <= torneo_obj.cantidad_grupos):
                        g_num = None
                    elif torneo_obj.modo == Torneo.Modo.GRUPOS:
                        if conteo_grupos.get(g_num, 0) >= 3:
                            g_num = None
                        else:
                            conteo_grupos[g_num] = conteo_grupos.get(g_num, 0) + 1

                pago_val = ins.get("estado_pago", Inscripcion.EstadoPago.PENDIENTE)
                if pago_val not in set(Inscripcion.EstadoPago.values):
                    pago_val = Inscripcion.EstadoPago.PENDIENTE

                Inscripcion.objects.update_or_create(
                    torneo=torneo_obj,
                    nombre_jugador=j_nombre,
                    defaults={
                        "club": str(ins.get("club") or "")[:120],
                        "estado_pago": pago_val,
                        "monto_pagado": ins.get("monto_pagado"),
                        "grupo_numero": g_num,
                        "orden_en_grupo": int(ins.get("orden_en_grupo") or 0),
                        "seed_elo": int(ins.get("seed_elo") or 1200),
                    },
                )

            for mov in raw.get("movimientos_caja") or []:
                if not isinstance(mov, dict):
                    continue
                tipo_m = mov.get("tipo", MovimientoCaja.Tipo.PREMIO)
                if tipo_m not in set(MovimientoCaja.Tipo.values):
                    continue
                concepto = str(mov.get("concepto") or "").strip()[:160]
                monto_m = int(mov.get("monto") or 0)
                if concepto and monto_m > 0:
                    MovimientoCaja.objects.get_or_create(
                        torneo=torneo_obj,
                        tipo=tipo_m,
                        concepto=concepto,
                        monto=monto_m,
                        defaults={"registrado_por": user},
                    )

    return {
        "creados": creados,
        "actualizados": actualizados,
        "omitidos_ajenos": omitidos_ajenos,
    }
