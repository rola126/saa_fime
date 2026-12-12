from django.contrib.auth import views as auth
from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="lista"),
    path("emitir/", views.emitir, name="emitir"),
    path("documento/<str:folio>/", views.detalle, name="detalle"),
    path("documento/<str:folio>/pdf/", views.descargar, name="pdf"),
    path("documento/<str:folio>/cancelar/", views.cancelar, name="cancelar"),
    path("verificar/<str:folio>", views.verificar, name="verificar"),
    path("login/", auth.LoginView.as_view(template_name="constancias/login.html"), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
]
