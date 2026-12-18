from django.contrib import admin
from django.urls import path
from observatoire.views import accueil, bornes_json, telecharger_resultats
urlpatterns=[
 path('',accueil,name='accueil'),
 path('telecharger/indicateurs/',telecharger_resultats,name='telecharger_resultats'),
 path('donnees/bornes.json',bornes_json,name='bornes_json'),
 path('admin/',admin.site.urls),
]
