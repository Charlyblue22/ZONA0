"""Servicio financiero de Caja por torneo (cuota por defecto $5.000 CLP)."""

from torneo.models import Inscripcion, MovimientoCaja, Torneo


def calcular_resumen_caja(torneo: Torneo) -> dict:
    cuota = int(torneo.cuota_inscripcion)
    inscripciones = list(torneo.inscripciones.all())
    movimientos = list(torneo.movimientos_caja.all())

    cant_efectivo = 0
    cant_transferencia = 0
    cant_pendiente = 0
    cant_becado = 0
    cant_por_asignar = 0

    recaudado_efectivo = 0
    recaudado_transferencia = 0
    por_cobrar = 0

    for ins in inscripciones:
        monto = ins.monto_pagado if ins.monto_pagado is not None else cuota
        if ins.estado_pago == Inscripcion.EstadoPago.EFECTIVO:
            cant_efectivo += 1
            recaudado_efectivo += monto
        elif ins.estado_pago == Inscripcion.EstadoPago.TRANSFERENCIA:
            cant_transferencia += 1
            recaudado_transferencia += monto
        elif ins.estado_pago == Inscripcion.EstadoPago.PENDIENTE:
            cant_pendiente += 1
            por_cobrar += cuota
        elif ins.estado_pago == Inscripcion.EstadoPago.BECADO:
            cant_becado += 1
        elif ins.estado_pago == Inscripcion.EstadoPago.POR_ASIGNAR:
            cant_por_asignar += 1
            por_cobrar += cuota

    total_premios = sum(
        m.monto for m in movimientos if m.tipo == MovimientoCaja.Tipo.PREMIO
    )
    total_egresos = sum(
        m.monto for m in movimientos if m.tipo == MovimientoCaja.Tipo.EGRESO
    )
    total_ingresos_extra = sum(
        m.monto for m in movimientos if m.tipo == MovimientoCaja.Tipo.INGRESO_EXTRA
    )

    recaudado_inscripciones = recaudado_efectivo + recaudado_transferencia
    recaudado_total = recaudado_inscripciones + total_ingresos_extra
    saldo = recaudado_total - total_premios - total_egresos
    proyeccion = saldo + por_cobrar

    return {
        "cuota_inscripcion": cuota,
        "total_inscritos": len(inscripciones),
        "cantidad_efectivo": cant_efectivo,
        "cantidad_transferencia": cant_transferencia,
        "cantidad_pendiente": cant_pendiente,
        "cantidad_becados": cant_becado,
        "cantidad_por_asignar": cant_por_asignar,
        "recaudado_efectivo": recaudado_efectivo,
        "recaudado_transferencia": recaudado_transferencia,
        "recaudado_inscripciones": recaudado_inscripciones,
        "ingresos_extra": total_ingresos_extra,
        "recaudado_total": recaudado_total,
        "por_cobrar": por_cobrar,
        "becados_valor_referencial": cant_becado * cuota,
        "total_premios": total_premios,
        "total_egresos": total_egresos,
        "saldo": saldo,
        "proyeccion": proyeccion,
    }
