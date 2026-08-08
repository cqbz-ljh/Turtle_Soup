"""Application composition root for Turtle Soup."""

import datetime
import hashlib
import os
import threading
from types import SimpleNamespace

from dotenv import load_dotenv
from flask import Flask, session
from flask_socketio import SocketIO
from werkzeug.middleware.proxy_fix import ProxyFix

from server.admin_routes import register_admin_routes
from server.config_store import ConfigStore
from server.plaza_routes import register_plaza_routes
from server.prompts import STORY_RESTORE_GUIDE
from server.ratelimit import limiter
from server.room_routes import register_room_routes
from server.security import safe_story_path, valid_custom_api_url
from server.socket_handlers import register_socket_handlers


load_dotenv()


DEFAULT_OPTIONS = {
    'models': ['gpt-5-chat-2025-08-07', 'o3-mini-2025-01-31'],
    'base_urls': [],
    'api_keys': [],
}


config_store = ConfigStore()
config = config_store.load()

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY') or hashlib.sha256(os.urandom(64)).hexdigest()

# 公网部署加固：请求体上限与安全会话标记
app.config['MAX_CONTENT_LENGTH'] = 21 * 1024 * 1024
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.environ.get('SESSION_COOKIE_SECURE') == '1'

# 仅在可信 HTTPS 反代后开启，避免 X-Forwarded-For 伪造绕过限流
if os.environ.get('TRUST_PROXY_HEADERS') == '1':
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

limiter.init_app(app)

socketio = SocketIO(
    app,
    async_mode='threading',
    cors_allowed_origins=None,
    max_http_buffer_size=10 * 1024 * 1024,
)

rooms = {}
rooms_lock = threading.RLock()
socket_users = {}
socket_users_lock = threading.RLock()

story_upload_dir = 'upload/json/norelease'
story_release_dir = 'upload/json/release'
os.makedirs(story_upload_dir, exist_ok=True)
os.makedirs(story_release_dir, exist_ok=True)

options = config.get('options') or dict(DEFAULT_OPTIONS)
preset = config.get('preset')
plaza_password_hash = config.get('plaza_password_hash', '')


def room_session_matches(code, owner_only=False):
    code = (code or '').strip().upper()
    nickname = session.get('nickname')
    if not code or session.get('room_code') != code or not nickname:
        return False
    with rooms_lock:
        room = rooms.get(code)
        if not room or nickname not in room.get('members', {}):
            return False
        return not owner_only or room.get('owner') == nickname


shared_room_state = {
    'rooms': rooms,
    'rooms_lock': rooms_lock,
    'room_session_matches': room_session_matches,
}

room_runtime = SimpleNamespace(
    **shared_room_state,
    options=options,
    valid_custom_api_url=valid_custom_api_url,
    socketio=socketio,
    limiter=limiter,
    preset=preset,
    story_restore_guide=STORY_RESTORE_GUIDE,
)

plaza_runtime = SimpleNamespace(
    **shared_room_state,
    STORY_UPLOAD_DIR=story_upload_dir,
    STORY_RELEASE_DIR=story_release_dir,
    STORY_COUNTER=config.get('story_counter', 1),
    socketio=socketio,
    limiter=limiter,
    save_story_counter=config_store.save_story_counter,
    plaza_password_hash=plaza_password_hash,
)

admin_config = config.get('admin') or {}
admin_runtime = SimpleNamespace(
    rooms=rooms,
    rooms_lock=rooms_lock,
    options=options,
    announcements=config.get('announcements', ''),
    admin_username=admin_config.get('username', 'admin'),
    admin_password_hash=admin_config.get('password_hash', ''),
    plaza_password_hash=plaza_password_hash,
    plaza_runtime=plaza_runtime,
    config_store=config_store,
    limiter=limiter,
)

socket_runtime = SimpleNamespace(
    rooms=rooms,
    rooms_lock=rooms_lock,
    socket_users=socket_users,
    socket_users_lock=socket_users_lock,
    empty_room_grace_seconds=30,
    preset=preset,
    story_restore_guide=STORY_RESTORE_GUIDE,
)

register_room_routes(app, room_runtime)
register_plaza_routes(app, plaza_runtime)
register_admin_routes(app, admin_runtime)
register_socket_handlers(socketio, socket_runtime)


def daily_cleanup_task():
    while True:
        now = datetime.datetime.now()
        next_run = (now + datetime.timedelta(days=1)).replace(hour=3, minute=0, second=0, microsecond=0)
        if now.hour < 3:
            next_run = now.replace(hour=3, minute=0, second=0, microsecond=0)
        socketio.sleep(max(1, int((next_run - now).total_seconds())))
        try:
            with rooms_lock:
                for code in list(rooms):
                    socketio.emit('room_closed', {'message': '房间已关闭'}, room=code)
                rooms.clear()
            with socket_users_lock:
                socket_users.clear()
            print('[定时任务] 已在凌晨3点清空所有房间')
        except Exception as error:
            print(f'[定时任务] 清理失败: {error}')


if __name__ == '__main__':
    socketio.start_background_task(daily_cleanup_task)
    socketio.run(app, host='0.0.0.0', port=5011, debug=False)
