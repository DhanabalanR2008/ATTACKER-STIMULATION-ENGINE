"""
Attack Simulation Engine — Core Logic
Each function runs inside a background thread.
It writes to the database AND pushes to the SSE queue.
"""

import time
import random
import queue
import threading
import psutil
import django

# In-memory store: session_id → Queue (for SSE streaming)
# Database is used for persistence; queue is used for real-time streaming
_sse_queues = {}
_sse_lock   = threading.Lock()


def get_queue(session_id):
    with _sse_lock:
        if session_id not in _sse_queues:
            _sse_queues[session_id] = queue.Queue()
        return _sse_queues[session_id]


def remove_queue(session_id):
    with _sse_lock:
        _sse_queues.pop(session_id, None)


# ── Database helpers (called from threads) ───────────────────

def _save_log(session_obj, stage, message, level='info'):
    """Save a log line to SimulationLog table."""
    from simulation.models import SimulationLog
    SimulationLog.objects.create(
        session=session_obj,
        stage=stage,
        message=message,
        level=level
    )


def _save_alert(session_obj, message):
    """Save a defensive alert to SimulationAlert table."""
    from simulation.models import SimulationAlert
    SimulationAlert.objects.create(
        session=session_obj,
        message=message
    )


def _save_result(session_obj, result_data):
    """Save final result to SimulationResult table."""
    from simulation.models import SimulationResult
    SimulationResult.objects.create(
        session=session_obj,
        risk_score=result_data.get('risk_score', 0),
        vulnerabilities=result_data.get('vulnerabilities', []),
        recommendations=result_data.get('recommendations', []),
        metrics=result_data.get('metrics', {})
    )


def _update_status(session_obj, status):
    """Update session status in database."""
    session_obj.status = status
    session_obj.save(update_fields=['status', 'updated_at'])


# ── Push to SSE queue + save to DB ───────────────────────────

def _push(q, session_obj, msg):
    """Push event to SSE queue AND save relevant data to DB."""
    q.put(msg)

    msg_type = msg.get('type')
    if msg_type == 'log':
        _save_log(session_obj, msg.get('stage', 'INFO'), msg.get('message', ''), msg.get('level', 'info'))
    elif msg_type == 'status':
        _save_log(session_obj, 'SYSTEM', msg.get('message', ''), 'status')
    elif msg_type == 'alert':
        _save_alert(session_obj, msg.get('message', ''))


# ════════════════════════════════════════════════════════════
# PHISHING SIMULATION
# ════════════════════════════════════════════════════════════

def simulate_phishing(session_obj, intensity, duration):
    q = get_queue(session_obj.session_id)
    total = int(duration)
    emails_sent = 0
    credentials_captured = 0
    accounts_compromised = 0

    stages = [
        ('RECON',    'Gathering target information and email addresses...'),
        ('CRAFT',    'Crafting convincing phishing email templates...'),
        ('DEPLOY',   'Deploying phishing infrastructure (fake login pages)...'),
        ('SEND',     'Sending phishing emails to target users...'),
        ('MONITOR',  'Monitoring click-through and credential submission rates...'),
        ('COLLECT',  'Collecting captured credentials from phishing pages...'),
        ('ESCALATE', 'Attempting account takeover with captured credentials...'),
        ('PERSIST',  'Establishing persistence in compromised accounts...'),
    ]

    _push(q, session_obj, {'type': 'status', 'message': f'🎯 Phishing simulation started against {session_obj.target}', 'level': 'status'})
    time.sleep(0.5)

    for i, (stage, desc) in enumerate(stages):
        if session_obj.status == 'stopped':
            break

        # Refresh from DB to check if stopped
        session_obj.refresh_from_db()
        if session_obj.status == 'stopped':
            break

        _push(q, session_obj, {'type': 'log', 'stage': stage, 'message': desc, 'level': 'warning'})

        step_dur = total / len(stages)
        steps    = max(4, int(step_dur * 4))

        for j in range(steps):
            session_obj.refresh_from_db()
            if session_obj.status == 'stopped':
                break
            time.sleep(0.25)

            if stage == 'SEND':
                emails_sent += random.randint(1, int(intensity) * 3)
            elif stage == 'COLLECT':
                credentials_captured += random.randint(0, max(1, int(intensity)))
            elif stage == 'ESCALATE':
                if credentials_captured > 0:
                    accounts_compromised += random.randint(0, 1)

            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory().percent
            progress = int((i / len(stages) + j / (steps * len(stages))) * 100)

            q.put({'type': 'metrics', 'data': {
                'emails_sent': emails_sent,
                'credentials_captured': credentials_captured,
                'accounts_compromised': accounts_compromised,
                'click_rate': round(random.uniform(5, 25 + intensity * 2), 1),
                'cpu': cpu, 'memory': mem, 'progress': progress
            }})

        if stage in ('DEPLOY', 'COLLECT'):
            alert = random.choice([
                '🛡️ ALERT: Suspicious domain registered (lookalike detected)',
                '🛡️ ALERT: Email gateway flagged bulk-sending pattern',
                '🛡️ ALERT: MFA challenge triggered on login attempt',
                '🛡️ ALERT: SIEM correlated phishing indicators',
            ])
            _push(q, session_obj, {'type': 'alert', 'message': alert, 'level': 'danger'})

    vulnerabilities = ['No MFA on email accounts', 'Insufficient email security training', 'DMARC/DKIM/SPF gaps detected'] if credentials_captured > 0 else ['DMARC/DKIM/SPF gaps detected']
    recommendations = ['Enforce MFA across all user accounts', 'Deploy anti-phishing email gateway', 'Conduct regular security awareness training', 'Implement DMARC/DKIM/SPF authentication']

    result = {
        'attack_type': 'Phishing',
        'target': session_obj.target,
        'risk_score': min(100, credentials_captured * 15 + accounts_compromised * 30),
        'vulnerabilities': vulnerabilities,
        'recommendations': recommendations,
        'metrics': {'emails_sent': emails_sent, 'credentials_captured': credentials_captured, 'accounts_compromised': accounts_compromised}
    }

    _save_result(session_obj, result)
    _update_status(session_obj, 'completed')
    q.put({'type': 'complete', 'result': result})


