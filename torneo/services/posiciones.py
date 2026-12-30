"""Servicio de cálculo de sets, emparejamientos y posiciones (grupos y todos contra todos)."""

from dataclasses import dataclass


@dataclass
class FilaPosicion:
    inscripcion_id: int
    nombre_jugador: str
    club: str
    seed_elo: int
    jugados: int = 0
    ganados: int = 0
    perdidos: int = 0
    puntos_tabla: int = 0
    sets_favor: int = 0
    sets_contra: int = 0
    tantos_favor: int = 0
    tantos_contra: int = 0
    puesto: int = 0

    @property
    def diff_sets(self) -> int:
        return self.sets_favor - self.sets_contra

    @property
    def diff_tantos(self) -> int:
        return self.tantos_favor - self.tantos_contra

    def to_dict(self) -> dict:
        return {
            "inscripcion_id": self.inscripcion_id,
            "nombre_jugador": self.nombre_jugador,
            "club": self.club,
            "seed_elo": self.seed_elo,
            "jugados": self.jugados,
            "ganados": self.ganados,
            "perdidos": self.perdidos,
            "puntos_tabla": self.puntos_tabla,
            "sets_favor": self.sets_favor,
            "sets_contra": self.sets_contra,
            "diff_sets": self.diff_sets,
            "tantos_favor": self.tantos_favor,
            "tantos_contra": self.tantos_contra,
            "diff_tantos": self.diff_tantos,
            "puesto": self.puesto,
        }


def evaluar_sets_partido(sets_raw: list[dict], mejor_de_sets: int = 5) -> dict:
    """
    Valida y resume una lista de sets `[{"p1": 11, "p2": 7}, ...]`.
    Reglas tenis de mesa:
    - Mejor de 3 -> gana el primero en llegar a 2 sets.
    - Mejor de 5 -> gana el primero en llegar a 3 sets.
    - Mejor de 7 -> gana el primero en llegar a 4 sets.
    - Set cerrado válido: ganador >= 11 puntos y diferencia >= 2.
    """
    if mejor_de_sets not in {3, 5, 7}:
        raise ValueError("El formato de sets debe ser mejor de 3, 5 o 7.")

    sets_para_ganar = (mejor_de_sets // 2) + 1
    sets_limpios = []
    sets_j1 = 0
    sets_j2 = 0
    puntos_j1 = 0
    puntos_j2 = 0
    ganador_slot = None  # 1 o 2

    for idx, item in enumerate(sets_raw or []):
        if idx >= mejor_de_sets:
            break
        raw_p1 = item.get("p1", "")
        raw_p2 = item.get("p2", "")
        if raw_p1 in ("", None) and raw_p2 in ("", None):
            continue
        if raw_p1 in ("", None) or raw_p2 in ("", None):
            raise ValueError(f"El set {idx + 1} está incompleto.")

        try:
            p1 = int(raw_p1)
            p2 = int(raw_p2)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"El set {idx + 1} debe contener números enteros.") from exc

        if p1 < 0 or p2 < 0:
            raise ValueError(f"El set {idx + 1} no puede tener puntos negativos.")
        if p1 == 0 and p2 == 0:
            continue
        if ganador_slot is not None:
            raise ValueError(
                f"No se pueden registrar más sets después de definir el ganador (set {idx + 1})."
            )

        mayor = max(p1, p2)
        diff = abs(p1 - p2)
        if mayor < 11 or diff < 2:
            raise ValueError(
                f"Set {idx + 1} inválido ({p1}-{p2}): un set cerrado requiere al menos 11 puntos y ventaja de 2."
            )
        if mayor > 11 and diff != 2:
            raise ValueError(
                f"Set {idx + 1} inválido ({p1}-{p2}): sobre 11 puntos el set debe finalizar con diferencia exacta de 2."
            )

        sets_limpios.append({"p1": p1, "p2": p2})
        puntos_j1 += p1
        puntos_j2 += p2
        if p1 > p2:
            sets_j1 += 1
        else:
            sets_j2 += 1

        if sets_j1 == sets_para_ganar:
            ganador_slot = 1
        elif sets_j2 == sets_para_ganar:
            ganador_slot = 2

    return {
        "sets": sets_limpios,
        "sets_j1": sets_j1,
        "sets_j2": sets_j2,
        "puntos_j1": puntos_j1,
        "puntos_j2": puntos_j2,
        "ganador_slot": ganador_slot,
        "terminado": ganador_slot is not None,
    }


