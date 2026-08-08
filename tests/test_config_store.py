from server.config_store import ConfigStore


def test_config_roundtrip(tmp_path):
    path = tmp_path / 'config.json'
    store = ConfigStore(str(path))
    store.save_story_counter(42)
    store.save_announcements('公告')
    store.save_plaza_password('hash-value')
    store.save_options({'models': ['m1'], 'base_urls': ['https://x/v1'], 'api_keys': ['k']})

    config = store.load()
    assert config['story_counter'] == 42
    assert config['announcements'] == '公告'
    assert config['plaza_password_hash'] == 'hash-value'
    assert config['options'] == {'models': ['m1'], 'base_urls': ['https://x/v1'], 'api_keys': ['k']}
