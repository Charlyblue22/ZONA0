"""Formularios y validadores de entrada del sistema Zona Cero."""

import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from torneo.models import Inscripcion, MovimientoCaja, PerfilUsuario, RolUsuario, Torneo

User = get_user_model()

RUT_PATTERN = re.compile(r"^[0-9]{1,2}\.?[0-9]{3}\.?[0-9]{3}-?[0-9kK]$")


def normalizar_rut(rut: str) -> str:
    limpio = re.sub(r"[^0-9kK]", "", (rut or "").strip()).upper()
    if len(limpio) < 2:
        return limpio
    cuerpo, dv = limpio[:-1], limpio[-1]
    return f"{cuerpo}-{dv}"


class LoginForm(forms.Form):
    identificador = forms.CharField(
        max_length=150,
        label="Usuario o correo",
        widget=forms.TextInput(attrs={"autocomplete": "username", "required": True}),
    )
    password = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "required": True}
        ),
    )


class RegistroJugadorForm(forms.Form):
    """
    Registro de jugador por correo electrónico.
    Bloquea explícitamente tomar o sobreescribir cuentas existentes sin contraseña.
    """

    nombre_completo = forms.CharField(max_length=150, label="Nombre completo")
    email = forms.EmailField(max_length=150, label="Correo electrónico")
    club = forms.CharField(max_length=120, required=False, label="Club")
    institucion = forms.CharField(
        max_length=120, required=False, label="Institución habitual"
    )
    password1 = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Confirmar contraseña",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        # Seguridad obligatoria: jamás permitir tomar una cuenta existente (por email o username)
        if (
            User.objects.filter(email__iexact=email).exists()
            or User.objects.filter(username__iexact=email).exists()
        ):
            raise forms.ValidationError(
                "Ya existe una cuenta registrada con ese correo electrónico. "
                "Inicia sesión con tu contraseña."
            )
        return email

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Las contraseñas no coinciden.")
        if p1:
            validate_password(p1)
        return cleaned


class PerfilJugadorForm(forms.ModelForm):
    email = forms.EmailField(max_length=150, required=True, label="Correo electrónico")

    class Meta:
        model = PerfilUsuario
        fields = ["nombre_completo", "club", "institucion", "telefono", "insignia", "lema"]

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user_obj = user
        if user is not None:
            self.fields["email"].initial = user.email

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.user_obj is not None:
            qs = qs.exclude(pk=self.user_obj.pk)
        if qs.exists():
            raise forms.ValidationError("Ese correo ya está en uso por otra cuenta.")
        return email


class TorneoForm(forms.ModelForm):
    class Meta:
        model = Torneo
        fields = [
            "institucion",
            "nombre",
            "categoria",
            "juez",
            "fecha",
            "mejor_de_sets",
            "cantidad_mesas",
            "cantidad_grupos",
            "modo",
            "cuota_inscripcion",
        ]

    def clean_mejor_de_sets(self):
        val = int(self.cleaned_data["mejor_de_sets"])
        if val not in {3, 5, 7}:
            raise forms.ValidationError("Los sets deben ser mejor de 3, 5 o 7.")
        return val

    def clean_cantidad_mesas(self):
        val = int(self.cleaned_data["cantidad_mesas"])
        if not (1 <= val <= 30):
            raise forms.ValidationError("La cantidad de mesas debe estar entre 1 y 30.")
        return val

    def clean_cantidad_grupos(self):
        val = int(self.cleaned_data["cantidad_grupos"])
        if not (1 <= val <= 30):
            raise forms.ValidationError("La cantidad de grupos debe estar entre 1 y 30.")
        return val


class InscripcionForm(forms.ModelForm):
    class Meta:
        model = Inscripcion
        fields = ["nombre_jugador", "club", "estado_pago", "monto_pagado", "grupo_numero"]


class MovimientoCajaForm(forms.ModelForm):
    class Meta:
        model = MovimientoCaja
        fields = ["tipo", "concepto", "monto"]


class GestionUsuarioStaffForm(forms.Form):
    """Creación y edición de admins (solo admin principal) y árbitros (con RUT y banco)."""

    username = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150, required=False)
    nombre_completo = forms.CharField(max_length=150)
    rol = forms.ChoiceField(
        choices=[
            (RolUsuario.ADMIN_PRINCIPAL, "Admin Principal"),
            (RolUsuario.ADMIN_INSTITUCION, "Admin de Institución"),
            (RolUsuario.ARBITRO, "Árbitro"),
        ]
    )
    institucion = forms.CharField(max_length=120, required=False)
    rut = forms.CharField(max_length=20, required=False)
    telefono = forms.CharField(max_length=30, required=False)
    banco = forms.CharField(max_length=80, required=False)
    tipo_cuenta = forms.CharField(max_length=50, required=False)
    numero_cuenta = forms.CharField(max_length=60, required=False)
    password = forms.CharField(required=False, widget=forms.PasswordInput)

    def clean_rut(self):
        rut = (self.cleaned_data.get("rut") or "").strip()
        if not rut:
            return ""
        if not RUT_PATTERN.match(rut):
            raise forms.ValidationError("Formato de RUT inválido (ej: 12.345.678-9).")
        return normalizar_rut(rut)
