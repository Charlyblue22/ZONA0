"""Modelos principales del sistema Zona Cero (BD `default` / torneos)."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class RolUsuario(models.TextChoices):
    ADMIN_PRINCIPAL = "ADMIN_PRINCIPAL", "Admin Principal"
    ADMIN_INSTITUCION = "ADMIN_INSTITUCION", "Admin de Institución"
    ARBITRO = "ARBITRO", "Árbitro"
    JUGADOR = "JUGADOR", "Jugador"


class PerfilUsuario(models.Model):
    """Extensión de usuario con rol RBAC, institución, datos privados y perfil deportivo."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="perfil",
    )
    rol = models.CharField(
        max_length=24,
        choices=RolUsuario.choices,
        default=RolUsuario.JUGADOR,
        db_index=True,
    )
    institucion = models.CharField(max_length=120, blank=True, default="", db_index=True)
    nombre_completo = models.CharField(max_length=150, blank=True, default="")
    club = models.CharField(max_length=120, blank=True, default="")

    # Datos sensibles (NUNCA exponer en endpoints públicos / Modo Sapo)
    rut = models.CharField(max_length=20, blank=True, default="")
    telefono = models.CharField(max_length=30, blank=True, default="")
    banco = models.CharField(max_length=80, blank=True, default="")
    tipo_cuenta = models.CharField(max_length=50, blank=True, default="")
    numero_cuenta = models.CharField(max_length=60, blank=True, default="")

    # Perfil del jugador
    insignia = models.CharField(max_length=60, blank=True, default="Paleta Inicial")
    lema = models.CharField(max_length=180, blank=True, default="")

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="perfiles_creados",
    )
    ultimo_acceso = models.DateTimeField(null=True, blank=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Perfil de usuario"
        verbose_name_plural = "Perfiles de usuario"

    def __str__(self):
        return f"{self.display_name} ({self.get_rol_display()})"

    @property
    def display_name(self) -> str:
        if self.nombre_completo.strip():
            return self.nombre_completo.strip()
        full = self.user.get_full_name().strip()
        return full or self.user.username

    @property
    def es_admin(self) -> bool:
        return self.rol in {RolUsuario.ADMIN_PRINCIPAL, RolUsuario.ADMIN_INSTITUCION}

    @property
    def es_admin_principal(self) -> bool:
        return self.rol == RolUsuario.ADMIN_PRINCIPAL

    @property
    def es_arbitro(self) -> bool:
        return self.rol == RolUsuario.ARBITRO

    @property
    def es_jugador(self) -> bool:
        return self.rol == RolUsuario.JUGADOR


class Torneo(models.Model):
    """Torneo de tenis de mesa gestionado por una institución."""

    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador"
        ACTIVO = "ACTIVO", "Activo"
        ARCHIVADO = "ARCHIVADO", "Archivado"

    class Modo(models.TextChoices):
        GRUPOS = "GRUPOS", "Fase de Grupos y Llaves"
        TODOS_CONTRA_TODOS = "TODOS_CONTRA_TODOS", "Todos contra Todos (Emergencia)"

    SETS_CHOICES = [(3, "Mejor de 3"), (5, "Mejor de 5"), (7, "Mejor de 7")]

    institucion = models.CharField(max_length=120, db_index=True)
    nombre = models.CharField(max_length=160)
    categoria = models.CharField(max_length=100, db_index=True)
    juez = models.CharField(max_length=120, blank=True, default="")
    fecha = models.DateField(default=timezone.localdate)
    mejor_de_sets = models.PositiveSmallIntegerField(choices=SETS_CHOICES, default=5)
    cantidad_mesas = models.PositiveSmallIntegerField(
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
    )
    cantidad_grupos = models.PositiveSmallIntegerField(
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
    )
    modo = models.CharField(max_length=24, choices=Modo.choices, default=Modo.GRUPOS)
    estado = models.CharField(
        max_length=16, choices=Estado.choices, default=Estado.ACTIVO, db_index=True
    )
    cuota_inscripcion = models.PositiveIntegerField(default=5000)

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="torneos_creados",
    )
    admins_compartidos = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="torneos_compartidos",
        blank=True,
    )
    arbitros_asignados = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="torneos_arbitrados",
        blank=True,
    )

    # Podio snapshot (persistido para historial y compartición rápida)
    podio_oro = models.CharField(max_length=150, blank=True, default="")
    podio_plata = models.CharField(max_length=150, blank=True, default="")
    podio_bronce_1 = models.CharField(max_length=150, blank=True, default="")
    podio_bronce_2 = models.CharField(max_length=150, blank=True, default="")

    elo_sincronizado = models.BooleanField(default=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    archivado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Torneo"
        verbose_name_plural = "Torneos"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.nombre} ({self.categoria} - {self.institucion})"

    @property
    def sets_para_ganar(self) -> int:
        return (self.mejor_de_sets // 2) + 1


class Inscripcion(models.Model):
    """Jugador inscrito en un torneo con estado de pago privado y asignación de grupo."""

    class EstadoPago(models.TextChoices):
        EFECTIVO = "EFECTIVO", "Efectivo"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferencia"
        PENDIENTE = "PENDIENTE", "Pendiente"
        BECADO = "BECADO", "Becado"
        POR_ASIGNAR = "POR_ASIGNAR", "Por asignar"

    torneo = models.ForeignKey(
        Torneo, on_delete=models.CASCADE, related_name="inscripciones"
    )
    jugador_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inscripciones_torneo",
    )
    nombre_jugador = models.CharField(max_length=150)
    club = models.CharField(max_length=120, blank=True, default="")
    estado_pago = models.CharField(
        max_length=20, choices=EstadoPago.choices, default=EstadoPago.PENDIENTE
    )
    monto_pagado = models.PositiveIntegerField(null=True, blank=True)
    grupo_numero = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
    )
    orden_en_grupo = models.PositiveSmallIntegerField(default=0)
    seed_elo = models.IntegerField(default=1200)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Inscripción"
        verbose_name_plural = "Inscripciones"
        ordering = ["grupo_numero", "orden_en_grupo", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["torneo", "nombre_jugador"],
                name="unique_jugador_por_torneo",
            )
        ]

    def __str__(self):
        return f"{self.nombre_jugador} - {self.torneo.nombre}"

    @property
    def monto_efectivo(self) -> int:
        if self.estado_pago in {self.EstadoPago.EFECTIVO, self.EstadoPago.TRANSFERENCIA}:
            return (
                self.monto_pagado
                if self.monto_pagado is not None
                else self.torneo.cuota_inscripcion
            )
        return 0


