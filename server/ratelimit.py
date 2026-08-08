"""Application-wide rate limiter instance (in-memory, single-process)."""

from flask import jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


def _rate_limit_response(limit):
    response = jsonify({'error': '请求过于频繁，请稍后再试'})
    response.status_code = 429
    return response


limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri='memory://',
    on_breach=_rate_limit_response,
)
