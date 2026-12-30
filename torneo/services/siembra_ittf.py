"""Servicio de clasificación y siembra de llaves estilo ITTF."""

from dataclasses import dataclass
import math


@dataclass
class ClasificadoGrupo:
    inscripcion_id: int
    nombre_jugador: str
    club: str
    grupo_numero: int
    puesto_grupo: int  # 1 o 2
    puntos_tabla: int = 0
    diff_sets: int = 0
    diff_tantos: int = 0
    seed_elo: int = 1200


@dataclass
class PartidoSembrado:
    ronda: int
    ronda_nombre: str
    posicion: int
    jugador1: ClasificadoGrupo | None
    jugador2: ClasificadoGrupo | None
    seed_j1: int | None
    seed_j2: int | None
    es_bye: bool = False


def siguiente_potencia_de_dos(n: int) -> int:
    if n <= 2:
        return 2
    return 1 << (n - 1).bit_length()


def orden_semillas_ittf(tamano_cuadro: int) -> list[int]:
    """
    Genera el orden estándar ITTF de posiciones (1-based) para un cuadro de tamaño 2^k.
    Propiedades garantizadas:
    - Seed 1 arriba (índice 0), Seed 2 abajo (último índice).
    - En primera ronda, cada semilla s enfrenta a (B + 1 - s), por lo que los BYEs
      (slots > N) siempre recaen automáticamente en las mejores cabezas de serie.
    - La primera mitad contiene índices [0 .. B/2 - 1] y la segunda [B/2 .. B - 1].
    """
    if tamano_cuadro < 2 or (tamano_cuadro & (tamano_cuadro - 1)) != 0:
        raise ValueError("El tamaño del cuadro debe ser una potencia de 2 >= 2.")

    orden = [1, 2]
    while len(orden) < tamano_cuadro:
        siguiente_suma = len(orden) * 2 + 1
        nuevo = []
        for idx, seed in enumerate(orden):
            pareja = siguiente_suma - seed
            if idx % 2 == 0:
                nuevo.extend([seed, pareja])
            else:
                nuevo.extend([pareja, seed])
        orden = nuevo
    return orden


def nombre_ronda(tamano_ronda: int) -> str:
    nombres = {
        2: "Final",
        4: "Semifinal",
        8: "Cuartos de Final",
        16: "Octavos de Final",
        32: "Dieciseisavos",
        64: "Treintaidosavos",
    }
    return nombres.get(tamano_ronda, f"Ronda de {tamano_ronda}")