class EstadoPartido(models.TextChoices):
    POR_COMENZAR = "POR_COMENZAR", "Por comenzar"
    EN_PROCESO = "EN_PROCESO", "En proceso"
    TERMINADO = "TERMINADO", "Terminado"


class PartidoGrupo(models.Model):
    """Partido de fase de grupos o modo de emergencia Todos contra Todos."""

    torneo = models.ForeignKey(
        Torneo, on_delete=models.CASCADE, related_name="partidos_grupo"
    )
    grupo_numero = models.PositiveSmallIntegerField(default=1)
    es_todos_contra_todos = models.BooleanField(default=False)
    orden_partido = models.PositiveSmallIntegerField(default=1)
    jugador1 = models.ForeignKey(
        Inscripcion, on_delete=models.CASCADE, related_name="partidos_grupo_j1"
    )
    jugador2 = models.ForeignKey(
        Inscripcion, on_delete=models.CASCADE, related_name="partidos_grupo_j2"
    )
    sets_json = models.JSONField(default=list, blank=True)
    sets_j1 = models.PositiveSmallIntegerField(default=0)
    sets_j2 = models.PositiveSmallIntegerField(default=0)
    puntos_j1 = models.PositiveIntegerField(default=0)
    puntos_j2 = models.PositiveIntegerField(default=0)
    ganador = models.ForeignKey(
        Inscripcion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="partidos_grupo_ganados",
    )
    mesa = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
    )
    arbitro = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="partidos_grupo_arbitrados",
    )
    estado = models.CharField(
        max_length=16,
        choices=EstadoPartido.choices,
        default=EstadoPartido.POR_COMENZAR,
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Partido de grupo"
        verbose_name_plural = "Partidos de grupo"
        ordering = ["grupo_numero", "orden_partido", "id"]

    def __str__(self):
        prefijo = "TCT" if self.es_todos_contra_todos else f"G{self.grupo_numero}"
        return f"[{prefijo}] {self.jugador1.nombre_jugador} vs {self.jugador2.nombre_jugador}"


class PartidoLlave(models.Model):
    """Partido de llave eliminatoria ITTF (únicos partidos que puntúan ELO)."""

    torneo = models.ForeignKey(
        Torneo, on_delete=models.CASCADE, related_name="partidos_llave"
    )
    ronda = models.PositiveSmallIntegerField()
    ronda_nombre = models.CharField(max_length=60)
    posicion = models.PositiveSmallIntegerField()
    es_tercer_lugar = models.BooleanField(default=False)
    es_bye = models.BooleanField(default=False)

    jugador1 = models.ForeignKey(
        Inscripcion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="llaves_j1",
    )
    jugador2 = models.ForeignKey(
        Inscripcion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="llaves_j2",
    )
    seed_j1 = models.PositiveSmallIntegerField(null=True, blank=True)
    seed_j2 = models.PositiveSmallIntegerField(null=True, blank=True)

    sets_json = models.JSONField(default=list, blank=True)
    sets_j1 = models.PositiveSmallIntegerField(default=0)
    sets_j2 = models.PositiveSmallIntegerField(default=0)
    puntos_j1 = models.PositiveIntegerField(default=0)
    puntos_j2 = models.PositiveIntegerField(default=0)
    ganador = models.ForeignKey(
        Inscripcion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="llaves_ganadas",
    )
    mesa = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
    )
    arbitro = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="llaves_arbitradas",
    )
    estado = models.CharField(
        max_length=16,
        choices=EstadoPartido.choices,
        default=EstadoPartido.POR_COMENZAR,
    )
    siguiente_partido = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="partidos_previos",
    )
    siguiente_slot = models.PositiveSmallIntegerField(null=True, blank=True)
    elo_aplicado = models.BooleanField(default=False)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Partido de llave"
        verbose_name_plural = "Partidos de llave"
        ordering = ["es_tercer_lugar", "ronda", "posicion", "id"]

    def __str__(self):
        n1 = self.jugador1.nombre_jugador if self.jugador1 else "BYE / Por definir"
        n2 = self.jugador2.nombre_jugador if self.jugador2 else "BYE / Por definir"
        return f"[{self.ronda_nombre}] {n1} vs {n2}"


