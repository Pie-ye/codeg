"""Read a limited Hub summary after Codeg validates its browser bearer token."""
import http.client
import json
from contextlib import closing
from pathlib import Path

BASE = '/_codeg/usage'
SCRIPT = Path(__file__).with_name('codeg_usage.js')
FIELDS = ('codex_5h_used_percent', 'codex_5h_reset_display', 'codex_weekly_used_percent',
          'codex_reset_display', 'grok_weekly_used_percent', 'grok_reset_display',
          'deepseek_cny', 'deepseek_status', 'antigravity_5h_used_percent', 'antigravity_5h_reset_display')


def serve(handler, target, path):
    if handler.command not in ('GET', 'HEAD'):
        handler._send_bytes(405, b'', 'text/plain', {'Allow': 'GET, HEAD'})
        return
    if path == BASE + '.js':
        handler._send_bytes(200, SCRIPT.read_bytes(), 'application/javascript; charset=utf-8')
        return
    bearer = handler.headers.get('Authorization', '')
    if not bearer.startswith('Bearer ') or not bearer[7:].strip():
        handler._send_bytes(401, b'{}', 'application/json')
        return
    try:
        with closing(http.client.HTTPConnection(*target, timeout=4)) as auth:
            auth.request('POST', '/api/health', b'{}', {'Authorization': bearer,
                         'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest'})
            status = auth.getresponse().status
        if status != 200:
            handler._send_bytes(401 if status in (401, 403) else 502, b'{}', 'application/json')
            return
        with closing(http.client.HTTPConnection('127.0.0.1', 50048, timeout=4)) as hub:
            hub.request('GET', '/api/homepage')
            response = hub.getresponse()
            data = json.load(response) if response.status == 200 else None
        if not isinstance(data, dict):
            raise ValueError('missing summary')
        summary = {key: data.get(key) for key in FIELDS}
    except (OSError, ValueError, http.client.HTTPException):
        handler._send_bytes(502, b'{}', 'application/json')
        return
    handler._send_bytes(200, json.dumps(summary).encode(), 'application/json')
