"""Pruebas de vistas HTML (Panel, Modo Sapo, Perfil, Impresión A4, CSRF y escape XSS)."""

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from torneo.models import Inscripcion, PerfilUsuario, RolUsuario, Torneo

User = get_user_model()


class VistasHtmlYSeguridadFrontendTests(TestCase):
    databases = {"default", "ranking_elo"}

    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_ui",
            email="ui@zonacero.cl",
            password="Str0ng!UiPassword",
        )
        PerfilUsuario.objects.create(
            user=self.admin,
            rol=RolUsuario.ADMIN_PRINCIPAL,
            institucion="Zona Cero",
            nombre_completo="Admin UI",
        )
        self.jugador = User.objects.create_user(
            username="jug_ui@zonacero.cl",
            email="jug_ui@zonacero.cl",
            password="Str0ng!JugPassword",
        )
        PerfilUsuario.objects.create(
            user=self.jugador,
            rol=RolUsuario.JUGADOR,
            institucion="Zona Cero",
            nombre_completo="Jugador <script>alert(1)</script>",
            club="Club ZC",
            insignia="Top Spin",
            lema="Siempre ataque",
        )
        self.torneo = Torneo.objects.create(
            institucion="Zona Cero",
            nombre="Copa <script>xss</script>",
            categoria="Todo Competidor",
            creado_por=self.admin,
        )
        Inscripcion.objects.create(
            torneo=self.torneo,
            nombre_jugador="Ana",
            club="ZC",
            grupo_numero=1,
            estado_pago=Inscripcion.EstadoPago.EFECTIVO,
        )

    def test_modo_sapo_y_escape_html_sin_sesion(self):
        c = Client()
        r = c.get(reverse("torneo:publico_inicio"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        self.assertIn("Modo Sapo", html)
        # XSS escapado automáticamente por Django Templates
        self.assertNotIn("<script>xss</script>", html)
        self.assertIn("&lt;script&gt;xss&lt;/script&gt;", html)

    def test_panel_admin_e_impresion_a4(self):
        c = Client()
        c.post(
            reverse("torneo:login"),
            {"identificador": "admin_ui", "password": "Str0ng!UiPassword"},
        )
        r_panel = c.get(reverse("torneo:panel_principal"))
        self.assertEqual(r_panel.status_code, 200)
        html = r_panel.content.decode("utf-8")
        self.assertIn("admin-session-timer", html)
        self.assertIn("mobile-bottom-nav", html)
        self.assertIn('id="btn-imprimir-a4"', html)
        self.assertIn('id="btn-imprimir-grupo-sel"', html)

        # Agregar jugadores en 2 grupos para probar impresión de todos y de grupo seleccionado
        Inscripcion.objects.create(
            torneo=self.torneo,
            nombre_jugador="Beto",
            club="ZC",
            grupo_numero=1,
            estado_pago=Inscripcion.EstadoPago.EFECTIVO,
        )
        Inscripcion.objects.create(
            torneo=self.torneo,
            nombre_jugador="Carlos",
            club="ZC",
            grupo_numero=2,
            estado_pago=Inscripcion.EstadoPago.EFECTIVO,
        )
        Inscripcion.objects.create(
            torneo=self.torneo,
            nombre_jugador="Diego",
            club="ZC",
            grupo_numero=2,
            estado_pago=Inscripcion.EstadoPago.EFECTIVO,
        )

        r_a4 = c.get(reverse("torneo:imprimir_grupos_a4", args=[self.torneo.id]))
        self.assertEqual(r_a4.status_code, 200)
        html_a4 = r_a4.content.decode("utf-8")
        self.assertIn("size: A4 portrait", html_a4)
        self.assertIn("PARTIDOS / JUGADOR", html_a4)
        self.assertIn("POSICIONES DEL GRUPO 1", html_a4)
        self.assertIn("POSICIONES DEL GRUPO 2", html_a4)
        self.assertIn("LUGAR", html_a4)
        self.assertIn("TANTOS", html_a4)

        # Filtrado solo por grupo seleccionado (?grupo=2)
        r_a4_g2 = c.get(
            f"{reverse('torneo:imprimir_grupos_a4', args=[self.torneo.id])}?grupo=2"
        )
        self.assertEqual(r_a4_g2.status_code, 200)
        html_g2 = r_a4_g2.content.decode("utf-8")
        self.assertIn("POSICIONES DEL GRUPO 2", html_g2)
        self.assertNotIn("POSICIONES DEL GRUPO 1", html_g2)
        self.assertIn("Solo Grupo 2", html_g2)

    def test_perfil_privado_jugador_escapa_xss(self):
        c = Client()
        c.post(
            reverse("torneo:login"),
            {"identificador": "jug_ui@zonacero.cl", "password": "Str0ng!JugPassword"},
        )
        r = c.get(reverse("torneo:mi_perfil"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_csrf_enforced_en_api_post(self):
        c = Client(enforce_csrf_checks=True)
        # Sin token CSRF debe responder 403
        r = c.post(reverse("torneo:api_torneos"), data="{}", content_type="application/json")
        self.assertEqual(r.status_code, 403)
