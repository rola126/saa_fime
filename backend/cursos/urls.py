"""Rutas del módulo Cursos y diplomados bajo ``/api/cursos/``."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("catalogo", views.CursoViewSet, basename="curso-catalogo")
router.register("modulos", views.ModuloCursoViewSet, basename="curso-modulo")
router.register("lecciones", views.LeccionViewSet, basename="curso-leccion")
router.register("materiales", views.MaterialLeccionViewSet, basename="curso-material")
router.register("evaluaciones", views.EvaluacionViewSet, basename="curso-evaluacion")
router.register("preguntas", views.PreguntaViewSet, basename="curso-pregunta")
router.register("avisos", views.AvisoCursoViewSet, basename="curso-aviso")
router.register("mensajes", views.MensajeCursoViewSet, basename="curso-mensaje")
router.register("sesiones", views.SesionCursoViewSet, basename="curso-sesion")
router.register(
    "inscripciones", views.InscripcionCursoViewSet, basename="curso-inscripcion"
)

urlpatterns = [
    path("resumen/", views.ResumenCursosView.as_view(), name="curso-resumen"),
    path("opciones/", views.OpcionesCursosView.as_view(), name="curso-opciones"),
    path(
        "inscripciones/excel/",
        views.InscripcionExcelView.as_view(),
        name="curso-inscripcion-excel",
    ),
    path(
        "inscripciones/<int:pk>/constancia.pdf",
        views.InscripcionConstanciaPdfView.as_view(),
        name="curso-inscripcion-constancia",
    ),
    # Público
    path(
        "publico/catalogo/",
        views.CatalogoPublicoView.as_view(),
        name="curso-publico-catalogo",
    ),
    path(
        "publico/catalogo/<slug:clave>/",
        views.CursoPublicoDetalleView.as_view(),
        name="curso-publico-detalle",
    ),
    path(
        "publico/registro/",
        views.RegistroExternoView.as_view(),
        name="curso-publico-registro",
    ),
    path(
        "publico/entrar/",
        views.EntrarExternoView.as_view(),
        name="curso-publico-entrar",
    ),
    path(
        "publico/recuperar-codigo/",
        views.RecuperarCodigoExternoView.as_view(),
        name="curso-publico-recuperar-codigo",
    ),
    path(
        "publico/restablecer/",
        views.RestablecerExternoView.as_view(),
        name="curso-publico-restablecer",
    ),
    path(
        "publico/verificar/<str:codigo>/",
        views.VerificarConstanciaPublicaView.as_view(),
        name="curso-publico-verificar",
    ),
    # Aula LMS
    path("aula/yo/", views.AulaYoView.as_view(), name="curso-aula-yo"),
    path("aula/salir/", views.AulaSalirView.as_view(), name="curso-aula-salir"),
    path(
        "aula/cambiar-contrasena/",
        views.AulaCambiarContrasenaView.as_view(),
        name="curso-aula-cambiar-contrasena",
    ),
    path(
        "aula/inscribirse/",
        views.AulaInscribirseView.as_view(),
        name="curso-aula-inscribirse",
    ),
    path(
        "aula/inscripciones/<int:pk>/regenerar-ficha/",
        views.AulaRegenerarFichaView.as_view(),
        name="curso-aula-regenerar-ficha",
    ),
    path(
        "aula/cursos/<slug:clave>/",
        views.AulaCursoDetalleView.as_view(),
        name="curso-aula-curso",
    ),
    path(
        "aula/cursos/<slug:clave>/mensajes/",
        views.AulaMensajesCursoView.as_view(),
        name="curso-aula-mensajes",
    ),
    path(
        "aula/mensajes/<int:pk>/",
        views.AulaMensajeBorrarView.as_view(),
        name="curso-aula-mensaje-borrar",
    ),
    path(
        "aula/cursos/<int:pk>/entrega/",
        views.AulaEntregaView.as_view(),
        name="curso-aula-entrega",
    ),
    path(
        "aula/lecciones/<int:pk>/pdf/",
        views.AulaLeccionPdfView.as_view(),
        name="curso-aula-leccion-pdf",
    ),
    path(
        "aula/materiales/<int:pk>/",
        views.AulaMaterialLeccionView.as_view(),
        name="curso-aula-material",
    ),
    path(
        "aula/lecciones/<int:pk>/completar/",
        views.AulaCompletarLeccionView.as_view(),
        name="curso-aula-completar-leccion",
    ),
    path(
        "aula/evaluaciones/<int:pk>/intentar/",
        views.AulaIntentarEvaluacionView.as_view(),
        name="curso-aula-intentar-evaluacion",
    ),
    path(
        "aula/inscripciones/<int:pk>/constancia.pdf",
        views.AulaConstanciaPdfView.as_view(),
        name="curso-aula-constancia",
    ),
    path("", include(router.urls)),
]
