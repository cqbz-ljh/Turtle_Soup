"""HTTP routes for the room lifecycle.

Real-time Q&A, chat and AI rulings run over Socket.IO; this module only keeps
the room lifecycle endpoints still used by the frontend.
"""

import random
import string
import time
from typing import Any, Dict, Optional

from flask import Blueprint, jsonify, render_template, request, session

from .ratelimit import limiter


bp = Blueprint('rooms', __name__)


def register_room_routes(app, runtime):
    bp.runtime = runtime
    app.register_blueprint(bp)


def _runtime():
    return bp.runtime


def _new_room_code(length: int = 6) -> str:
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))


@bp.route('/')
def index():
    return render_template('index.html')


@bp.route('/api/create_room', methods=['POST'])
@limiter.limit('10 per minute')
def create_room():
    runtime = _runtime()
    data = request.get_json(silent=True) or {}
    nickname = (data.get('nickname') or '').strip()
    use_default = data.get('use_default', False)
    model = (data.get('model') or '').strip()
    if not nickname:
        return jsonify({'error': '请填写昵称'}), 400
    if use_default:
        options = runtime.options
        if (not options.get('base_urls') or not options.get('api_keys')
                or not options['base_urls'][0] or not options['api_keys'][0]):
            return jsonify({'error': '服务器未配置默认 API，请使用自定义模式'}), 500
        base_url = options['base_urls'][0]
        api_key = options['api_keys'][0]
    else:
        base_url = (data.get('base_url') or '').strip()
        api_key = (data.get('api_key') or '').strip()
        if not (base_url and api_key):
            return jsonify({'error': '请填写完整的 API 配置'}), 400
        if not runtime.valid_custom_api_url(base_url):
            return jsonify({'error': '仅支持可公开访问的 HTTPS API 地址'}), 400
    if not model:
        return jsonify({'error': '请选择模型'}), 400
    if len(nickname) > 16 or len(model) > 100:
        return jsonify({'error': '昵称或模型名称过长'}), 400

    code = _new_room_code()
    with runtime.rooms_lock:
        while code in runtime.rooms:
            code = _new_room_code()
        runtime.rooms[code] = {
            'owner': nickname,
            'base_url': base_url,
            'api_key': api_key,
            'model': model,
            'messages': [],
            'ai_context': [],
            'case_id': None,
            'members': {nickname: {'nickname': nickname}},
            'online_users': {},
            'chat_messages': [],
            'question_queue': [],
            'active_question': None,
            'resolving': False,
            'passed': False,
        }
    session['nickname'] = nickname
    session['room_code'] = code
    return jsonify({'code': code, 'room': {'owner': nickname, 'model': model}})


@bp.route('/api/join_room', methods=['POST'])
@limiter.limit('30 per minute')
def join_room():
    runtime = _runtime()
    data = request.get_json(silent=True) or {}
    nickname = (data.get('nickname') or '').strip()
    code = (data.get('code') or '').strip().upper()
    if not (nickname and code):
        return jsonify({'error': '参数不完整'}), 400
    if len(nickname) > 16:
        return jsonify({'error': '昵称不能超过16个字符'}), 400
    with runtime.rooms_lock:
        room = runtime.rooms.get(code)
        if not room:
            return jsonify({'error': '房间不存在'}), 404
        if nickname in room['members']:
            return jsonify({'error': '昵称已存在'}), 400
        room['members'][nickname] = {'nickname': nickname}
        room.setdefault('online_users', {})[nickname] = time.time()
        room.setdefault('chat_messages', [])
        response_room = {'owner': room['owner'], 'model': room['model']}
    session['nickname'] = nickname
    session['room_code'] = code
    return jsonify({'success': True, 'room': response_room})


@bp.route('/api/delete_room', methods=['POST'])
def delete_room():
    runtime = _runtime()
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip().upper()
    if not runtime.room_session_matches(code, owner_only=True):
        return jsonify({'error': '只有房主可以删除房间'}), 403
    with runtime.rooms_lock:
        if code not in runtime.rooms:
            return jsonify({'error': '房间不存在'}), 404
        del runtime.rooms[code]
    return jsonify({'success': True})
