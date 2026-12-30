"""Pruebas unitarias para cálculo de sets, emparejamientos y posiciones de grupo."""

from django.test import TestCase

from torneo.services.posiciones import (
    calcular_posiciones,
    evaluar_sets_partido,
    generar_emparejamientos_round_robin,
)


class PosicionesServiceTests(TestCase):
    def test_evaluar_sets_mejor_de_5_ganador_j1(self):
        res = evaluar_sets_partido(
            [{"p1": 11, "p2": 7}, {"p1": 9, "p2": 11}, {"p1": 13, "p2": 11}, {"p1": 11, "p2": 4}],
            mejor_de_sets=5,
        )
        self.assertTrue(res["terminado"])
        self.assertEqual(res["ganador_slot"], 1)
        self.assertEqual(res["sets_j1"], 3)
        self.assertEqual(res["sets_j2"], 1)
        self.assertEqual(res["puntos_j1"], 44)
        self.assertEqual(res["puntos_j2"], 33)

    def test_evaluar_sets_rechaza_set_invalido_y_sets_extra(self):
        with self.assertRaises(ValueError):
            evaluar_sets_partido([{"p1": 11, "p2": 10}], mejor_de_sets=3)
        with self.assertRaises(ValueError):
            evaluar_sets_partido([{"p1": 14, "p2": 10}], mejor_de_sets=3)
        with self.assertRaises(ValueError):
            # En mejor de 3 ya terminó 2-0, no puede haber 3er set
            evaluar_sets_partido(
                [{"p1": 11, "p2": 5}, {"p1": 11, "p2": 6}, {"p1": 11, "p2": 7}],
                mejor_de_sets=3,
            )

    def test_posiciones_2pts_victoria_1pt_derrota(self):
        jugadores = [
            {"id": 1, "nombre_jugador": "Ana", "club": "C1"},
            {"id": 2, "nombre_jugador": "Beto", "club": "C2"},
            {"id": 3, "nombre_jugador": "Carla", "club": "C3"},
        ]
        partidos = [
            {
                "jugador1_id": 1, "jugador2_id": 2, "ganador_id": 1,
                "sets_j1": 3, "sets_j2": 1, "puntos_j1": 40, "puntos_j2": 30, "estado": "TERMINADO",
            },
            {
                "jugador1_id": 1, "jugador2_id": 3, "ganador_id": 1,
                "sets_j1": 3, "sets_j2": 0, "puntos_j1": 33, "puntos_j2": 18, "estado": "TERMINADO",
            },
            {
                "jugador1_id": 2, "jugador2_id": 3, "ganador_id": 2,
                "sets_j1": 3, "sets_j2": 2, "puntos_j1": 50, "puntos_j2": 48, "estado": "TERMINADO",
            },
        ]
        tabla = calcular_posiciones(jugadores, partidos)
        self.assertEqual([f.nombre_jugador for f in tabla], ["Ana", "Beto", "Carla"])
        self.assertEqual([f.puntos_tabla for f in tabla], [4, 3, 2])
        self.assertEqual([f.puesto for f in tabla], [1, 2, 3])

    def test_desempate_por_diferencia_de_sets(self):
        # Triple empate a 3 puntos (1G-1P cada uno)
        jugadores = [
            {"id": 1, "nombre_jugador": "J1"},
            {"id": 2, "nombre_jugador": "J2"},
            {"id": 3, "nombre_jugador": "J3"},
        ]
        partidos = [
            # J1 vence a J2 3-0
            {"jugador1_id": 1, "jugador2_id": 2, "ganador_id": 1, "sets_j1": 3, "sets_j2": 0, "puntos_j1": 33, "puntos_j2": 15, "estado": "TERMINADO"},
            # J2 vence a J3 3-0
            {"jugador1_id": 2, "jugador2_id": 3, "ganador_id": 2, "sets_j1": 3, "sets_j2": 0, "puntos_j1": 33, "puntos_j2": 20, "estado": "TERMINADO"},
            # J3 vence a J1 3-2
            {"jugador1_id": 3, "jugador2_id": 1, "ganador_id": 3, "sets_j1": 3, "sets_j2": 2, "puntos_j1": 50, "puntos_j2": 49, "estado": "TERMINADO"},
        ]
        # Dif sets: J1 = (3+2)-(0+3) = +2; J2 = (3+0)-(0+3) = 0; J3 = (3+0)-(2+3) = -2
        tabla = calcular_posiciones(jugadores, partidos)
        self.assertEqual([f.nombre_jugador for f in tabla], ["J1", "J2", "J3"])
        self.assertEqual([f.diff_sets for f in tabla], [2, 0, -2])

    def test_desempate_por_diferencia_de_tantos(self):
        # Triple empate en puntos (3 pts) y en diferencia de sets (todos 3-1 y 1-3 => diff_sets = 0)
        jugadores = [
            {"id": 1, "nombre_jugador": "J1"},
            {"id": 2, "nombre_jugador": "J2"},
            {"id": 3, "nombre_jugador": "J3"},
        ]
        partidos = [
            # J1 vs J2: 3-1, 44-25 (+19 / -19)
            {"jugador1_id": 1, "jugador2_id": 2, "ganador_id": 1, "sets_j1": 3, "sets_j2": 1, "puntos_j1": 44, "puntos_j2": 25, "estado": "TERMINADO"},
            # J2 vs J3: 3-1, 44-34 (+10 / -10) -> J2 acumulado = -9
            {"jugador1_id": 2, "jugador2_id": 3, "ganador_id": 2, "sets_j1": 3, "sets_j2": 1, "puntos_j1": 44, "puntos_j2": 34, "estado": "TERMINADO"},
            # J3 vs J1: 3-1, 44-39 (+5 / -5) -> J3 acumulado = -5, J1 acumulado = +14
            {"jugador1_id": 3, "jugador2_id": 1, "ganador_id": 3, "sets_j1": 3, "sets_j2": 1, "puntos_j1": 44, "puntos_j2": 39, "estado": "TERMINADO"},
        ]
        tabla = calcular_posiciones(jugadores, partidos)
        self.assertEqual([f.puntos_tabla for f in tabla], [3, 3, 3])
        self.assertEqual([f.diff_sets for f in tabla], [0, 0, 0])
        self.assertEqual([f.nombre_jugador for f in tabla], ["J1", "J3", "J2"])
        self.assertEqual([f.diff_tantos for f in tabla], [14, -5, -9])

    def test_round_robin_2_a_10_jugadores(self):
        for n in range(2, 11):
            ids = list(range(1, n + 1))
            pares = generar_emparejamientos_round_robin(ids)
            esperado = n * (n - 1) // 2
            self.assertEqual(len(pares), esperado)
            normalizados = {tuple(sorted(p)) for p in pares}
            self.assertEqual(len(normalizados), esperado)
            for a, b in pares:
                self.assertNotEqual(a, b)
