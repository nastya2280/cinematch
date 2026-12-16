import io
from urllib.error import URLError

import pytest

from app import healthcheck


@pytest.mark.parametrize("status,body,expected", [
    (200, b'{"status":"ok","database":"ok"}', True),
    (200, b'{"status":"ok","database":"down"}', False),
    (200, b'{"status":"ok"}', False),
    (200, b'[]', False),
    (200, b'not-json', False),
    (200, b' ' * 4097, False),
    (503, b'{"status":"ok","database":"ok"}', False),
])
def test_readiness_requires_a_healthy_database(monkeypatch, status, body, expected):
    def open_response(url, *, timeout):
        assert url == "http://127.0.0.1:8000/api/health"
        assert timeout == 6
        response = io.BytesIO(body)
        response.status = status
        return response

    monkeypatch.setattr(healthcheck, "urlopen", open_response)
    assert healthcheck.ready() is expected


def test_failure_does_not_disclose_connection_details(monkeypatch, capsys):
    def unavailable(*args, **kwargs):
        raise URLError("sensitive-database-connection-details")

    monkeypatch.setattr(healthcheck, "urlopen", unavailable)
    assert healthcheck.main() == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Backend readiness: FAIL\n"
