from django.contrib import admin

from ranking_elo.models import HistorialElo, PerfilElo

admin.site.register(PerfilElo)
admin.site.register(HistorialElo)