def calcular_posiciones(jugadores: list[dict], partidos: list[dict]) -> list[FilaPosicion]:
    """
    Calcula la tabla de posiciones de un grupo o modalidad Todos contra Todos.
    Reglas estrictas:
    - 2 puntos por victoria, 1 punto por derrota (solo partidos TERMINADO con ganador).
    - Desempate 1: diferencia de sets (desc).
    - Desempate 2: diferencia de tantos (desc).
    - Desempates secundarios estables: sets a favor (desc), tantos a favor (desc), nombre (asc).
    """
    tabla: dict[int, FilaPosicion] = {}
    for j in jugadores:
        jid = int(j["id"])
        tabla[jid] = FilaPosicion(
            inscripcion_id=jid,
            nombre_jugador=j["nombre_jugador"],
            club=j.get("club", ""),
            seed_elo=int(j.get("seed_elo", 1200)),
        )

    for p in partidos:
        if p.get("estado") != "TERMINADO" or not p.get("ganador_id"):
            continue
        j1_id = int(p["jugador1_id"])
        j2_id = int(p["jugador2_id"])
        if j1_id not in tabla or j2_id not in tabla:
            continue

        f1 = tabla[j1_id]
        f2 = tabla[j2_id]
        s1 = int(p.get("sets_j1", 0))
        s2 = int(p.get("sets_j2", 0))
        t1 = int(p.get("puntos_j1", 0))
        t2 = int(p.get("puntos_j2", 0))
        ganador_id = int(p["ganador_id"])

        f1.jugados += 1
        f2.jugados += 1
        f1.sets_favor += s1
        f1.sets_contra += s2
        f2.sets_favor += s2
        f2.sets_contra += s1
        f1.tantos_favor += t1
        f1.tantos_contra += t2
        f2.tantos_favor += t2
        f2.tantos_contra += t1

        if ganador_id == j1_id:
            f1.ganados += 1
            f1.puntos_tabla += 2
            f2.perdidos += 1
            f2.puntos_tabla += 1
        elif ganador_id == j2_id:
            f2.ganados += 1
            f2.puntos_tabla += 2
            f1.perdidos += 1
            f1.puntos_tabla += 1

    ordenadas = sorted(
        tabla.values(),
        key=lambda f: (
            -f.puntos_tabla,
            -f.diff_sets,
            -f.diff_tantos,
            -f.sets_favor,
            -f.tantos_favor,
            f.nombre_jugador.lower(),
        ),
    )

    for idx, fila in enumerate(ordenadas, start=1):
        fila.puesto = idx

    return ordenadas


def generar_emparejamientos_round_robin(ids_jugadores: list[int]) -> list[tuple[int, int]]:
    """
    Genera todos los partidos sin repetición usando método círculo (Berger).
    Para 3 jugadores produce el orden clásico (1v3, 2v3, 1v2).
    """
    n = len(ids_jugadores)
    if n < 2:
        return []
    if n == 3:
        a, b, c = ids_jugadores
        return [(a, c), (b, c), (a, b)]

    lista = list(ids_jugadores)
    if len(lista) % 2 == 1:
        lista.append(None)

    m = len(lista)
    partidos = []
    for _ in range(m - 1):
        for i in range(m // 2):
            p1 = lista[i]
            p2 = lista[m - 1 - i]
            if p1 is not None and p2 is not None:
                partidos.append((p1, p2))
        lista = [lista[0]] + [lista[-1]] + lista[1:-1]
    return partidos
