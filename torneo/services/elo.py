"""Servicio de Ranking ELO en BD separada `ranking_elo`."""

from dataclasses import dataclass
import re

from django.db import transaction

from ranking_elo.models import HistorialElo, PerfilElo
from torneo.models import EstadoPartido, PartidoLlave, Torneo

ELO_INICIAL = 1200
ELO_MINIMO = 600
UMBRAL_PARTIDOS_K32 = 15
K_NUEVO = 32
K_ESTABLE = 24
BONO_K_LLAVES = 6
VARIACION_MINIMA = 2


@dataclass
class ResultadoCalculoElo:
    factor_k: int
    delta_ganador: int
    delta_perdedor: int
    elo_nuevo_ganador: int
    elo_nuevo_perdedor: int


def normalizar_clave_jugador(nombre: str, user_id: int | None = None) -> str:
    """Genera una clave estable para identificar a un jugador dentro de (institución, categoría)."""
    limpio = re.sub(r"\s+", " ", (nombre or "").strip().lower())
    return limpio or (f"user:{user_id}" if user_id else "desconocido")


def calcular_variacion_elo(
    elo_ganador: int,
    partidos_ganador: int,
    elo_perdedor: int,
    partidos_perdedor: int,
    es_llave: bool = True,
) -> ResultadoCalculoElo:
    """
    Calcula la variación ELO respetando estrictamente las reglas de Zona Cero:
    - Inicial: 1200, Mínimo: 600.
    - K = 32 si alguno de los dos jugadores tiene < 15 partidos, si no K = 24.
    - +6 en llaves finales.
    - Variación mínima de 2 puntos.
    """
    k_base = (
        K_NUEVO
        if (partidos_ganador < UMBRAL_PARTIDOS_K32 or partidos_perdedor < UMBRAL_PARTIDOS_K32)
        else K_ESTABLE
    )
    k_efectivo = k_base + (BONO_K_LLAVES if es_llave else 0)

    esperado_ganador = 1.0 / (1.0 + 10.0 ** ((elo_perdedor - elo_ganador) / 400.0))
    delta_bruto = round(k_efectivo * (1.0 - esperado_ganador))
    delta = max(VARIACION_MINIMA, int(delta_bruto))

    nuevo_ganador = elo_ganador + delta
    nuevo_perdedor = max(ELO_MINIMO, elo_perdedor - delta)
    delta_real_perdedor = nuevo_perdedor - elo_perdedor

    return ResultadoCalculoElo(
        factor_k=k_efectivo,
        delta_ganador=delta,
        delta_perdedor=delta_real_perdedor,
        elo_nuevo_ganador=nuevo_ganador,
        elo_nuevo_perdedor=nuevo_perdedor,
    )


def obtener_o_crear_perfil_elo(
    institucion: str,
    categoria: str,
    nombre_jugador: str,
    club: str = "",
    jugador_user_id: int | None = None,
) -> PerfilElo:
    clave = normalizar_clave_jugador(nombre_jugador, jugador_user_id)
    perfil, creado = PerfilElo.objects.using("ranking_elo").get_or_create(
        institucion=institucion.strip(),
        categoria=categoria.strip(),
        jugador_clave=clave,
        defaults={
            "jugador_nombre": nombre_jugador.strip(),
            "jugador_user_id": jugador_user_id,
            "club": club.strip(),
            "elo_actual": ELO_INICIAL,
            "max_elo": ELO_INICIAL,
        },
    )
    actualizaciones = {}
    if club and not perfil.club:
        actualizaciones["club"] = club.strip()
    if jugador_user_id and not perfil.jugador_user_id:
        actualizaciones["jugador_user_id"] = jugador_user_id
    if actualizaciones and not creado:
        PerfilElo.objects.using("ranking_elo").filter(pk=perfil.pk).update(
            **actualizaciones
        )
        perfil.refresh_from_db(using="ranking_elo")
    return perfil


def consultar_elo_actual(institucion: str, categoria: str, nombre_jugador: str) -> int:
    clave = normalizar_clave_jugador(nombre_jugador)
    perfil = (
        PerfilElo.objects.using("ranking_elo")
        .filter(
            institucion=institucion.strip(),
            categoria=categoria.strip(),
            jugador_clave=clave,
        )
        .first()
    )
    return perfil.elo_actual if perfil else ELO_INICIAL


