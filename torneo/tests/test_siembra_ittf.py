"""Pruebas unitarias exhaustivas para la siembra de llaves estilo ITTF."""

from django.test import TestCase

from torneo.services.siembra_ittf import (
    ClasificadoGrupo,
    orden_semillas_ittf,
    sembrar_llave_ittf,
    siguiente_potencia_de_dos,
)


class SiembraITTFTests(TestCase):
    def _crear_clasificados(self, num_grupos: int) -> list[ClasificadoGrupo]:
        clasificados = []
        ins_id = 1
        for g in range(1, num_grupos + 1):
            # 1° del grupo
            clasificados.append(
                ClasificadoGrupo(
                    inscripcion_id=ins_id,
                    nombre_jugador=f"G{g}_Primero",
                    club=f"Club {g}",
                    grupo_numero=g,
                    puesto_grupo=1,
                    puntos_tabla=4,
                    diff_sets=6,
                    diff_tantos=30,
                    seed_elo=1600 - g * 10,
                )
            )
            ins_id += 1
            # 2° del grupo
            clasificados.append(
                ClasificadoGrupo(
                    inscripcion_id=ins_id,
                    nombre_jugador=f"G{g}_Segundo",
                    club=f"Club {g}",
                    grupo_numero=g,
                    puesto_grupo=2,
                    puntos_tabla=3,
                    diff_sets=1,
                    diff_tantos=5,
                    seed_elo=1300 - g * 10,
                )
            )
            ins_id += 1
        return clasificados

    def test_invariantes_ittf_para_todos_los_grupos_1_a_30(self):
        """
        Verifica para 1 a 30 grupos (2 a 60 clasificados):
        1. Tamaño de cuadro es potencia de 2 >= 2*G.
        2. Todos los BYEs benefician exclusivamente a los mejores seeds (1 .. B - N).
        3. 1° y 2° del mismo grupo SIEMPRE quedan en mitades opuestas del cuadro.
        4. No hay duplicados ni jugadores perdidos.
        """
        for g_count in range(1, 31):
            clasificados = self._crear_clasificados(g_count)
            res = sembrar_llave_ittf(clasificados)
            tamano = res["tamano_cuadro"]
            n = len(clasificados)
            mitad = tamano // 2
            num_byes_esperados = tamano - n

            self.assertEqual(tamano, siguiente_potencia_de_dos(n))
            self.assertEqual(len(res["slots"]), tamano)

            mitad_por_grupo_puesto = {}
            ids_ubicados = []
            for idx, slot in enumerate(res["slots"]):
                jug = slot["jugador"]
                if jug is not None:
                    ids_ubicados.append(jug.inscripcion_id)
                    mitad_por_grupo_puesto[(jug.grupo_numero, jug.puesto_grupo)] = (
                        0 if idx < mitad else 1
                    )

            # Sin duplicados ni faltantes
            self.assertEqual(len(ids_ubicados), n)
            self.assertEqual(set(ids_ubicados), {c.inscripcion_id for c in clasificados})

            # 1° y 2° del mismo grupo SIEMPRE en mitades opuestas
            for g in range(1, g_count + 1):
                self.assertNotEqual(
                    mitad_por_grupo_puesto[(g, 1)],
                    mitad_por_grupo_puesto[(g, 2)],
                    msg=f"Fallo separación en mitades para {g_count} grupos, grupo {g}",
                )

            # BYEs exclusivamente para los mejores cabezas de serie 1..num_byes_esperados
            byes_encontrados = []
            for partido in res["partidos_ronda_1"]:
                if partido.es_bye:
                    seed_ganador = partido.seed_j1 if partido.jugador1 else partido.seed_j2
                    byes_encontrados.append(seed_ganador)
                else:
                    # Ningún partido debe quedar vacío (None vs None)
                    self.assertIsNotNone(partido.jugador1)
                    self.assertIsNotNone(partido.jugador2)

            self.assertEqual(len(byes_encontrados), num_byes_esperados)
            self.assertEqual(
                sorted(byes_encontrados),
                list(range(1, num_byes_esperados + 1)),
                msg=f"BYEs mal asignados para {g_count} grupos: {byes_encontrados}",
            )

    def test_orden_semillas_ittf_8_y_16(self):
        o8 = orden_semillas_ittf(8)
        self.assertEqual(o8[0], 1)
        self.assertEqual(o8[-1], 2)
        self.assertEqual(sorted(o8), list(range(1, 9)))

        o16 = orden_semillas_ittf(16)
        self.assertEqual(o16[0], 1)
        self.assertEqual(o16[-1], 2)
        self.assertEqual(sorted(o16), list(range(1, 17)))

    def test_siembra_3_grupos_6_clasificados_con_2_byes(self):
        clasificados = self._crear_clasificados(3)
        res = sembrar_llave_ittf(clasificados)
        self.assertEqual(res["tamano_cuadro"], 8)
        self.assertEqual(res["total_rondas"], 3)
        byes = [p for p in res["partidos_ronda_1"] if p.es_bye]
        self.assertEqual(len(byes), 2)
        # Seed 1 (G1_Primero) y Seed 2 (G2_Primero) reciben BYE
        ganadores_bye = {
            (p.jugador1 or p.jugador2).nombre_jugador for p in byes
        }
        self.assertEqual(ganadores_bye, {"G1_Primero", "G2_Primero"})
