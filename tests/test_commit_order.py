"""Ответ уходит клиенту только после фиксации транзакции.

Иначе следующий запрос того же клиента может не увидеть созданный профиль или группу.
"""
import asyncio
from contextlib import contextmanager

import app.main as main
from app.settings import Settings


def test_transaction_is_committed_before_response(monkeypatch):
    events = []

    class Rows:
        def fetchall(self):
            return []

    class Database:
        def execute(self, *args):
            return Rows()

    @contextmanager
    def connection(settings):
        yield Database()
        events.append("commit")

    monkeypatch.setattr(main, "connection", connection)
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": "/api/genres", "raw_path": b"/api/genres", "query_string": b"", "headers": [],
             "client": ("test", 1), "server": ("test", 80), "root_path": ""}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            assert message["status"] == 200
            events.append("response")

    asyncio.run(main.create_app(Settings())(scope, receive, send))
    assert events == ["commit", "response"]
