from django.urls import path

from .views import ROUTES, make_view

urlpatterns = [path(route, make_view(*spec), name=route.replace("/", "_"))
               for route, spec in ROUTES.items()]
