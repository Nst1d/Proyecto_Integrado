from django.contrib import admin
from .models import Corredora, Instrumento, EventoCapital, Calificacion, DetalleFactor, Auditoria
# El sitio admin de Django NO se expone a personas externas.
admin.site.register([Corredora,Instrumento,EventoCapital,Calificacion,DetalleFactor,Auditoria])
