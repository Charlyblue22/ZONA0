"""Pruebas unitarias para el cálculo ELO, persistencia multi-BD, ajustes y reversión automática."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from ranking_elo.models import HistorialElo, PerfilElo
from torneo.models import EstadoPartido, Inscripcion, PartidoLlave, PerfilUsuario, RolUsuario, Torneo
from torneo.services.elo import (
    ELO_INICIAL,
    ELO_MINIMO,
    ajuste_manual_elo,
    aplicar_elo_partido_llave,
    calcular_variacion_elo,
    depurar_elo_institucion,
    revertir_elo_torneo,
)

User = get_user_model()


class EloServiceUnitTests(TestCase):
    databases = {"default", "ranking_elo"}

    def test_k32_mas_6_cuando_alguno_tiene_menos_de_15_partidos(self):
        # Ambos 1200, uno con 10 partidos y otro con 20 => K = 32 + 6 = 38 => 38 * 0.5 = 19
        res = calcular_variacion_elo(
            elo_ganador=1200,
            partidos_ganador=20,
            elo_perdedor=1200,
            partidos_perdedor=10,
            es_llave=True,
        )
        self.assertEqual(res.factor_k, 38)
        self.assertEqual(res.delta_ganador, 19)
        self.assertEqual(res.delta_perdedor, -19)
        self.assertEqual(res.elo_nuevo_ganador, 1219)
        self.assertEqual(res.elo_nuevo_perdedor, 1181)

    def test_k24_mas_6_cuando_ambos_tienen_15_o_mas_partidos(self):
        # Ambos 1200 y >= 15 partidos => K = 24 + 6 = 30 => 30 * 0.5 = 15
        res = calcular_variacion_elo(
            elo_ganador=1200,
            partidos_ganador=15,
            elo_perdedor=1200,
            partidos_perdedor=25,
            es_llave=True,
        )
        self.assertEqual(res.factor_k, 30)
        self.assertEqual(res.delta_ganador, 15)
        self.assertEqual(res.delta_perdedor, -15)

    def test_variacion_minima_2_puntos(self):
        # Gran favorito (2200) vence a jugador de 800 -> variación esperada ~0, debe forzar mínimo 2
        res = calcular_variacion_elo(
            elo_ganador=2200,
            partidos_ganador=30,
            elo_perdedor=800,
            partidos_perdedor=30,
            es_llave=True,
        )
        self.assertEqual(res.delta_ganador, 2)
        self.assertEqual(res.delta_perdedor, -2)
        self.assertEqual(res.elo_nuevo_ganador, 2202)
        self.assertEqual(res.elo_nuevo_perdedor, 798)

    def test_piso_minimo_600(self):
        # Con ELO cercano (610 vs 605), delta es ~19 y debe topar exactamente en 600
        res = calcular_variacion_elo(
            elo_ganador=610,
            partidos_ganador=5,
            elo_perdedor=605,
            partidos_perdedor=5,
            es_llave=True,
        )
        self.assertEqual(res.elo_nuevo_perdedor, ELO_MINIMO)
        self.assertEqual(res.delta_perdedor, -5)

    def test_llave_puntua_separado_por_institucion_categoria_y_revierte_al_borrar(self):
        admin = User.objects.create_user(username="adm_elo", password="Str0ng!Password1")
        PerfilUsuario.objects.create(
            user=admin, rol=RolUsuario.ADMIN_PRINCIPAL, institucion="Zona Cero"
        )
        t1 = Torneo.objects.create(
            institucion="Zona Cero",
            nombre="Open 1",
            categoria="Todo Competidor",
            creado_por=admin,
        )
        t2 = Torneo.objects.create(
            institucion="Zona Cero",
            nombre="Open 2",
            categoria="Sub-18",
            creado_por=admin,
        )

        i1 = Inscripcion.objects.create(torneo=t1, nombre_jugador="Lucas", club="ZC")
        i2 = Inscripcion.objects.create(torneo=t1, nombre_jugador="Mateo", club="ZC")
        llave_bye = PartidoLlave.objects.create(
            torneo=t1,
            ronda=1,
            ronda_nombre="Semifinal",
            posicion=1,
            jugador1=i1,
            es_bye=True,
            ganador=i1,
            estado=EstadoPartido.TERMINADO,
        )
        llave_final = PartidoLlave.objects.create(
            torneo=t1,
            ronda=2,
            ronda_nombre="Final",
            posicion=1,
            jugador1=i1,
            jugador2=i2,
            sets_j1=3,
            sets_j2=1,
            ganador=i1,
            estado=EstadoPartido.TERMINADO,
        )

        # BYE nunca puntúa
        self.assertFalse(aplicar_elo_partido_llave(llave_bye))
        # Final puntúa una sola vez (idempotente)
        self.assertTrue(aplicar_elo_partido_llave(llave_final, actor_user_id=admin.id))
        self.assertFalse(aplicar_elo_partido_llave(llave_final, actor_user_id=admin.id))

        p_lucas = PerfilElo.objects.using("ranking_elo").get(
            institucion="Zona Cero", categoria="Todo Competidor", jugador_clave="lucas"
        )
        p_mateo = PerfilElo.objects.using("ranking_elo").get(
            institucion="Zona Cero", categoria="Todo Competidor", jugador_clave="mateo"
        )
        self.assertEqual(p_lucas.elo_actual, 1219)
        self.assertEqual(p_mateo.elo_actual, 1181)
        self.assertEqual(p_lucas.partidos_jugados, 1)

        # Otra categoría en la misma institución no comparte el rating
        self.assertFalse(
            PerfilElo.objects.using("ranking_elo")
            .filter(institucion="Zona Cero", categoria="Sub-18", jugador_clave="lucas")
            .exists()
        )

        # Ajuste manual respetando piso 600
        ajuste_manual_elo(p_mateo, -900, "Sanción prueba", actor_user_id=admin.id, modo="delta")
        p_mateo.refresh_from_db(using="ranking_elo")
        self.assertEqual(p_mateo.elo_actual, ELO_MINIMO)

        # Revertir torneo t1
        revertidos = revertir_elo_torneo(t1.id, actor_user_id=admin.id)
        self.assertEqual(revertidos, 2)
        p_lucas.refresh_from_db(using="ranking_elo")
        self.assertEqual(p_lucas.elo_actual, ELO_INICIAL)
        self.assertEqual(p_lucas.partidos_jugados, 0)
        self.assertTrue(
            HistorialElo.objects.using("ranking_elo")
            .filter(perfil=p_lucas, tipo=HistorialElo.TipoMovimiento.REVERSION)
            .exists()
        )

        # Depuración elimina perfil sin historial activo (p_lucas) y preserva el que tiene ajuste manual (p_mateo)
        dep = depurar_elo_institucion("Zona Cero", "Todo Competidor")
        self.assertEqual(dep["eliminados"], 1)
        self.assertEqual(dep["recalculados"], 1)