# ════════════════════════════════════════════════════════════
# BRUTE FORCE SIMULATION
# ════════════════════════════════════════════════════════════

def simulate_brute_force(session_obj, intensity, duration):
    q = get_queue(session_obj.session_id)
    total = int(duration)
    attempts = 0
    successes = 0
    locked_accounts = 0

    stages = [
        ('WORDLIST', 'Loading credential dictionaries and wordlists...'),
        ('ENUM',     'Enumerating valid usernames from target system...'),
        ('SPRAY',    'Performing password spray attack (low-and-slow)...'),
        ('BRUTE',    'Launching targeted brute force on identified accounts...'),
        ('BYPASS',   'Attempting lockout bypass via IP rotation...'),
        ('CRACK',    'Offline hash cracking with GPU acceleration...'),
        ('VERIFY',   'Verifying captured credentials against live system...'),
        ('ACCESS',   'Attempting privilege escalation with valid credentials...'),
    ]

    _push(q, session_obj, {'type': 'status', 'message': f'💥 Brute Force simulation started against {session_obj.target}', 'level': 'status'})
    time.sleep(0.5)

    for i, (stage, desc) in enumerate(stages):
        session_obj.refresh_from_db()
        if session_obj.status == 'stopped':
            break

        _push(q, session_obj, {'type': 'log', 'stage': stage, 'message': desc, 'level': 'warning'})

        step_dur = total / len(stages)
        steps    = max(4, int(step_dur * 4))
        speed    = int(intensity) * 50

        for j in range(steps):
            session_obj.refresh_from_db()
            if session_obj.status == 'stopped':
                break
            time.sleep(0.25)

            attempts += random.randint(speed // 2, speed)
            if stage in ('BRUTE', 'CRACK', 'VERIFY'):
                if random.random() < 0.02 * (intensity / 5):
                    successes += 1
            if stage == 'SPRAY' and random.random() < 0.1:
                locked_accounts += 1

            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory().percent
            progress = int((i / len(stages) + j / (steps * len(stages))) * 100)

            q.put({'type': 'metrics', 'data': {
                'attempts': attempts, 'successes': successes,
                'locked_accounts': locked_accounts,
                'attempts_per_sec': random.randint(speed // 2, speed),
                'cpu': cpu, 'memory': mem, 'progress': progress
            }})

        if stage in ('SPRAY', 'BRUTE'):
            alert = random.choice([
                '🛡️ ALERT: Account lockout threshold triggered',
                '🛡️ ALERT: IDS detected rapid authentication failures',
                '🛡️ ALERT: SIEM raised brute force alert rule',
                '🛡️ ALERT: WAF blocking repeated failed login attempts',
            ])
            _push(q, session_obj, {'type': 'alert', 'message': alert, 'level': 'danger'})

    vulnerabilities = ['Weak password policy', 'No rate-limiting on auth endpoint']
    if successes > 0:
        vulnerabilities.append('Account lockout policy too lenient')
    recommendations = ['Enforce strong password policy (12+ chars)', 'Implement account lockout after 5 failed attempts', 'Deploy MFA on all auth points', 'Rate-limit authentication endpoints', 'Use CAPTCHA on login forms']

    result = {
        'attack_type': 'Brute Force',
        'target': session_obj.target,
        'risk_score': min(100, successes * 40 + max(0, 5 - locked_accounts) * 5),
        'vulnerabilities': vulnerabilities,
        'recommendations': recommendations,
        'metrics': {'total_attempts': attempts, 'successful_logins': successes, 'accounts_locked': locked_accounts}
    }

    _save_result(session_obj, result)
    _update_status(session_obj, 'completed')
    q.put({'type': 'complete', 'result': result})


# ════════════════════════════════════════════════════════════
# DDOS SIMULATION
# ════════════════════════════════════════════════════════════

def simulate_ddos(session_obj, intensity, duration):
    q = get_queue(session_obj.session_id)
    total = int(duration)
    packets_sent = 0
    bandwidth_gbps = 0
    downtime_seconds = 0

    stages = [
        ('BOTNET',    'Assembling botnet from compromised nodes...'),
        ('AMP',       'Identifying amplification vectors (DNS/NTP/SSDP)...'),
        ('FLOOD',     'Launching volumetric UDP flood attack...'),
        ('SYN',       'Executing TCP SYN flood to exhaust connections...'),
        ('HTTP',      'Launching Layer 7 HTTP flood (application layer)...'),
        ('SLOWLORIS', 'Deploying slow-rate attack to exhaust server threads...'),
        ('PIVOT',     'Pivoting attack vectors to evade mitigation...'),
        ('PERSIST',   'Sustaining attack to test recovery time...'),
    ]

    _push(q, session_obj, {'type': 'status', 'message': f'🌊 DDoS simulation started against {session_obj.target}', 'level': 'status'})
    time.sleep(0.5)

    for i, (stage, desc) in enumerate(stages):
        session_obj.refresh_from_db()
        if session_obj.status == 'stopped':
            break

        _push(q, session_obj, {'type': 'log', 'stage': stage, 'message': desc, 'level': 'warning'})

        step_dur = total / len(stages)
        steps    = max(4, int(step_dur * 4))
        mult     = int(intensity) * 1000

        for j in range(steps):
            session_obj.refresh_from_db()
            if session_obj.status == 'stopped':
                break
            time.sleep(0.25)

            packets_sent   += random.randint(mult, mult * 3)
            bandwidth_gbps  = round(random.uniform(0.5, 2.5) * intensity, 2)
            if stage in ('FLOOD', 'SYN', 'HTTP') and random.random() < 0.3:
                downtime_seconds += 1

            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory().percent
            progress = int((i / len(stages) + j / (steps * len(stages))) * 100)

            q.put({'type': 'metrics', 'data': {
                'packets_sent': packets_sent, 'bandwidth_gbps': bandwidth_gbps,
                'downtime_seconds': downtime_seconds,
                'active_bots': random.randint(100, 500) * int(intensity),
                'cpu': cpu, 'memory': mem, 'progress': progress
            }})

        if stage in ('FLOOD', 'SYN'):
            alert = random.choice([
                '🛡️ ALERT: Traffic anomaly detected — DDoS signature matched',
                '🛡️ ALERT: CDN scrubbing center activated',
                '🛡️ ALERT: Rate limiting applied by upstream ISP',
                '🛡️ ALERT: Anycast routing engaged to absorb traffic',
            ])
            _push(q, session_obj, {'type': 'alert', 'message': alert, 'level': 'danger'})

    vulnerabilities = ['No CDN or traffic scrubbing service', 'Single point of failure in architecture']
    if downtime_seconds > 10:
        vulnerabilities.append('Insufficient DDoS mitigation capacity')
    recommendations = ['Deploy CDN with built-in DDoS mitigation', 'Configure rate limiting at network edge', 'Implement traffic scrubbing services', 'Design redundant distributed infrastructure', 'Create DDoS response runbook']

    result = {
        'attack_type': 'DDoS',
        'target': session_obj.target,
        'risk_score': min(100, downtime_seconds * 3 + int(bandwidth_gbps) * 10),
        'vulnerabilities': vulnerabilities,
        'recommendations': recommendations,
        'metrics': {'total_packets': packets_sent, 'peak_bandwidth_gbps': bandwidth_gbps, 'downtime_seconds': downtime_seconds}
    }

    _save_result(session_obj, result)
    _update_status(session_obj, 'completed')
    q.put({'type': 'complete', 'result': result})


# ── Dispatcher ───────────────────────────────────────────────
ATTACK_MAP = {
    'phishing':    simulate_phishing,
    'brute_force': simulate_brute_force,
    'ddos':        simulate_ddos,
}
