import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as app_module  # noqa: E402


@pytest.fixture()
def test_app(tmp_path, monkeypatch):
    """Flask test client fixture with isolated plaza storage and fresh state."""
    release_dir = tmp_path / 'release'
    upload_dir = tmp_path / 'norelease'
    release_dir.mkdir()
    upload_dir.mkdir()
    monkeypatch.setattr(app_module.plaza_runtime, 'STORY_RELEASE_DIR', str(release_dir))
    monkeypatch.setattr(app_module.plaza_runtime, 'STORY_UPLOAD_DIR', str(upload_dir))
    monkeypatch.setattr(app_module.plaza_runtime, 'STORY_COUNTER', 1)
    monkeypatch.setattr(app_module.plaza_runtime, 'save_story_counter', lambda counter: None)

    with app_module.rooms_lock:
        app_module.rooms.clear()
    with app_module.socket_users_lock:
        app_module.socket_users.clear()

    app_module.limiter.enabled = False
    app_module.app.config['TESTING'] = True
    yield app_module.app
    app_module.limiter.enabled = True


def set_plaza_password(password='publish-pass'):
    """Set the shared publish password on both runtime namespaces."""
    from server.security import hash_password
    password_hash = hash_password(password)
    app_module.plaza_runtime.plaza_password_hash = password_hash
    app_module.admin_runtime.plaza_password_hash = password_hash
    return password
