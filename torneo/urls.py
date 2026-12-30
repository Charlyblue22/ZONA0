"""Enrutamiento completo de vistas HTML y APIs JSON de Zona Cero."""

from django.urls import path

from torneo.views import (
    admin_panel,
    auth as auth_views,
    caja_historial,
    elo as elo_views,
    grupos as grupos_views,
    inscripciones as ins_views,
    llaves as llaves_views,
    perfil as perfil_views,
    publico as publico_views,
    torneos as torneos_views,
)

app_name = "torneo"

urlpatterns = [
    # Vistas HTML principales
    path("", torneos_views.panel_principal, name="panel_principal"),
    path("publico/", publico_views.publico_inicio_view, name="publico_inicio"),
    path("mi-perfil/", perfil_views.mi_perfil_view, name="mi_perfil"),
    path("login/", auth_views.login_view, name="login"),
    path("logout/", auth_views.logout_view, name="logout"),
    path("registro/", auth_views.registro_jugador_view, name="registro"),
    path(
        "torneos/<int:torneo_id>/grupos/imprimir/",
        grupos_views.imprimir_grupos_a4,
        name="imprimir_grupos_a4",
    ),

    # API Sesión Admin (5 min + extender)
    path("api/auth/session/status/", auth_views.api_session_status, name="api_session_status"),
    path("api/auth/session/extend/", auth_views.api_session_extend, name="api_session_extend"),

    # API Torneos
    path("api/torneos/", torneos_views.api_torneos_list_create, name="api_torneos"),
    path(
        "api/torneos/<int:torneo_id>/",
        torneos_views.api_torneo_detail_update_delete,
        name="api_torneo_detalle",
    ),
    path(
        "api/torneos/<int:torneo_id>/estado/",
        torneos_views.api_torneo_estado,
        name="api_torneo_estado",
    ),
    path(
        "api/torneos/<int:torneo_id>/permisos/",
        torneos_views.api_torneo_permisos,
        name="api_torneo_permisos",
    ),

    # API Inscripciones
    path(
        "api/torneos/<int:torneo_id>/inscripciones/",
        ins_views.api_inscripciones_list_create,
        name="api_inscripciones",
    ),
    path(
        "api/torneos/<int:torneo_id>/inscripciones/<int:inscripcion_id>/",
        ins_views.api_inscripcion_update_delete,
        name="api_inscripcion_detalle",
    ),

    # API Grupos, Todos contra Todos y Mesas
    path(
        "api/torneos/<int:torneo_id>/grupos/",
        grupos_views.api_grupos_detalle,
        name="api_grupos_detalle",
    ),
    path(
        "api/torneos/<int:torneo_id>/grupos/generar/",
        grupos_views.api_generar_partidos_grupo,
        name="api_grupos_generar",
    ),
    path(
        "api/torneos/<int:torneo_id>/grupos/<int:grupo_numero>/guardar/",
        grupos_views.api_grupo_guardar_lote,
        name="api_grupo_guardar_lote",
    ),
    path(
        "api/torneos/<int:torneo_id>/grupos/partidos/<int:partido_id>/",
        grupos_views.api_partido_grupo_actualizar,
        name="api_partido_grupo_actualizar",
    ),
    path(
        "api/torneos/<int:torneo_id>/mesas/",
        grupos_views.api_mesas_tablero,
        name="api_mesas_tablero",
    ),

    # API Clasificación, Llaves ITTF y Podio
    path(
        "api/torneos/<int:torneo_id>/clasificacion/",
        llaves_views.api_clasificacion_detalle,
        name="api_clasificacion_detalle",
    ),
    path(
        "api/torneos/<int:torneo_id>/llaves/",
        llaves_views.api_llaves_detalle,
        name="api_llaves_detalle",
    ),
    path(
        "api/torneos/<int:torneo_id>/llaves/generar/",
        llaves_views.api_generar_llaves,
        name="api_llaves_generar",
    ),
    path(
        "api/torneos/<int:torneo_id>/llaves/partidos/<int:partido_id>/",
        llaves_views.api_partido_llave_actualizar,
        name="api_partido_llave_actualizar",
    ),
    path(
        "api/torneos/<int:torneo_id>/podio-tct/",
        llaves_views.api_fijar_podio_tct,
        name="api_fijar_podio_tct",
    ),

    # API Caja e Historial
    path(
        "api/torneos/<int:torneo_id>/caja/",
        caja_historial.api_caja_detalle,
        name="api_caja_detalle",
    ),
    path(
        "api/torneos/<int:torneo_id>/caja/cuota/",
        caja_historial.api_caja_cuota,
        name="api_caja_cuota",
    ),
    path(
        "api/torneos/<int:torneo_id>/caja/movimientos/",
        caja_historial.api_caja_movimiento_crear,
        name="api_caja_movimiento_crear",
    ),
    path(
        "api/torneos/<int:torneo_id>/caja/movimientos/<int:mov_id>/",
        caja_historial.api_caja_movimiento_eliminar,
        name="api_caja_movimiento_eliminar",
    ),
    path(
        "api/historial/",
        caja_historial.api_historial_torneos,
        name="api_historial_torneos",
    ),
    path(
        "api/historial/<int:torneo_id>/",
        caja_historial.api_historial_detalle,
        name="api_historial_detalle",
    ),
    path(
        "api/historial/<int:torneo_id>/borrar/",
        caja_historial.api_historial_borrar,
        name="api_historial_borrar",
    ),

    # API Ranking ELO
    path("api/elo/ranking/", elo_views.api_elo_ranking, name="api_elo_ranking"),
    path(
        "api/elo/perfil/<int:perfil_id>/historial/",
        elo_views.api_elo_historial_perfil,
        name="api_elo_historial_perfil",
    ),
    path(
        "api/elo/perfil/<int:perfil_id>/ajuste/",
        elo_views.api_elo_ajuste_manual,
        name="api_elo_ajuste_manual",
    ),
    path(
        "api/elo/torneo/<int:torneo_id>/sincronizar/",
        elo_views.api_elo_sincronizar_torneo,
        name="api_elo_sincronizar_torneo",
    ),
    path("api/elo/depurar/", elo_views.api_elo_depurar, name="api_elo_depurar"),

    # API Perfil Jugador
    path("api/mi-perfil/", perfil_views.api_mi_perfil, name="api_mi_perfil"),

    # API Administración avanzada
    path("api/admin/staff/", admin_panel.api_staff_list_create, name="api_staff"),
    path(
        "api/admin/staff/<int:user_id>/",
        admin_panel.api_staff_update_delete,
        name="api_staff_detalle",
    ),
    path("api/admin/chat/", admin_panel.api_chat_admin, name="api_chat_admin"),
    path("api/admin/chat/limpiar/", admin_panel.api_chat_limpiar, name="api_chat_limpiar"),
    path(
        "api/admin/conectados/",
        admin_panel.api_usuarios_conectados,
        name="api_usuarios_conectados",
    ),
    path("api/admin/exportar/", admin_panel.api_exportar_json, name="api_exportar_json"),
    path("api/admin/importar/", admin_panel.api_importar_json, name="api_importar_json"),
    path("api/admin/resetear/", admin_panel.api_resetear_sector, name="api_resetear_sector"),

    # API Pública ("Modo Sapo" - sin cuenta, cero datos sensibles)
    path("api/publico/torneos/", publico_views.api_publico_torneos, name="api_publico_torneos"),
    path(
        "api/publico/torneos/<int:torneo_id>/",
        publico_views.api_publico_torneo_detalle,
        name="api_publico_torneo_detalle",
    ),
    path("api/publico/elo/", publico_views.api_publico_ranking_elo, name="api_publico_ranking_elo"),
]
