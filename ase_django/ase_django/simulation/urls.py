"""
URL Patterns — Attacker Simulation Engine
"""
from django.urls import path
from . import views

urlpatterns = [
    # ── Dashboard (main page) ────────────────────────────────
    path('', views.dashboard, name='dashboard'),

    # ── API Endpoints ────────────────────────────────────────
    path('api/health/',                          views.health,           name='health'),
    path('api/simulate/',                        views.start_simulation, name='start_simulation'),
    path('api/simulate/<str:session_id>/stop/',  views.stop_simulation,  name='stop_simulation'),
    path('api/simulate/<str:session_id>/stream/',views.stream_simulation,name='stream_simulation'),
    path('api/simulate/<str:session_id>/status/',views.session_status,   name='session_status'),
    path('api/sessions/',                        views.list_sessions,    name='list_sessions'),
]
