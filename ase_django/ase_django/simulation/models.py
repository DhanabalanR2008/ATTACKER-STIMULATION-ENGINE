"""
Database Models — Attacker Simulation Engine
Tables:
  - SimulationSession  : one row per simulation run
  - SimulationLog      : individual log lines per session
  - SimulationAlert    : defensive alerts triggered per session
  - SimulationResult   : final report/metrics per session
"""

from django.db import models
import uuid


class SimulationSession(models.Model):
    """
    Stores every simulation run.
    One row = one time the user clicked Launch.
    """
    STATUS_CHOICES = [
        ('running',   'Running'),
        ('completed', 'Completed'),
        ('stopped',   'Stopped'),
    ]
    ATTACK_CHOICES = [
        ('phishing',    'Phishing'),
        ('brute_force', 'Brute Force'),
        ('ddos',        'DDoS'),
    ]

    session_id  = models.CharField(max_length=8, unique=True, default='')
    attack_type = models.CharField(max_length=20, choices=ATTACK_CHOICES)
    target      = models.CharField(max_length=200)
    intensity   = models.FloatField(default=5.0)
    duration    = models.FloatField(default=30.0)
    status      = models.CharField(max_length=20, choices=STATUS_CHOICES, default='running')
    started_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f"[{self.session_id}] {self.attack_type} → {self.target} ({self.status})"


class SimulationLog(models.Model):
    """
    Every log line that appears in the terminal.
    One session can have hundreds of log rows.
    """
    LEVEL_CHOICES = [
        ('info',    'Info'),
        ('warning', 'Warning'),
        ('status',  'Status'),
        ('error',   'Error'),
    ]

    session   = models.ForeignKey(SimulationSession, on_delete=models.CASCADE, related_name='logs')
    stage     = models.CharField(max_length=30)
    message   = models.TextField()
    level     = models.CharField(max_length=10, choices=LEVEL_CHOICES, default='info')
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f"[{self.session.session_id}] {self.stage}: {self.message[:60]}"


class SimulationAlert(models.Model):
    """
    Defensive alerts triggered during a simulation.
    Shown in the red alert panel on the frontend.
    """
    session   = models.ForeignKey(SimulationSession, on_delete=models.CASCADE, related_name='alerts')
    message   = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"[{self.session.session_id}] ALERT: {self.message[:60]}"


class SimulationResult(models.Model):
    """
    Final report saved when simulation completes.
    One-to-one with SimulationSession.
    Stores risk score, vulnerabilities, recommendations.
    """
    session          = models.OneToOneField(SimulationSession, on_delete=models.CASCADE, related_name='result')
    risk_score       = models.IntegerField(default=0)
    vulnerabilities  = models.JSONField(default=list)   # list of strings
    recommendations  = models.JSONField(default=list)   # list of strings
    metrics          = models.JSONField(default=dict)   # attack-specific numbers
    completed_at     = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.session.session_id}] Result — Risk: {self.risk_score}/100"
