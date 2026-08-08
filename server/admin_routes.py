"""Administration, server presets, and announcement routes."""

from typing import List
from urllib.parse import urlparse

from flask import Blueprint, jsonify, redirect, render_template, request, session

from .ratelimit import limiter
from .security import hash_password, verify_password


bp = Blueprint('admin', __name__)


def register_admin_routes(app, runtime):
    bp.runtime = runtime
    app.register_blueprint(bp)


def _runtime():
    return bp.runtime


def _admin_required() -> bool:
    return bool(session.get('admin_logged_in'))


def _normalize_strings(values: List[str]) -> List[str]:
    result = []
    for value in values:
        normalized = str(value).strip()
        if normalized and normalized not in result:
            result.append(normalized)
    return result


@bp.route('/admin', methods=['GET', 'POST'])
@limiter.limit('5 per 10 minutes', methods=['POST'])
def admin_panel():
    runtime = _runtime()
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password') or ''
        valid = username == runtime.admin_username and verify_password(password, runtime.admin_password_hash)
        if valid:
            session['admin_logged_in'] = True
            return redirect('/admin')
        error = '管理员密码尚未配置' if not runtime.admin_password_hash else '账号或密码错误'
        return render_template('admin_login.html', error=error)

    if not _admin_required():
        return render_template('admin_login.html')
    with runtime.rooms_lock:
        room_list = [{
            'code': code,
            'owner': room['owner'],
            'members': list(room['members'].keys()),
            'invite_code': code,
        } for code, room in runtime.rooms.items()]
    return render_template('admin_panel.html', rooms=room_list)


@bp.route('/admin/delete_room', methods=['POST'])
def admin_delete_room():
    runtime = _runtime()
    if not _admin_required():
        return jsonify({'error': '未登录'}), 403
    code = request.form.get('code')
    with runtime.rooms_lock:
        if code not in runtime.rooms:
            return jsonify({'error': '房间不存在'}), 404
        del runtime.rooms[code]
    return jsonify({'success': True})


@bp.route('/api/get_options', methods=['GET'])
def get_options():
    runtime = _runtime()
    masked_urls = []
    for value in runtime.options.get('base_urls', []):
        try:
            parsed = urlparse(value)
            masked_urls.append(parsed.hostname or value[:12] + '***')
        except ValueError:
            masked_urls.append(value[:10] + '***')
    return jsonify({'options': {
        'models': runtime.options.get('models', []),
        'base_urls': runtime.options.get('base_urls', []),
        'base_urls_masked': masked_urls,
    }})


@bp.route('/api/get_admin_options', methods=['GET'])
def get_admin_options():
    if not _admin_required():
        return jsonify({'error': '未登录'}), 403
    return jsonify({'options': _runtime().options})


@bp.route('/api/save_options', methods=['POST'])
def save_options():
    runtime = _runtime()
    if not _admin_required():
        return jsonify({'error': '未登录'}), 403
    data = request.get_json(silent=True) or {}
    values = [data.get('models', []), data.get('base_urls', []), data.get('api_keys', [])]
    if not all(isinstance(value, list) for value in values):
        return jsonify({'error': '参数格式错误'}), 400
    options = {
        'models': _normalize_strings(values[0]),
        'base_urls': _normalize_strings(values[1]),
        'api_keys': _normalize_strings(values[2]),
    }
    runtime.options.clear()
    runtime.options.update(options)
    runtime.config_store.save_options(runtime.options)
    return jsonify({'success': True})


@bp.route('/api/get_plaza_password_status', methods=['GET'])
def get_plaza_password_status():
    runtime = _runtime()
    if not _admin_required():
        return jsonify({'error': '未登录'}), 403
    return jsonify({'set': bool(runtime.plaza_password_hash)})


@bp.route('/api/save_plaza_password', methods=['POST'])
def save_plaza_password():
    runtime = _runtime()
    if not _admin_required():
        return jsonify({'error': '未登录'}), 403
    data = request.get_json(silent=True) or {}
    password = str(data.get('password', ''))
    confirm = str(data.get('confirm', ''))
    if not password:
        return jsonify({'error': '请填写发布口令'}), 400
    if len(password) < 6:
        return jsonify({'error': '发布口令至少6个字符'}), 400
    if password != confirm:
        return jsonify({'error': '两次输入的发布口令不一致'}), 400
    password_hash = hash_password(password)
    runtime.plaza_password_hash = password_hash
    runtime.plaza_runtime.plaza_password_hash = password_hash
    runtime.config_store.save_plaza_password(password_hash)
    return jsonify({'success': True})


@bp.route('/api/get_announcements', methods=['GET'])
def get_announcements():
    return jsonify({'content': _runtime().announcements or ''})


@bp.route('/api/save_announcements', methods=['POST'])
def save_announcements():
    runtime = _runtime()
    if not _admin_required():
        return jsonify({'error': '未登录'}), 403
    content = str((request.get_json(silent=True) or {}).get('content', ''))
    runtime.announcements = content
    runtime.config_store.save_announcements(content)
    return jsonify({'success': True})
