from django.urls import path
from optimizer import views

urlpatterns = [
    path('', views.home, name='home'),
    path('health/', views.health_check, name='health_check'),
    path('accounts/login/', views.sign_in, name='login'),
    path('accounts/register/', views.register, name='register'),
    path('accounts/logout/', views.sign_out, name='logout'),
    path('calculations/new/<str:method>/', views.calculation_create, name='calculation_create'),
    path('calculations/<int:pk>/', views.calculation_page, name='calculation_page'),
    path('calculations/<int:pk>/autosave/', views.calculation_autosave, name='calculation_autosave'),
    path('calculations/<int:pk>/delete/', views.calculation_delete, name='calculation_delete'),
]
