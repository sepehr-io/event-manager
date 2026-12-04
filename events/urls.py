from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.event_list, name='list'),
    path('events/new/', views.event_create, name='create'),
    path('events/mine/', views.my_events, name='mine'),
    path('events/<str:slug>/', views.event_detail, name='detail'),
    path('events/<str:slug>/edit/', views.event_edit, name='edit'),
    path('events/<str:slug>/publish/', views.event_publish, name='publish'),
    path('events/<str:slug>/cancel/', views.event_cancel, name='cancel'),
    path('events/<str:slug>/codes/', views.event_codes, name='codes'),
    path('events/<str:slug>/report/', views.event_report, name='report'),
]