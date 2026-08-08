import io
import json
import os
from types import SimpleNamespace

import app as app_module

from conftest import set_plaza_password


def _publish(client, name='测试故事', password='publish-pass'):
    story = json.dumps({'surface': '汤面', 'answer': '汤底'}, ensure_ascii=False)
    return client.post('/api/upload_to_plaza', data={
        'name': name,
        'password': password,
        'file': (io.BytesIO(story.encode('utf-8')), 'story.json'),
    }, content_type='multipart/form-data')


def test_publish_requires_configured_password(test_app):
    client = test_app.test_client()
    assert _publish(client).status_code == 403


def test_publish_rejects_wrong_password(test_app):
    set_plaza_password()
    client = test_app.test_client()
    assert _publish(client, password='wrong').status_code == 403


def test_publish_with_correct_password(test_app):
    set_plaza_password()
    client = test_app.test_client()
    response = _publish(client)
    assert response.status_code == 200, response.get_json()
    data = response.get_json()
    assert data['success'] is True
    assert data['id'] == '#00001'

    release_dir = app_module.plaza_runtime.STORY_RELEASE_DIR
    files = [name for name in os.listdir(release_dir) if name.endswith('.json')]
    assert len(files) == 1
    with open(os.path.join(release_dir, files[0]), encoding='utf-8') as file:
        stored = json.load(file)
    assert stored['name'] == '测试故事'
    assert 'password' not in stored
    assert stored['data']['answer'] == '汤底'


def test_submit_story_online_password_guard(test_app):
    set_plaza_password()
    client = test_app.test_client()
    payload = {
        'name': '在线故事',
        'surface': '汤面',
        'answer': '汤底',
        'victory_condition': '猜出即可',
        'password': 'wrong',
    }
    assert client.post('/api/submit_story_online', json=payload).status_code == 403
    payload['password'] = 'publish-pass'
    ok = client.post('/api/submit_story_online', json=payload)
    assert ok.status_code == 200, ok.get_json()
    assert ok.get_json()['id'] == '#00001'


def test_edit_and_get_story_with_global_password(test_app):
    set_plaza_password()
    client = test_app.test_client()
    story_id = _publish(client).get_json()['id']

    wrong = client.post('/api/get_story_for_edit', json={'story_id': story_id, 'password': 'bad'})
    assert wrong.status_code == 403

    fetched = client.post('/api/get_story_for_edit', json={'story_id': story_id, 'password': 'publish-pass'})
    assert fetched.status_code == 200, fetched.get_json()
    assert fetched.get_json()['story']['surface'] == '汤面'
    assert 'password' not in fetched.get_json()['story']

    edited = client.post('/api/edit_story', json={
        'story_id': story_id,
        'password': 'publish-pass',
        'answer': '新的汤底',
    })
    assert edited.status_code == 200, edited.get_json()

    again = client.post('/api/get_story_for_edit', json={'story_id': story_id, 'password': 'publish-pass'})
    assert again.get_json()['story']['answer'] == '新的汤底'


def test_edit_requires_global_password(test_app):
    set_plaza_password()
    client = test_app.test_client()
    story_id = _publish(client).get_json()['id']
    response = client.post('/api/edit_story', json={'story_id': story_id, 'password': '', 'answer': 'x'})
    assert response.status_code == 400


def test_admin_saves_plaza_password_then_publish_works(test_app, monkeypatch):
    monkeypatch.setattr(
        app_module.admin_runtime,
        'config_store',
        SimpleNamespace(save_plaza_password=lambda password_hash: None),
    )
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess['admin_logged_in'] = True

    short = client.post('/api/save_plaza_password', json={'password': 'short', 'confirm': 'short'})
    assert short.status_code == 400
    mismatch = client.post('/api/save_plaza_password', json={'password': 'aaaaaa1', 'confirm': 'aaaaaa2'})
    assert mismatch.status_code == 400
    ok = client.post('/api/save_plaza_password', json={'password': 'new-pass', 'confirm': 'new-pass'})
    assert ok.status_code == 200, ok.get_json()

    assert _publish(client, password='new-pass').status_code == 200
    assert _publish(client, password='wrong').status_code == 403
