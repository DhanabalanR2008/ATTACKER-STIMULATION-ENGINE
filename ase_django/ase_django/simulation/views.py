"""
Views — Attacker Simulation Engine
API Endpoints:
  GET  /                          → dashboard HTML page
  GET  /api/health/               → backend health check
  POST /api/simulate/             → start a new simulation
  POST /api/simulate/<id>/stop/   → stop a running simulation
  GET  /api/simulate/<id>/stream/ → SSE real-time event stream
  GET  /api/simulate/<id>/status/ → session status + result
  GET  /api/sessions/             → list all sessions from DB
"""

import json
import uuid
import threading
import time

from django.http           import JsonResponse, StreamingHttpResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.shortcuts      import render

from .models  import SimulationSession, SimulationLog, SimulationAlert, SimulationResult
from .engine  import ATTACK_MAP, get_queue, remove_queue


# ── Dashboard ────────────────────────────────────────────────

def dashboard(request):
    """Serve the main HTML dashboard page."""
    return render(request, 'simulation/index.html')


# ── Health Check ─────────────────────────────────────────────

def health(request):
    """Simple health endpoint so frontend can check if backend is alive."""
    from django.utils import timezone
    return JsonResponse({'status': 'ok', 'timestamp': timezone.now().isoformat()})


# ── Start Simulation ─────────────────────────────────────────

@csrf_exempt
@require_http_methods(['POST', 'OPTIONS'])
def start_simulation(request):
    """
    Receives attack config from frontend.
    Creates a SimulationSession row in DB.
    Starts the attack simulation in a background thread.
    Returns session_id so frontend can stream logs.
    """
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, Exception):
        return JsonResponse({'error': 'Invalid JSON body'}, status=400)

    attack_type = data.get('attack_type', '').lower().replace(' ', '_')
    target      = data.get('target', 'demo-target.local')
    intensity   = float(data.get('intensity', 5))
    duration    = float(data.get('duration', 30))

    if attack_type not in ATTACK_MAP:
        return JsonResponse({'error': f'Unknown attack type: {attack_type}'}, status=400)

    intensity = max(1.0, min(10.0, intensity))
    duration  = max(10.0, min(120.0, duration))

    # Generate unique 8-char session ID
    session_id = str(uuid.uuid4())[:8]

    # Save session to database
    session_obj = SimulationSession.objects.create(
        session_id  = session_id,
        attack_type = attack_type,
        target      = target,
        intensity   = intensity,
        duration    = duration,
        status      = 'running',
    )

    # Start simulation in background thread (non-blocking)
    thread = threading.Thread(
        target=ATTACK_MAP[attack_type],
        args=(session_obj, intensity, duration),
        daemon=True
    )
    thread.start()

    return JsonResponse({'session_id': session_id, 'status': 'started'})


# ── Stop Simulation ───────────────────────────────────────────

@csrf_exempt
@require_http_methods(['POST', 'OPTIONS'])
def stop_simulation(request, session_id):
    """
    Sets session status to 'stopped' in the database.
    The simulation thread checks this and exits gracefully.
    """
    try:
        session_obj = SimulationSession.objects.get(session_id=session_id)
    except SimulationSession.DoesNotExist:
        return JsonResponse({'error': 'Session not found'}, status=404)

    session_obj.status = 'stopped'
    session_obj.save(update_fields=['status', 'updated_at'])

    # Push stop signal to SSE queue
    q = get_queue(session_id)
    q.put({'type': 'done'})

    return JsonResponse({'status': 'stopped'})


# ── SSE Stream ───────────────────────────────────────────────

def stream_simulation(request, session_id):
    """
    Server-Sent Events endpoint.
    Keeps the HTTP connection open and streams events from the queue
    in real-time to the browser — no WebSocket needed.
    """
    try:
        SimulationSession.objects.get(session_id=session_id)
    except SimulationSession.DoesNotExist:
        return JsonResponse({'error': 'Session not found'}, status=404)

    q = get_queue(session_id)

    def event_generator():
        # Send connected confirmation
        yield f"data: {json.dumps({'type': 'connected', 'session_id': session_id})}\n\n"

        while True:
            try:
                msg = q.get(timeout=1)
                yield f"data: {json.dumps(msg)}\n\n"

                # Close stream when simulation finishes
                if msg.get('type') in ('complete', 'done'):
                    remove_queue(session_id)
                    break

            except Exception:
                # Timeout — check if session is still running
                try:
                    s = SimulationSession.objects.get(session_id=session_id)
                    if s.status in ('completed', 'stopped'):
                        yield f"data: {json.dumps({'type': 'done'})}\n\n"
                        remove_queue(session_id)
                        break
                except SimulationSession.DoesNotExist:
                    break
                # Still running — send heartbeat to keep connection alive
                yield ": heartbeat\n\n"

    response = StreamingHttpResponse(
        event_generator(),
        content_type='text/event-stream'
    )
    response['Cache-Control']      = 'no-cache'
    response['X-Accel-Buffering']  = 'no'
    response['Connection']         = 'keep-alive'
    return response


# ── Session Status ────────────────────────────────────────────

def session_status(request, session_id):
    """Returns full session info including result if completed."""
    try:
        s = SimulationSession.objects.get(session_id=session_id)
    except SimulationSession.DoesNotExist:
        return JsonResponse({'error': 'Session not found'}, status=404)

    data = {
        'session_id':  s.session_id,
        'attack_type': s.attack_type,
        'target':      s.target,
        'intensity':   s.intensity,
        'duration':    s.duration,
        'status':      s.status,
        'started_at':  s.started_at.isoformat(),
        'result':      None,
        'log_count':   s.logs.count(),
        'alert_count': s.alerts.count(),
    }

    # Attach result if simulation completed
    if hasattr(s, 'result'):
        r = s.result
        data['result'] = {
            'risk_score':      r.risk_score,
            'vulnerabilities': r.vulnerabilities,
            'recommendations': r.recommendations,
            'metrics':         r.metrics,
        }

    return JsonResponse(data)


# ── All Sessions ─────────────────────────────────────────────

def list_sessions(request):
    """Returns all sessions from the database (most recent first)."""
    sessions = SimulationSession.objects.all()[:20]
    data = []
    for s in sessions:
        data.append({
            'session_id':  s.session_id,
            'attack_type': s.attack_type,
            'target':      s.target,
            'status':      s.status,
            'started_at':  s.started_at.isoformat(),
        })
    return JsonResponse({'sessions': data})
