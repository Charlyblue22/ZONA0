"""Pruebas integrales de flujos deportivos (Fases 4-6) y correcciones de seguridad obligatorias."""

import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from ranking_elo.models import PerfilElo
from torneo.models import (
    Inscripcion,
    MensajeAdmin,
    PerfilUsuario,
    RolUsuario,
    Torneo,
)

User = get_user_model()


class FlujosDeportivosYSeguridadTests(TestCase):
    databases = {"default", "ranking_elo"}

    def setUp(self):
        self.admin_main = User.objects.create_user(
            username="principal",
            email="principal@zonacero.cl",
            password="Str0ng!MainPass",
        )
        PerfilUsuario.objects.create(
            user=self.admin_main,
            rol=RolUsuario.ADMIN_PRINCIPAL,
            institucion="Zona Cero",
            nombre_completo="Admin Principal",
            rut="11111111-1",
            telefono="+56911111111",
            banco="Banco Estado",
            numero_cuenta="999888777",
        )

        self.admin_a = User.objects.create_user(
            username="admin_a",
            email="admin_a@cluba.cl",
            password="Str0ng!ClubAPass",
        )
        PerfilUsuario.objects.create(
            user=self.admin_a,
            rol=RolUsuario.ADMIN_INSTITUCION,
            institucion="Club A",
            nombre_completo="Admin Club A",
            rut="22222222-2",
        )

        self.admin_b = User.objects.create_user(
            username="admin_b",
            email="admin_b@clubb.cl",
            password="Str0ng!ClubBPass",
        )
        PerfilUsuario.objects.create(
            user=self.admin_b,
            rol=RolUsuario.ADMIN_INSTITUCION,
            institucion="Club B",
            nombre_completo="Admin Club B",
        )

        self.arbitro = User.objects.create_user(
            username="arbitro_a",
            email="arb@cluba.cl",
            password="Str0ng!ArbPass",
        )
        PerfilUsuario.objects.create(
            user=self.arbitro,
            rol=RolUsuario.ARBITRO,
            institucion="Club A",
            nombre_completo="Juez Uno",
            rut="33333333-3",
            telefono="+56933333333",
            banco="Banco Chile",
            tipo_cuenta="Corriente",
            numero_cuenta="1234567890",
        )

        self.jugador = User.objects.create_user(
            username="jug@cluba.cl",
            email="jug@cluba.cl",
            password="Str0ng!JugPass",
        )
        PerfilUsuario.objects.create(
            user=self.jugador,
            rol=RolUsuario.JUGADOR,
            institucion="Club A",
            nombre_completo="Jugador Uno",
            club="Club A",
        )

    def _login(self, username: str, password: str) -> Client:
        c = Client()
        resp = c.post(
            reverse("torneo:login"),
            {"identificador": username, "password": password},
        )
        self.assertEqual(resp.status_code, 302)
        return c

    def _post_json(self, client: Client, url: str, payload: dict):
        return client.post(url, data=json.dumps(payload), content_type="application/json")

    def _patch_json(self, client: Client, url: str, payload: dict):
        return client.patch(url, data=json.dumps(payload), content_type="application/json")

    def test_flujo_completo_torneo_grupos_llaves_elo_caja_y_reversion(self):
        c_a = self._login("admin_a", "Str0ng!ClubAPass")

        # 1. Crear torneo (mejor de 3, 4 mesas, 2 grupos)
        r_tor = self._post_json(
            c_a,
            reverse("torneo:api_torneos"),
            {
                "institucion": "Club A",
                "nombre": "Copa Apertura",
                "categoria": "Todo Competidor",
                "juez": "Juez Uno",
                "mejor_de_sets": 3,
                "cantidad_mesas": 4,
                "cantidad_grupos": 2,
            },
        )
        self.assertEqual(r_tor.status_code, 201)
        torneo_id = r_tor.json()["torneo"]["id"]

        # 2. Inscribir 6 jugadores (3 por grupo) con distintos pagos y verificar tope de 3 por grupo
        jugadores = [
            ("G1_A", "Club A", "EFECTIVO", 1),
            ("G1_B", "Club A", "TRANSFERENCIA", 1),
            ("G1_C", "Club A", "PENDIENTE", 1),
            ("G2_A", "Club B", "BECADO", 2),
            ("G2_B", "Club B", "EFECTIVO", 2),
            ("G2_C", "Club B", "POR_ASIGNAR", 2),
        ]
        for nom, club, pago, grp in jugadores:
            ri = self._post_json(
                c_a,
                reverse("torneo:api_inscripciones", args=[torneo_id]),
                {
                    "nombre_jugador": nom,
                    "club": club,
                    "estado_pago": pago,
                    "grupo_numero": grp,
                },
            )
            self.assertEqual(ri.status_code, 201)

        # Intentar 4to jugador en Grupo 1 -> debe fallar (máximo 3 por grupo)
        r_over = self._post_json(
            c_a,
            reverse("torneo:api_inscripciones", args=[torneo_id]),
            {
                "nombre_jugador": "Sobrante",
                "club": "Club X",
                "estado_pago": "EFECTIVO",
                "grupo_numero": 1,
            },
        )
        self.assertEqual(r_over.status_code, 400)

        # 3. Verificar Caja ($5.000 CLP por defecto):
        # 2 EFECTIVO + 1 TRANSFERENCIA = $15.000 recaudado; 1 PENDIENTE + 1 POR_ASIGNAR = $10.000 por cobrar; 1 BECADO
        r_premio = self._post_json(
            c_a,
            reverse("torneo:api_caja_movimiento_crear", args=[torneo_id]),
            {"tipo": "PREMIO", "concepto": "Premio 1er lugar", "monto": 8000},
        )
        self.assertEqual(r_premio.status_code, 201)
        caja = r_premio.json()["resumen"]
        self.assertEqual(caja["cuota_inscripcion"], 5000)
        self.assertEqual(caja["recaudado_total"], 15000)
        self.assertEqual(caja["por_cobrar"], 10000)
        self.assertEqual(caja["cantidad_becados"], 1)
        self.assertEqual(caja["total_premios"], 8000)
        self.assertEqual(caja["saldo"], 7000)
        self.assertEqual(caja["proyeccion"], 17000)

        # 4. Generar partidos de grupos y jugar todos (NO deben puntuar ELO)
        r_gen = self._post_json(
            c_a, reverse("torneo:api_grupos_generar", args=[torneo_id]), {}
        )
        self.assertEqual(r_gen.status_code, 200)
        self.assertEqual(r_gen.json()["creados"], 6)

        for grp in r_gen.json()["grupos"]:
            for p in grp["partidos"]:
                rp = self._post_json(
                    c_a,
                    reverse("torneo:api_partido_grupo_actualizar", args=[torneo_id, p["id"]]),
                    {
                        "mesa": grp["grupo_numero"],
                        "sets": [{"p1": 11, "p2": 6}, {"p1": 11, "p2": 8}],
                    },
                )
                self.assertEqual(rp.status_code, 200)

        # Grupos terminados NO deben generar registros en ranking_elo
        self.assertEqual(PerfilElo.objects.using("ranking_elo").count(), 0)

        # 5. Generar llaves ITTF (4 clasificados: Semifinales + Final + 3er lugar)
        r_ll = self._post_json(
            c_a, reverse("torneo:api_llaves_generar", args=[torneo_id]), {}
        )
        self.assertEqual(r_ll.status_code, 200)
        rondas = r_ll.json()["rondas"]
        self.assertEqual(len(rondas), 2)  # Semifinal y Final

        # Jugar ambas semifinales
        for semi in rondas[0]["partidos"]:
            rs = self._post_json(
                c_a,
                reverse("torneo:api_partido_llave_actualizar", args=[torneo_id, semi["id"]]),
                {"mesa": 1, "sets": [{"p1": 11, "p2": 5}, {"p1": 11, "p2": 7}]},
            )
            self.assertEqual(rs.status_code, 200)
            self.assertTrue(rs.json()["elo_aplicado_ahora"])

        # Jugar la Final
        ll_det = c_a.get(reverse("torneo:api_llaves_detalle", args=[torneo_id])).json()
        final_p = ll_det["rondas"][-1]["partidos"][0]
        rf = self._post_json(
            c_a,
            reverse("torneo:api_partido_llave_actualizar", args=[torneo_id, final_p["id"]]),
            {"mesa": 1, "sets": [{"p1": 11, "p2": 9}, {"p1": 11, "p2": 4}]},
        )
        self.assertEqual(rf.status_code, 200)
        self.assertTrue(rf.json()["podio"]["oro"])
        self.assertTrue(rf.json()["podio"]["plata"])

        # ELO debe haberse creado en ranking_elo solo para los jugadores de llaves
        self.assertEqual(PerfilElo.objects.using("ranking_elo").count(), 4)

        # 6. Archivar torneo y verificar historial
        r_arch = self._post_json(
            c_a,
            reverse("torneo:api_torneo_estado", args=[torneo_id]),
            {"estado": "ARCHIVADO"},
        )
        self.assertEqual(r_arch.status_code, 200)
        r_hist = c_a.get(reverse("torneo:api_historial_torneos"))
        self.assertEqual(len(r_hist.json()["historial"]), 1)

        # 7. Verificar Modo Sapo (público sin sesión): NUNCA exponer datos sensibles ni pagos
        anon = Client()
        r_pub = anon.get(reverse("torneo:api_publico_torneo_detalle", args=[torneo_id]))
        self.assertEqual(r_pub.status_code, 200)
        raw_pub = r_pub.content.decode("utf-8")
        for prohibido in [
            "estado_pago",
            "monto_pagado",
            "cuota_inscripcion",
            "EFECTIVO",
            "TRANSFERENCIA",
            "11111111-1",
            "22222222-2",
            "33333333-3",
            "1234567890",
            "Banco Chile",
            "admin_a",
            "principal",
        ]:
            self.assertNotIn(prohibido, raw_pub)

        # 8. Borrar torneo del historial -> reversión automática de ELO
        r_del = c_a.delete(reverse("torneo:api_historial_borrar", args=[torneo_id]))
        self.assertEqual(r_del.status_code, 200)
        self.assertGreater(r_del.json()["elo_revertidos"], 0)
        for p_elo in PerfilElo.objects.using("ranking_elo").all():
            self.assertEqual(p_elo.elo_actual, 1200)
            self.assertEqual(p_elo.partidos_jugados, 0)

    def test_seguridad_solo_admin_principal_gestiona_admins(self):
        c_a = self._login("admin_a", "Str0ng!ClubAPass")
        c_main = self._login("principal", "Str0ng!MainPass")

        # Admin de institución NO puede crear otro admin
        r_forb = self._post_json(
            c_a,
            reverse("torneo:api_staff"),
            {
                "username": "nuevo_adm",
                "nombre_completo": "Nuevo Admin",
                "rol": RolUsuario.ADMIN_INSTITUCION,
                "password": "Str0ng!Password99",
            },
        )
        self.assertEqual(r_forb.status_code, 403)

        # Admin de institución NO puede editar/borrar a admin_b
        r_edit = self._patch_json(
            c_a,
            reverse("torneo:api_staff_detalle", args=[self.admin_b.id]),
            {"nombre_completo": "Hackeado"},
        )
        self.assertEqual(r_edit.status_code, 403)

        r_del = c_a.delete(reverse("torneo:api_staff_detalle", args=[self.admin_b.id]))
        self.assertEqual(r_del.status_code, 403)

        # Admin principal SÍ puede crear otro admin
        r_ok = self._post_json(
            c_main,
            reverse("torneo:api_staff"),
            {
                "username": "nuevo_adm",
                "email": "nuevo@clubc.cl",
                "nombre_completo": "Admin Club C",
                "rol": RolUsuario.ADMIN_INSTITUCION,
                "institucion": "Club C",
                "password": "Str0ng!Password99",
            },
        )
        self.assertEqual(r_ok.status_code, 201)

    def test_seguridad_arbitro_restringido_y_importacion_json_no_sobrescribe_ajenos(self):
        torneo_a = Torneo.objects.create(
            institucion="Club A",
            nombre="Privado A",
            categoria="General",
            creado_por=self.admin_a,
        )
        torneo_b = Torneo.objects.create(
            institucion="Club B",
            nombre="Privado B",
            categoria="General",
            creado_por=self.admin_b,
        )
        torneo_a.arbitros_asignados.add(self.arbitro)

        c_arb = self._login("arbitro_a", "Str0ng!ArbPass")
        # Árbitro puede ver grupos de torneo_a, NO de torneo_b, y NUNCA caja ni importar JSON
        self.assertEqual(
            c_arb.get(reverse("torneo:api_grupos_detalle", args=[torneo_a.id])).status_code,
            200,
        )
        self.assertEqual(
            c_arb.get(reverse("torneo:api_grupos_detalle", args=[torneo_b.id])).status_code,
            403,
        )
        self.assertEqual(
            c_arb.get(reverse("torneo:api_caja_detalle", args=[torneo_a.id])).status_code,
            403,
        )
        self.assertEqual(
            self._post_json(c_arb, reverse("torneo:api_importar_json"), {"torneos": []}).status_code,
            403,
        )

        # Admin B intenta importar JSON con id_origen de torneo_a para sobrescribirlo -> debe omitirse
        c_b = self._login("admin_b", "Str0ng!ClubBPass")
        r_imp = self._post_json(
            c_b,
            reverse("torneo:api_importar_json"),
            {
                "torneos": [
                    {
                        "id_origen": torneo_a.id,
                        "institucion": "Club B",
                        "nombre": "SOY HACKEADO",
                        "categoria": "General",
                    }
                ]
            },
        )
        self.assertEqual(r_imp.status_code, 200)
        self.assertEqual(r_imp.json()["omitidos_ajenos"], 1)
        torneo_a.refresh_from_db()
        self.assertEqual(torneo_a.nombre, "Privado A")

    def test_seguridad_chat_limpiar_y_reseteo_con_password_y_propiedad(self):
        MensajeAdmin.objects.create(
            autor=self.admin_a, institucion="Club A", contenido="Mensaje A"
        )
        MensajeAdmin.objects.create(
            autor=self.admin_b, institucion="Club B", contenido="Mensaje B"
        )

        c_a = self._login("admin_a", "Str0ng!ClubAPass")
        # Admin A no puede limpiar chat de Club B
        r_forb = self._post_json(
            c_a, reverse("torneo:api_chat_limpiar"), {"institucion": "Club B"}
        )
        self.assertEqual(r_forb.status_code, 403)
        self.assertEqual(MensajeAdmin.objects.filter(institucion="Club B").count(), 1)

        # Reseteo sin contraseña correcta -> 403
        r_bad_pwd = self._post_json(
            c_a,
            reverse("torneo:api_resetear_sector"),
            {"sector": "chat_institucion", "institucion": "Club A", "password": "wrong"},
        )
        self.assertEqual(r_bad_pwd.status_code, 403)

        # Reseteo de Club B por Admin A con contraseña válida -> 403 (propiedad)
        r_wrong_inst = self._post_json(
            c_a,
            reverse("torneo:api_resetear_sector"),
            {
                "sector": "chat_institucion",
                "institucion": "Club B",
                "password": "Str0ng!ClubAPass",
            },
        )
        self.assertEqual(r_wrong_inst.status_code, 403)

        # Reseteo de su propia institución con contraseña válida -> 200
        r_ok = self._post_json(
            c_a,
            reverse("torneo:api_resetear_sector"),
            {
                "sector": "chat_institucion",
                "institucion": "Club A",
                "password": "Str0ng!ClubAPass",
            },
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(MensajeAdmin.objects.filter(institucion="Club A").count(), 0)
        self.assertEqual(MensajeAdmin.objects.filter(institucion="Club B").count(), 1)

    def test_todos_contra_todos_limites_2_a_10(self):
        c_a = self._login("admin_a", "Str0ng!ClubAPass")
        r_t = self._post_json(
            c_a,
            reverse("torneo:api_torneos"),
            {
                "institucion": "Club A",
                "nombre": "Emergencia TCT",
                "categoria": "Abierta",
                "modo": Torneo.Modo.TODOS_CONTRA_TODOS,
                "mejor_de_sets": 5,
                "cantidad_mesas": 2,
                "cantidad_grupos": 1,
            },
        )
        tid = r_t.json()["torneo"]["id"]

        for i in range(1, 11):
            ri = self._post_json(
                c_a,
                reverse("torneo:api_inscripciones", args=[tid]),
                {"nombre_jugador": f"Jug {i}", "club": "Club A", "estado_pago": "EFECTIVO"},
            )
            self.assertEqual(ri.status_code, 201)

        # Jugador 11 debe ser rechazado
        r11 = self._post_json(
            c_a,
            reverse("torneo:api_inscripciones", args=[tid]),
            {"nombre_jugador": "Jug 11", "club": "Club A", "estado_pago": "EFECTIVO"},
        )
        self.assertEqual(r11.status_code, 400)

        # Generar 10*9/2 = 45 partidos
        rg = self._post_json(c_a, reverse("torneo:api_grupos_generar", args=[tid]), {})
        self.assertEqual(rg.status_code, 200)
        self.assertEqual(rg.json()["creados"], 45)

    def test_auto_generacion_grupos_y_guardado_por_lote(self):
        c_a = self._login("admin_a", "Str0ng!ClubAPass")
        torneo = Torneo.objects.create(
            institucion="Club A",
            nombre="Abierto Planilla",
            categoria="TC",
            mejor_de_sets=5,
            cantidad_mesas=6,
            cantidad_grupos=4,
            creado_por=self.admin_a,
        )
        torneo.arbitros_asignados.add(self.arbitro)
        for nom in ["Leonardo Nuñez", "Rene Vega", "Benjamin Melinao"]:
            Inscripcion.objects.create(
                torneo=torneo, nombre_jugador=nom, club="Club A", grupo_numero=1
            )

        # Sin llamar a api_grupos_generar, abrir api_grupos_detalle auto-genera los 3 partidos
        r_det = c_a.get(reverse("torneo:api_grupos_detalle", args=[torneo.id]))
        self.assertEqual(r_det.status_code, 200)
        grupos = r_det.json()["grupos"]
        self.assertEqual(len(grupos), 1)
        partidos = grupos[0]["partidos"]
        self.assertEqual(len(partidos), 3)

        # Asignar mesa y árbitro al grupo completo en lote
        url_lote = reverse("torneo:api_grupo_guardar_lote", args=[torneo.id, 1])
        r_asig = self._post_json(
            c_a,
            url_lote,
            {"accion": "asignar", "mesa": 2, "arbitro_id": self.arbitro.id},
        )
        self.assertEqual(r_asig.status_code, 200)
        self.assertEqual(r_asig.json()["grupos"][0]["mesa_asignada"], 2)
        self.assertEqual(r_asig.json()["grupos"][0]["arbitro_asignado_id"], self.arbitro.id)

        # Iniciar grupo
        r_ini = self._post_json(c_a, url_lote, {"accion": "iniciar"})
        self.assertEqual(r_ini.status_code, 200)
        self.assertEqual(r_ini.json()["grupos"][0]["estado_luz"], "EN_PROCESO")

        # Intentar finalizar con partidos incompletos -> 400
        r_fin_err = self._post_json(c_a, url_lote, {"accion": "finalizar", "partidos": []})
        self.assertEqual(r_fin_err.status_code, 400)

        # Guardar los 3 partidos en un solo envío por lote y finalizar (también probado con árbitro asignado)
        c_arb = self._login("arbitro_a", "Str0ng!ArbPass")
        payload_partidos = [
            {
                "id": p["id"],
                "sets": [
                    {"p1": 11, "p2": 8},
                    {"p1": 13, "p2": 11},
                    {"p1": 11, "p2": 6},
                ],
            }
            for p in partidos
        ]
        r_fin = self._post_json(
            c_arb, url_lote, {"accion": "finalizar", "partidos": payload_partidos}
        )
        self.assertEqual(r_fin.status_code, 200)
        self.assertEqual(r_fin.json()["grupos"][0]["estado_luz"], "TERMINADO")

        # Impresión A4 filtrada por ?grupo=1
        r_a4 = c_a.get(reverse("torneo:imprimir_grupos_a4", args=[torneo.id]) + "?grupo=1")
        self.assertEqual(r_a4.status_code, 200)
        self.assertIn("Leonardo Nuñez", r_a4.content.decode("utf-8"))

        # Clasificación (1° y 2°): Grupo 1 definido (2 clasificados), Grupos 2..4 POR DEFINIR (None)
        r_clas = c_a.get(reverse("torneo:api_clasificacion_detalle", args=[torneo.id]))
        self.assertEqual(r_clas.status_code, 200)
        clas_data = r_clas.json()
        self.assertEqual(clas_data["total_clasificados"], 2)
        self.assertEqual(len(clas_data["filas"]), 4)
        self.assertTrue(clas_data["filas"][0]["definido"])
        self.assertIsNotNone(clas_data["filas"][0]["primero"])
        self.assertIsNotNone(clas_data["filas"][0]["segundo"])
        self.assertFalse(clas_data["filas"][1]["definido"])
        self.assertIsNone(clas_data["filas"][1]["primero"])

        # Sembrar llaves y registrar marcador directo por SETS (3-1 en mejor de 5), rechazando 3-3 y 4-0
        r_ll = self._post_json(c_a, reverse("torneo:api_llaves_generar", args=[torneo.id]), {})
        self.assertEqual(r_ll.status_code, 200)
        partido_final = r_ll.json()["rondas"][-1]["partidos"][0]
        url_llave_upd = reverse(
            "torneo:api_partido_llave_actualizar", args=[torneo.id, partido_final["id"]]
        )
        self.assertEqual(
            self._post_json(c_a, url_llave_upd, {"sets_j1": 3, "sets_j2": 3}).status_code,
            400,
        )
        self.assertEqual(
            self._post_json(c_a, url_llave_upd, {"sets_j1": 4, "sets_j2": 0}).status_code,
            400,
        )
        r_sets_ok = self._post_json(c_a, url_llave_upd, {"sets_j1": 3, "sets_j2": 1})
        self.assertEqual(r_sets_ok.status_code, 200)
        self.assertTrue(r_sets_ok.json()["elo_aplicado_ahora"])
        self.assertEqual(r_sets_ok.json()["partido"]["sets_j1"], 3)
        self.assertEqual(r_sets_ok.json()["partido"]["sets_j2"], 1)