class MovimientoCaja(models.Model):
    """Movimientos adicionales de caja (premios, egresos e ingresos extra) por torneo."""

    class Tipo(models.TextChoices):
        PREMIO = "PREMIO", "Premio"
        EGRESO = "EGRESO", "Egreso operativo"
        INGRESO_EXTRA = "INGRESO_EXTRA", "Ingreso extra"

    torneo = models.ForeignKey(
        Torneo, on_delete=models.CASCADE, related_name="movimientos_caja"
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.PREMIO)
    concepto = models.CharField(max_length=160)
    monto = models.PositiveIntegerField()
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_registrados",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Movimiento de caja"
        verbose_name_plural = "Movimientos de caja"
        ordering = ["-creado_en", "-id"]

    def __str__(self):
        return f"{self.get_tipo_display()}: {self.concepto} (${self.monto})"


class MensajeAdmin(models.Model):
    """Chat interno entre administradores (aislado o filtrable por institución)."""

    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="mensajes_admin",
    )
    institucion = models.CharField(max_length=120, blank=True, default="", db_index=True)
    contenido = models.TextField(max_length=1000)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Mensaje de chat admin"
        verbose_name_plural = "Mensajes de chat admin"
        ordering = ["creado_en", "id"]

    def __str__(self):
        return f"{self.autor.username}: {self.contenido[:40]}"