def sembrar_llave_ittf(clasificados: list[ClasificadoGrupo]) -> dict:
    """
    Construye la siembra de primera ronda estilo ITTF respetando estrictamente:
    1. Clasifican 1° y 2° de cada grupo.
    2. Los BYEs van a las mejores cabezas de serie (1°s mejor rankeados).
    3. 1° y 2° del mismo grupo quedan SIEMPRE en mitades opuestas del cuadro.
    4. Si existe algún grupo con solo 1 clasificado (caso borde), se ubica sin romper las reglas.

    Retorna:
    {
        "tamano_cuadro": int,
        "total_rondas": int,
        "slots": list[dict], # longitud == tamano_cuadro
        "partidos_ronda_1": list[PartidoSembrado],
    }
    """
    if len(clasificados) < 2:
        raise ValueError("Se necesitan al menos 2 jugadores clasificados para generar llaves.")

    # Separar 1° y 2° y ordenarlos por rendimiento + ELO (mejor cabeza de serie primero)
    primeros = sorted(
        [c for c in clasificados if c.puesto_grupo == 1],
        key=lambda c: (-c.seed_elo, -c.puntos_tabla, -c.diff_sets, -c.diff_tantos, c.grupo_numero),
    )
    segundos = sorted(
        [c for c in clasificados if c.puesto_grupo == 2],
        key=lambda c: (-c.seed_elo, -c.puntos_tabla, -c.diff_sets, -c.diff_tantos, c.grupo_numero),
    )

    n = len(primeros) + len(segundos)
    tamano = siguiente_potencia_de_dos(n)
    total_rondas = int(math.log2(tamano))
    mitad = tamano // 2

    orden_slots = orden_semillas_ittf(tamano)  # valor = seed_num en posición idx
    seed_a_idx = {seed_num: idx for idx, seed_num in enumerate(orden_slots)}

    # Mapa de ubicación final: idx -> (ClasificadoGrupo | None, seed_num | None)
    ubicacion: list[tuple[ClasificadoGrupo | None, int | None]] = [(None, None)] * tamano

    # Paso 1: ubicar todos los 1° en los mejores seeds 1..len(primeros)
    mitad_de_primero: dict[int, int] = {}  # grupo_numero -> 0 (sup) o 1 (inf)
    for seed_num, jugador in enumerate(primeros, start=1):
        idx = seed_a_idx[seed_num]
        ubicacion[idx] = (jugador, seed_num)
        mitad_de_primero[jugador.grupo_numero] = 0 if idx < mitad else 1

    # Paso 2: identificar slots disponibles para los 2° (seeds len(primeros)+1 .. n)
    # Los slots n+1 .. tamano quedan None (BYE), asegurando BYE a los mejores seeds!
    slots_segundos_sup = []
    slots_segundos_inf = []
    for seed_num in range(len(primeros) + 1, n + 1):
        idx = seed_a_idx[seed_num]
        if idx < mitad:
            slots_segundos_sup.append((seed_num, idx))
        else:
            slots_segundos_inf.append((seed_num, idx))

    # Ordenar slots de segundos para asignar mejores seeds disponibles primero
    slots_segundos_sup.sort(key=lambda t: t[0])
    slots_segundos_inf.sort(key=lambda t: t[0])

    # Paso 3: asignar cada 2° estrictamente a la mitad OPUESTA a la de su 1° de grupo
    sin_primero = []
    for seg in segundos:
        mitad_p1 = mitad_de_primero.get(seg.grupo_numero)
        if mitad_p1 is None:
            sin_primero.append(seg)
            continue
        if mitad_p1 == 0:
            # 1° está en mitad superior -> 2° DEBE ir a mitad inferior
            if not slots_segundos_inf:
                raise RuntimeError("No hay slot libre en mitad inferior para separar grupo.")
            seed_num, idx = slots_segundos_inf.pop(0)
            ubicacion[idx] = (seg, seed_num)
        else:
            # 1° está en mitad inferior -> 2° DEBE ir a mitad superior
            if not slots_segundos_sup:
                raise RuntimeError("No hay slot libre en mitad superior para separar grupo.")
            seed_num, idx = slots_segundos_sup.pop(0)
            ubicacion[idx] = (seg, seed_num)

    restantes = sorted(slots_segundos_sup + slots_segundos_inf, key=lambda t: t[0])
    for seg in sin_primero:
        seed_num, idx = restantes.pop(0)
        ubicacion[idx] = (seg, seed_num)

    # Paso 4: construir los partidos de Ronda 1
    ronda_1_nombre = nombre_ronda(tamano)
    partidos_r1: list[PartidoSembrado] = []
    for pos in range(tamano // 2):
        j1, s1 = ubicacion[pos * 2]
        j2, s2 = ubicacion[pos * 2 + 1]
        es_bye = (j1 is None) ^ (j2 is None)
        partidos_r1.append(
            PartidoSembrado(
                ronda=1,
                ronda_nombre=ronda_1_nombre,
                posicion=pos + 1,
                jugador1=j1,
                jugador2=j2,
                seed_j1=s1,
                seed_j2=s2,
                es_bye=es_bye,
            )
        )

    return {
        "tamano_cuadro": tamano,
        "total_rondas": total_rondas,
        "slots": [
            {"slot": i + 1, "jugador": u[0], "seed": u[1]}
            for i, u in enumerate(ubicacion)
        ],
        "partidos_ronda_1": partidos_r1,
    }
