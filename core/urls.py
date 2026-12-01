from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('download-sample/<str:filename>/', views.download_sample, name='download_sample'),
    path('verifier-releve/<int:inscription_id>/<str:mois>/', views.verifier_releve, name='verifier_releve'),
]
