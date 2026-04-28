"""
Admin Registration — Attacker Simulation Engine
Visit http://127.0.0.1:8000/admin/ to view all DB records.
"""
from django.contrib import admin
from .models import SimulationSession, SimulationLog, SimulationAlert, SimulationResult


@admin.register(SimulationSession)
class SimulationSessionAdmin(admin.ModelAdmin):
    list_display  = ('session_id', 'attack_type', 'target', 'intensity', 'duration', 'status', 'started_at')
    list_filter   = ('attack_type', 'status')
    search_fields = ('session_id', 'target')
    readonly_fields = ('session_id', 'started_at', 'updated_at')


@admin.register(SimulationLog)
class SimulationLogAdmin(admin.ModelAdmin):
    list_display  = ('session', 'stage', 'level', 'message', 'timestamp')
    list_filter   = ('level', 'stage')
    search_fields = ('message', 'session__session_id')
    readonly_fields = ('timestamp',)


@admin.register(SimulationAlert)
class SimulationAlertAdmin(admin.ModelAdmin):
    list_display  = ('session', 'message', 'timestamp')
    search_fields = ('message', 'session__session_id')
    readonly_fields = ('timestamp',)


@admin.register(SimulationResult)
class SimulationResultAdmin(admin.ModelAdmin):
    list_display  = ('session', 'risk_score', 'completed_at')
    readonly_fields = ('completed_at',)
