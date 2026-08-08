import app as app_module


def test_create_room_rate_limit(test_app):
    client = test_app.test_client()
    app_module.limiter.enabled = True
    try:
        codes = []
        for index in range(11):
            response = client.post('/api/create_room', json={
                'nickname': f'玩家{index}',
                'use_default': True,
                'model': 'm',
            })
            codes.append(response.status_code)
        assert codes[:10] == [200] * 10, codes
        assert codes[-1] == 429, codes
    finally:
        app_module.limiter.enabled = False
