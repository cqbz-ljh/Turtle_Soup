import app as app_module


LEGACY_ENDPOINTS = [
    '/chat',
    '/api/send_message',
    '/api/get_ai_reply',
    '/api/get_messages',
    '/api/send_chat_message',
    '/api/get_chat_messages',
    '/api/heartbeat',
    '/api/get_online_users',
]


def test_legacy_ai_endpoints_removed(test_app):
    client = test_app.test_client()
    for path in LEGACY_ENDPOINTS:
        assert client.post(path, json={}).status_code == 404, path
        assert client.get(path).status_code == 404, path


def test_create_join_delete_flow(test_app, monkeypatch):
    monkeypatch.setattr(app_module.room_runtime, 'valid_custom_api_url', lambda url: True)
    owner = test_app.test_client()
    joiner = test_app.test_client()

    created = owner.post('/api/create_room', json={
        'nickname': '房主',
        'base_url': 'https://example.com/v1',
        'api_key': 'k',
        'model': 'm',
    })
    assert created.status_code == 200, created.get_json()
    code = created.get_json()['code']
    assert len(code) == 6

    joined = joiner.post('/api/join_room', json={'nickname': '玩家', 'code': code})
    assert joined.status_code == 200, joined.get_json()

    deleted = owner.post('/api/delete_room', json={'code': code})
    assert deleted.status_code == 200, deleted.get_json()

    missing = joiner.post('/api/join_room', json={'nickname': '新玩家', 'code': code})
    assert missing.status_code == 404


def test_create_room_validation(test_app):
    client = test_app.test_client()
    assert client.post('/api/create_room', json={'nickname': ''}).status_code == 400
    assert client.post('/api/create_room', json={
        'nickname': 'x', 'base_url': 'https://127.0.0.1/v1', 'api_key': 'k', 'model': 'm'
    }).status_code == 400