def aplicar_elo_partido_llave(
    partido: PartidoLlave, actor_user_id: int | None = None
) -> bool:
    """
    Aplica puntuación ELO a un partido de llave final terminado (nunca BYE, nunca grupos).
    Es idempotente: no vuelve a puntuar si ya existe historial activo para `partido.id`.
    """
    if (
        partido.es_bye
        or partido.estado != EstadoPartido.TERMINADO
        or not partido.ganador_id
        or not partido.jugador1_id
        or not partido.jugador2_id
    ):
        return False

    ya_existe = (
        HistorialElo.objects.using("ranking_elo")
        .filter(
            partido_llave_id=partido.id,
            tipo=HistorialElo.TipoMovimiento.LLAVE,
            revertido=False,
        )
        .exists()
    )
    if ya_existe:
        if not partido.elo_aplicado:
            PartidoLlave.objects.filter(pk=partido.pk).update(elo_aplicado=True)
        return False

    torneo = partido.torneo
    ganador_ins = (
        partido.jugador1 if partido.ganador_id == partido.jugador1_id else partido.jugador2
    )
    perdedor_ins = (
        partido.jugador2 if partido.ganador_id == partido.jugador1_id else partido.jugador1
    )

    with transaction.atomic(using="ranking_elo"):
        p_gan = obtener_o_crear_perfil_elo(
            institucion=torneo.institucion,
            categoria=torneo.categoria,
            nombre_jugador=ganador_ins.nombre_jugador,
            club=ganador_ins.club,
            jugador_user_id=ganador_ins.jugador_user_id,
        )
        p_per = obtener_o_crear_perfil_elo(
            institucion=torneo.institucion,
            categoria=torneo.categoria,
            nombre_jugador=perdedor_ins.nombre_jugador,
            club=perdedor_ins.club,
            jugador_user_id=perdedor_ins.jugador_user_id,
        )

        res = calcular_variacion_elo(
            elo_ganador=p_gan.elo_actual,
            partidos_ganador=p_gan.partidos_jugados,
            elo_perdedor=p_per.elo_actual,
            partidos_perdedor=p_per.partidos_jugados,
            es_llave=True,
        )

        elo_ant_gan = p_gan.elo_actual
        elo_ant_per = p_per.elo_actual

        p_gan.elo_actual = res.elo_nuevo_ganador
        p_gan.partidos_jugados += 1
        p_gan.victorias += 1
        p_gan.max_elo = max(p_gan.max_elo, p_gan.elo_actual)
        p_gan.save(using="ranking_elo")

        p_per.elo_actual = res.elo_nuevo_perdedor
        p_per.partidos_jugados += 1
        p_per.derrotas += 1
        p_per.save(using="ranking_elo")

        HistorialElo.objects.using("ranking_elo").create(
            perfil=p_gan,
            tipo=HistorialElo.TipoMovimiento.LLAVE,
            torneo_id=torneo.id,
            torneo_nombre=torneo.nombre,
            partido_llave_id=partido.id,
            rival_nombre=perdedor_ins.nombre_jugador,
            rival_elo_previo=elo_ant_per,
            resultado=HistorialElo.Resultado.VICTORIA,
            elo_anterior=elo_ant_gan,
            delta=res.delta_ganador,
            elo_nuevo=res.elo_nuevo_ganador,
            factor_k=res.factor_k,
            motivo=f"Llave {partido.ronda_nombre}",
            creado_por_user_id=actor_user_id,
        )
        HistorialElo.objects.using("ranking_elo").create(
            perfil=p_per,
            tipo=HistorialElo.TipoMovimiento.LLAVE,
            torneo_id=torneo.id,
            torneo_nombre=torneo.nombre,
            partido_llave_id=partido.id,
            rival_nombre=ganador_ins.nombre_jugador,
            rival_elo_previo=elo_ant_gan,
            resultado=HistorialElo.Resultado.DERROTA,
            elo_anterior=elo_ant_per,
            delta=res.delta_perdedor,
            elo_nuevo=res.elo_nuevo_perdedor,
            factor_k=res.factor_k,
            motivo=f"Llave {partido.ronda_nombre}",
            creado_por_user_id=actor_user_id,
        )

    PartidoLlave.objects.filter(pk=partido.pk).update(elo_aplicado=True)
    return True


def sincronizar_elo_torneo(torneo: Torneo, actor_user_id: int | None = None) -> int:
    """Sincroniza todos los partidos terminados de llave final de un torneo que no hayan puntuado."""
    partidos = (
        PartidoLlave.objects.filter(
            torneo=torneo,
            estado=EstadoPartido.TERMINADO,
            es_bye=False,
        )
        .select_related("torneo", "jugador1", "jugador2", "ganador")
        .order_by("ronda", "es_tercer_lugar", "posicion", "id")
    )
    aplicados = 0
    for partido in partidos:
        if aplicar_elo_partido_llave(partido, actor_user_id=actor_user_id):
            aplicados += 1
    Torneo.objects.filter(pk=torneo.pk).update(elo_sincronizado=True)
    return aplicados


