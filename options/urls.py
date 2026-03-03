from django.urls import path
from . import views

urlpatterns = [
    path('', views.home_view, name='home'),
    path('options/', views.option_view, name='options'),
    path('docs/', views.docs_view, name='docs'),
    path('contact/', views.contact_view, name='contact'),
    path('settings/', views.settings_view, name='settings'),
    path('analysis/<str:ticker>/', views.option_analysis, name='options_analysis'),
]