"""Deferred server-only transport for an approved Hermes Guide provider."""
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise HTTPError(request.full_url, code, 'Unexpected provider redirect', headers, fp)


def ask_hermes(question, guide_context):
    """Call the configured provider only when a future release explicitly invokes this adapter."""
    endpoint = os.getenv('HERMES_GUIDE_URL', '')
    token = os.getenv('HERMES_GUIDE_TOKEN', '')
    target = urlsplit(endpoint)
    if target.scheme != 'https' or not target.hostname or target.username or target.password or not token:
        raise RuntimeError('Hermes Guide is not configured.')
    if not isinstance(question, str) or len(question) > 3000:
        raise ValueError('The Guide question must be text within 3,000 characters.')
    payload = json.dumps({'question': question, 'guide_context': guide_context}).encode()
    if len(payload) > 32_000:
        raise ValueError('The Guide context is too large.')
    request = Request(endpoint, data=payload, method='POST', headers={
        'Content-Type':'application/json', 'Accept':'application/json', 'Authorization':'Bearer '+token,
    })
    with build_opener(NoRedirect()).open(request, timeout=8) as response:
        if response.headers.get_content_type() != 'application/json':
            raise RuntimeError('Unexpected Hermes Guide response.')
        raw = response.read(65_537)
    if len(raw) > 65_536:
        raise RuntimeError('Hermes Guide response is too large.')
    document = json.loads(raw)
    answer = document.get('answer') if isinstance(document, dict) else None
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError('Hermes Guide returned no answer.')
    return answer
