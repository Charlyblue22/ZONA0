"""Comando seguro para crear el Admin Principal sin claves por defecto en el código."""

import getpass
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from torneo.models import PerfilUsuario, RolUsuario

User = get_user_model()


class Command(BaseCommand):
    help = "Crea un usuario Admin Principal de Zona Cero solicitando contraseña de forma segura."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=False, help="Nombre de usuario")
        parser.add_argument("--email", required=False, help="Correo electrónico")
        parser.add_argument(
            "--nombre", default="Administrador Principal", help="Nombre completo"
        )
        parser.add_argument(
            "--institucion", default="Zona Cero", help="Institución principal"
        )
        parser.add_argument(
            "--from-env",
            action="store_true",
            help=(
                "Crea el Admin Principal desde variables de entorno "
                "(INIT_ADMIN_USERNAME, INIT_ADMIN_EMAIL, INIT_ADMIN_PASSWORD) "
                "solo si aún no existe. Útil para despliegues sin shell interactivo (Render Free)."
            ),
        )

    def handle(self, *args, **options):
        if options.get("from_env"):
            username = os.environ.get("INIT_ADMIN_USERNAME", "").strip()
            email = os.environ.get("INIT_ADMIN_EMAIL", "").strip().lower()
            password = os.environ.get("INIT_ADMIN_PASSWORD", "")
            nombre = (
                os.environ.get("INIT_ADMIN_NOMBRE", "").strip()
                or "Administrador Principal"
            )
            institucion = (
                os.environ.get("INIT_ADMIN_INSTITUCION", "").strip() or "Zona Cero"
            )

            if not username or not email or not password:
                self.stdout.write(
                    "INIT_ADMIN_* no configuradas; omitiendo creación automática de Admin Principal."
                )
                return

            if User.objects.filter(username__iexact=username).exists():
                self.stdout.write(
                    f"Admin Principal '{username}' ya existe; sin cambios."
                )
                return
        else:
            username = (options.get("username") or "").strip()
            email = (options.get("email") or "").strip().lower()
            nombre = (options.get("nombre") or "Administrador Principal").strip()
            institucion = (options.get("institucion") or "Zona Cero").strip()

            if not username or not email:
                raise CommandError(
                    "Debes especificar --username y --email (o usar --from-env)."
                )
            if User.objects.filter(username__iexact=username).exists():
                raise CommandError(f"El usuario '{username}' ya existe.")

            password = getpass.getpass("Contraseña para Admin Principal: ")
            password_confirm = getpass.getpass("Confirmar contraseña: ")
            if password != password_confirm:
                raise CommandError("Las contraseñas no coinciden.")

        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_staff=True,
            is_superuser=True,
        )
        PerfilUsuario.objects.create(
            user=user,
            rol=RolUsuario.ADMIN_PRINCIPAL,
            institucion=institucion,
            nombre_completo=nombre,
            insignia="Admin Principal",
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Admin Principal '{username}' creado correctamente para '{institucion}'."
            )
        )
