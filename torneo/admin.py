from django.contrib import admin

from torneo.models import (
    Inscripcion,
    MensajeAdmin,
    MovimientoCaja,
    PartidoGrupo,
    PartidoLlave,
    PerfilUsuario,
    Torneo,
)

admin.site.register(PerfilUsuario)
admin.site.register(Torneo)
admin.site.register(Inscripcion)
admin.site.register(PartidoGrupo)
admin.site.register(PartidoLlave)
admin.site.register(MovimientoCaja)
admin.site.register(MensajeAdmin)
