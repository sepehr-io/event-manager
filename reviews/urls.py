from django.urls import path
from . import views

app_name = 'reviews'

urlpatterns = [
    path('new/<int:pk>/', views.review_create, name='create'),
]