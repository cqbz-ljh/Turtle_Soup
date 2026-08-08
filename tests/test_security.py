import socket
from unittest import mock

from server.security import (
    hash_password,
    safe_story_path,
    valid_custom_api_url,
    verify_password,
)


def test_hash_password_is_deterministic():
    assert hash_password('abc') == hash_password('abc')
    assert hash_password('abc') != hash_password('abd')


def test_verify_password():
    digest = hash_password('secret')
    assert verify_password('secret', digest)
    assert not verify_password('wrong', digest)
    assert not verify_password('secret', '')


def test_safe_story_path(tmp_path):
    name = 'd9742796-25c3-4035-926c-f57b6eab2c83.json'
    assert safe_story_path(str(tmp_path), name) == str(tmp_path / name)
    assert safe_story_path(str(tmp_path), '../evil.json') is None
    assert safe_story_path(str(tmp_path), 'evil.json') is None
    assert safe_story_path(str(tmp_path), '') is None
    assert safe_story_path(str(tmp_path), 'd9742796.json') is None


def test_valid_custom_api_url_rejects_bad_input():
    assert not valid_custom_api_url('')
    assert not valid_custom_api_url('http://example.com/v1')
    assert not valid_custom_api_url('https://user:pass@example.com/v1')
    assert not valid_custom_api_url('not a url')


def test_valid_custom_api_url_rejects_private_hosts():
    assert not valid_custom_api_url('https://127.0.0.1/v1')
    assert not valid_custom_api_url('https://10.0.0.1/v1')
    assert not valid_custom_api_url('https://[::1]/v1')


def test_valid_custom_api_url_accepts_public_https():
    fake_addrinfo = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))]
    with mock.patch('server.security.socket.getaddrinfo', return_value=fake_addrinfo):
        assert valid_custom_api_url('https://example.com/v1')
