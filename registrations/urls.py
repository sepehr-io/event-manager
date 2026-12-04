from django.urls import path
from . import views

app_name = 'registrations'

urlpatterns = [
    path('register/<str:slug>/', views.register_view, name='register'),
    path('cancel/<int:pk>/', views.cancel_view, name='cancel'),
    path('mine/', views.my_registrations, name='mine'),
    path('tickets/<int:pk>/', views.ticket_view, name='ticket'),
    path('tickets/qr/<str:code>/', views.ticket_qr, name='ticket_qr'),
    path('checkin/<str:slug>/', views.check_in_view, name='check_in'),
]