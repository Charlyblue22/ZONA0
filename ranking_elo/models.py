"""Modelos de la base de datos separada `ranking_elo`."""

from django.db import models


class PerfilElo(models.Model):
    """Rating ELO de un jugador separado estrictamente por institución y categoría."""

    institucion = models.CharField(max_length=120, db_index=True)
    categoria = models.CharField(max_length=100, db_index=True)
    jugador_clave = models.CharField(max_length=160, db_index=True)
    jugador_nombre = models.CharField(max_length=150)
    jugador_user_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    club = models.CharField(max_length=120, blank=True, default="")

    elo_actual = models.IntegerField(default=1200)
    partidos_jugados = models.PositiveIntegerField(default=0)
    victorias = models.PositiveIntegerField(default=0)
    derrotas = models.PositiveIntegerField(default=0)
    max_elo = models.IntegerField(default=1200)

    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Perfil ELO"
        verbose_name_plural = "Perfiles ELO"
        ordering = ["-elo_actual", "jugador_nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["institucion", "categoria", "jugador_clave"],
                name="unique_elo_institucion_categoria_jugador",
            )
        ]

    def __str__(self):
        return f"{self.jugador_nombre} [{self.institucion} / {self.categoria}]: {self.elo_actual}"


class HistorialElo(models.Model):
    """Registro inmutable/auditable de cada variación ELO (llaves, ajustes, reversiones)."""

    class TipoMovimiento(models.TextChoices):
        LLAVE = "LLAVE", "Partido de Llave Final"
        AJUSTE_MANUAL = "AJUSTE_MANUAL", "Ajuste Manual"
        REVERSION = "REVERSION", "Reversión por Eliminación"
        SINCRONIZACION = "SINCRONIZACION", "Sincronización"
        DEPURACION = "DEPURACION", "Depuración"

    class Resultado(models.TextChoices):
        VICTORIA = "VICTORIA", "Victoria"
        DERROTA = "DERROTA", "Derrota"
        AJUSTE = "AJUSTE", "Ajuste"

    perfil = models.ForeignKey(
        PerfilElo,
        on_delete=models.CASCADE,
        related_name="historial",
    )
    tipo = models.CharField(
        max_length=20,
        choices=TipoMovimiento.choices,
        default=TipoMovimiento.LLAVE,
        db_index=True,
    )
    torneo_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    torneo_nombre = models.CharField(max_length=160, blank=True, default="")
    partido_llave_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    rival_nombre = models.CharField(max_length=150, blank=True, default="")
    rival_elo_previo = models.IntegerField(null=True, blank=True)
    resultado = models.CharField(
        max_length=16, choices=Resultado.choices, default=Resultado.AJUSTE
    )
    elo_anterior = models.IntegerField()
    delta = models.IntegerField()
    elo_nuevo = models.IntegerField()
    factor_k = models.IntegerField(null=True, blank=True)
    motivo = models.CharField(max_length=240, blank=True, default="")
    revertido = models.BooleanField(default=False, db_index=True)
    creado_por_user_id = models.BigIntegerField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Historial ELO"
        verbose_name_plural = "Historiales ELO"
        ordering = ["-creado_en", "-id"]

    def __str__(self):
        signo = "+" if self.delta >= 0 else ""
        return f"{self.perfil.jugador_nombre}: {self.elo_anterior} ({signo}{self.delta}) -> {self.elo_nuevo}"