def recalcular_perfil_desde_historial(perfil: PerfilElo) -> PerfilElo:
    """Reconstruye `elo_actual`, `partidos_jugados`, `victorias`, `derrotas` y `max_elo` desde historial activo."""
    eventos = list(
        HistorialElo.objects.using("ranking_elo")
        .filter(perfil=perfil, revertido=False)
        .exclude(tipo=HistorialElo.TipoMovimiento.REVERSION)
        .order_by("creado_en", "id")
    )
    elo = ELO_INICIAL
    max_elo = ELO_INICIAL
    partidos = 0
    victorias = 0
    derrotas = 0

    for ev in eventos:
        elo = max(ELO_MINIMO, elo + ev.delta)
        max_elo = max(max_elo, elo)
        if ev.tipo == HistorialElo.TipoMovimiento.LLAVE:
            partidos += 1
            if ev.resultado == HistorialElo.Resultado.VICTORIA:
                victorias += 1
            elif ev.resultado == HistorialElo.Resultado.DERROTA:
                derrotas += 1

    perfil.elo_actual = elo
    perfil.max_elo = max_elo
    perfil.partidos_jugados = partidos
    perfil.victorias = victorias
    perfil.derrotas = derrotas
    perfil.save(using="ranking_elo")
    return perfil


def revertir_elo_torneo(torneo_id: int, actor_user_id: int | None = None) -> int:
    """
    Reversión automática al borrar un torneo:
    Marca como revertidos todos los movimientos de `torneo_id` y recalcula cada perfil afectado
    dejando registro de auditoría en `HistorialElo`.
    """
    with transaction.atomic(using="ranking_elo"):
        qs = HistorialElo.objects.using("ranking_elo").filter(
            torneo_id=torneo_id,
            revertido=False,
        )
        perfiles_ids = list(qs.values_list("perfil_id", flat=True).distinct())
        if not perfiles_ids:
            return 0

        # Guardar elo previo para auditoría de reversión
        perfiles = list(
            PerfilElo.objects.using("ranking_elo").filter(id__in=perfiles_ids)
        )
        previos = {p.id: p.elo_actual for p in perfiles}
        torneo_nombre = qs.values_list("torneo_nombre", flat=True).first() or f"Torneo #{torneo_id}"

        count = qs.update(revertido=True)

        for perfil in perfiles:
            elo_ant = previos[perfil.id]
            recalcular_perfil_desde_historial(perfil)
            HistorialElo.objects.using("ranking_elo").create(
                perfil=perfil,
                tipo=HistorialElo.TipoMovimiento.REVERSION,
                torneo_id=torneo_id,
                torneo_nombre=torneo_nombre,
                resultado=HistorialElo.Resultado.AJUSTE,
                elo_anterior=elo_ant,
                delta=perfil.elo_actual - elo_ant,
                elo_nuevo=perfil.elo_actual,
                motivo=f"Reversión automática por eliminación de torneo '{torneo_nombre}'",
                creado_por_user_id=actor_user_id,
            )
        return count


def ajuste_manual_elo(
    perfil: PerfilElo,
    valor: int,
    motivo: str,
    actor_user_id: int | None = None,
    modo: str = "delta",
) -> HistorialElo:
    """Permite ajustar manualmente el ELO (por delta o valor absoluto) respetando piso 600."""
    with transaction.atomic(using="ranking_elo"):
        perfil.refresh_from_db(using="ranking_elo")
        elo_ant = perfil.elo_actual
        if modo == "absoluto":
            elo_nuevo = max(ELO_MINIMO, int(valor))
        else:
            elo_nuevo = max(ELO_MINIMO, elo_ant + int(valor))
        delta = elo_nuevo - elo_ant

        perfil.elo_actual = elo_nuevo
        perfil.max_elo = max(perfil.max_elo, elo_nuevo)
        perfil.save(using="ranking_elo")

        return HistorialElo.objects.using("ranking_elo").create(
            perfil=perfil,
            tipo=HistorialElo.TipoMovimiento.AJUSTE_MANUAL,
            resultado=HistorialElo.Resultado.AJUSTE,
            elo_anterior=elo_ant,
            delta=delta,
            elo_nuevo=elo_nuevo,
            motivo=(motivo or "Ajuste manual por administrador").strip()[:240],
            creado_por_user_id=actor_user_id,
        )


def depurar_elo_institucion(institucion: str, categoria: str | None = None) -> dict:
    """
    Depura el ranking de una institución (y opcionalmente categoría):
    - Recalcula todos los perfiles desde su historial activo.
    - Elimina perfiles huérfanos sin historial activo y con ELO base 1200.
    """
    with transaction.atomic(using="ranking_elo"):
        qs = PerfilElo.objects.using("ranking_elo").filter(
            institucion__iexact=institucion.strip()
        )
        if categoria:
            qs = qs.filter(categoria__iexact=categoria.strip())

        recalculados = 0
        eliminados = 0
        for perfil in list(qs):
            tiene_activos = (
                HistorialElo.objects.using("ranking_elo")
                .filter(perfil=perfil, revertido=False)
                .exclude(tipo=HistorialElo.TipoMovimiento.REVERSION)
                .exists()
            )
            if not tiene_activos:
                perfil.delete(using="ranking_elo")
                eliminados += 1
            else:
                recalcular_perfil_desde_historial(perfil)
                recalculados += 1

        return {"recalculados": recalculados, "eliminados": eliminados}
