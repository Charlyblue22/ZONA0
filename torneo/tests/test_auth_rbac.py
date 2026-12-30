"""Pruebas de Fase 2: doble BD, autenticación, no toma de cuenta, rate limit, RBAC y expiración de sesión admin (5 min)."""

import time

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connections
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from core.middleware import SESSION_EXPIRES_KEY
from ranking_elo.models import PerfilElo
from torneo.models import PerfilUsuario, RolUsuario, Torneo
from torneo.permissions import can_manage_torneo, can_operate_torneo, can_share_torneo

User = get_user_model()


class DualDatabaseRouterTests(TestCase):
    databases = {"default", "ranking_elo"}

    def test_router_separa_tablas_por_bd(self):
        default_tables = set(connections["default"].introspection.table_names())
        elo_tables = set(connections["ranking_elo"].introspection.table_names())

        self.assertIn("torneo_torneo", default_tables)
        self.assertNotIn("ranking_elo_perfilelo", default_tables)

        self.assertIn("ranking_elo_perfilelo", elo_tables)
        self.assertIn("ranking_elo_historialelo", elo_tables)
        self.assertNotIn("torneo_torneo", elo_tables)

    def test_escritura_elo_va_a_bd_ranking_elo(self):
        perfil = PerfilElo.objects.create(
            institucion="Zona Cero",
            categoria="Todo Competidor",
            jugador_clave="carlos perez",
            jugador_nombre="Carlos Pérez",
        )
        self.assertEqual(perfil._state.db, "ranking_elo")
        self.assertEqual(PerfilElo.objects.using("ranking_elo").count(), 1)


class AuthRBACAndSessionTests(TestCase):
    databases = {"default", "ranking_elo"}

    def setUp(self):
        cache.clear()
        self.client = Client()

        self.admin_main = User.objects.create_user(
            username="admin_main",
            email="main@zonacero.cl",
            password="Str0ng!Password1",
        )
        PerfilUsuario.objects.create(
            user=self.admin_main,
            rol=RolUsuario.ADMIN_PRINCIPAL,
            institucion="Zona Cero",
            nombre_completo="Admin Principal",
        )

        self.admin_a = User.objects.create_user(
            username="admin_a",
            email="a@club.cl",
            password="Str0ng!Password2",
        )
        PerfilUsuario.objects.create(
            user=self.admin_a,
            rol=RolUsuario.ADMIN_INSTITUCION,
            institucion="Club A",
            nombre_completo="Admin Club A",
        )

        self.admin_b = User.objects.create_user(
            username="admin_b",
            email="b@club.cl",
            password="Str0ng!Password3",
        )
        PerfilUsuario.objects.create(
            user=self.admin_b,
            rol=RolUsuario.ADMIN_INSTITUCION,
            institucion="Club B",
            nombre_completo="Admin Club B",
        )

        self.arbitro = User.objects.create_user(
            username="arb1",
            email="arb1@club.cl",
            password="Str0ng!Password4",
        )
        PerfilUsuario.objects.create(
            user=self.arbitro,
            rol=RolUsuario.ARBITRO,
            institucion="Club A",
            nombre_completo="Árbitro Uno",
            rut="12345678-9",
        )

        self.torneo_a = Torneo.objects.create(
            institucion="Club A",
            nombre="Abierto A",
            categoria="Todo Competidor",
            creado_por=self.admin_a,
        )

    def test_registro_no_permite_tomar_cuenta_existente(self):
        resp = self.client.post(
            reverse("torneo:registro"),
            {
                "nombre_completo": "Intruso",
                "email": "main@zonacero.cl",
                "password1": "Str0ng!NewPass9",
                "password2": "Str0ng!NewPass9",
            },
        )
        self.assertEqual(resp.status_code, 400)
        self.admin_main.refresh_from_db()
        self.assertTrue(self.admin_main.check_password("Str0ng!Password1"))
        self.assertEqual(self.admin_main.perfil.rol, RolUsuario.ADMIN_PRINCIPAL)

    def test_registro_jugador_nuevo_hashea_password(self):
        resp = self.client.post(
            reverse("torneo:registro"),
            {
                "nombre_completo": "Sofía López",
                "email": "sofia@ejemplo.cl",
                "club": "Club Sur",
                "password1": "Str0ng!Player99",
                "password2": "Str0ng!Player99",
            },
        )
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(email="sofia@ejemplo.cl")
        self.assertNotEqual(user.password, "Str0ng!Player99")
        self.assertTrue(user.check_password("Str0ng!Player99"))
        self.assertEqual(user.perfil.rol, RolUsuario.JUGADOR)

    @override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_LOCKOUT_SECONDS=300)
    def test_login_rate_limiting(self):
        url = reverse("torneo:login")
        for _ in range(3):
            r = self.client.post(
                url, {"identificador": "admin_a", "password": "wrong"}
            )
            self.assertEqual(r.status_code, 401)
        # 4to intento debe bloquearse incluso con password correcta
        r_blocked = self.client.post(
            url, {"identificador": "admin_a", "password": "Str0ng!Password2"}
        )
        self.assertEqual(r_blocked.status_code, 429)

    def test_rbac_torneo_propiedad_compartido_y_arbitro(self):
        self.assertTrue(can_manage_torneo(self.admin_main, self.torneo_a))
        self.assertTrue(can_manage_torneo(self.admin_a, self.torneo_a))
        self.assertFalse(can_manage_torneo(self.admin_b, self.torneo_a))
        self.assertFalse(can_operate_torneo(self.arbitro, self.torneo_a))

        # Compartir con admin_b y asignar árbitro
        self.torneo_a.admins_compartidos.add(self.admin_b)
        self.torneo_a.arbitros_asignados.add(self.arbitro)

        self.assertTrue(can_manage_torneo(self.admin_b, self.torneo_a))
        self.assertFalse(can_share_torneo(self.admin_b, self.torneo_a))
        self.assertTrue(can_share_torneo(self.admin_a, self.torneo_a))
        self.assertTrue(can_operate_torneo(self.arbitro, self.torneo_a))
        self.assertFalse(can_manage_torneo(self.arbitro, self.torneo_a))

    def test_sesion_admin_expira_en_servidor_y_puede_extenderse(self):
        r = self.client.post(
            reverse("torneo:login"),
            {"identificador": "admin_a", "password": "Str0ng!Password2"},
        )
        self.assertEqual(r.status_code, 302)

        # Verificar estado de sesión activa (~3600s / 60 min)
        status_r = self.client.get(reverse("torneo:api_session_status"))
        self.assertEqual(status_r.status_code, 200)
        data = status_r.json()
        self.assertTrue(data["ok"])
        self.assertGreater(data["remaining_seconds"], 3500)

        # Extender sesión
        ext_r = self.client.post(reverse("torneo:api_session_extend"))
        self.assertEqual(ext_r.status_code, 200)
        self.assertGreater(ext_r.json()["remaining_seconds"], 3550)

        # Simular expiración real en servidor (pasaron 5+ minutos)
        session = self.client.session
        session[SESSION_EXPIRES_KEY] = int(time.time()) - 5
        session.save()

        expired_api = self.client.get(reverse("torneo:api_session_status"))
        self.assertEqual(expired_api.status_code, 401)
        self.assertTrue(expired_api.json().get("session_expired"))
