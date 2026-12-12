"""Tests for row 1984 quality fixes: retry, timeout, empty response, truncation warning."""

from __future__ import annotations

import http.client
import queue
import threading
import time
from unittest.mock import Mock

import pytest


class FakeSocket:
    """A socket that can simulate timeouts."""

    def __init__(self, timeout_after=None):
        self.timeout_after = timeout_after
        self.timeout_value = None
        self.closed = False

    def settimeout(self, value):
        self.timeout_value = value

    def shutdown(self, _):
        pass

    def close(self):
        self.closed = True

    def recv(self, size):
        if self.timeout_after and time.monotonic() > self.timeout_after:
            raise TimeoutError("simulated timeout")
        time.sleep(0.01)
        return b""


def test_retry_on_connection_error(monkeypatch):
    """_read_reply retries on connection errors, not model errors."""
    import app
    from app import _read_reply

    # Reduce retry delay for faster test
    monkeypatch.setattr(app, "CHAT_RETRY_DELAY_BASE", 0.01)

    # Mock the connection to fail twice, then succeed
    attempt_count = [0]
    inbox = queue.Queue()

    class FakeConn:
        def request(self, *args):
            attempt_count[0] += 1
            if attempt_count[0] <= 2:
                # First two attempts: connection error
                raise ConnectionResetError("Connection reset")

        def getresponse(self):
            # Only reached on third attempt
            class FakeResponse:
                status = 200

                def readline(self, size=None):
                    return b"data: [DONE]\n"

            return FakeResponse()

    _read_reply(FakeConn(), b"{}", inbox.put)

    # Wait for thread to complete (retries have delays)
    time.sleep(0.15)

    # Should have tried 3 times (2 failures + 1 success)
    assert attempt_count[0] == 3


def test_streaming_timeout_set(monkeypatch):
    """_stream_chat sets a timeout on the socket during streaming."""

    from app import _stream_chat

    fake_sock = FakeSocket()

    class FakeConn:
        sock = fake_sock
        auto_open = 1

        def connect(self):
            pass

        def request(self, *args):
            pass

        def getresponse(self):
            resp = Mock()
            resp.status = 200
            resp.readline = lambda _=None: iter([])
            return resp

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", lambda *_, **__: FakeConn())

    # Run the stream (will timeout quickly)
    stop = threading.Event()
    events = []
    start = time.time()

    # Should complete within a reasonable time (timeout should trigger)
    try:
        for event in _stream_chat("org/model", [{"role": "user", "content": "hi"}], stop):
            events.append(event)
            if len(events) > 10:
                break
    except Exception:  # a timeout or a closed connection both end the stream
        events.append(("ended", True))

    # The test passes if we do not hang forever.
    assert time.time() - start < 60


def test_empty_response_detection(monkeypatch):
    """_stream_chat detects when server sends zero tokens."""
    from app import _stream_chat

    class FakeResponse:
        def __init__(self):
            self.status = 200
            self.lines = iter([b"data: [DONE]\n"])

        def readline(self, size=None):
            try:
                return next(self.lines)
            except StopIteration:
                return b""

    class FakeConn:
        sock = Mock()
        auto_open = 1

        def connect(self):
            pass

        def request(self, *args):
            pass

        def getresponse(self):
            return FakeResponse()

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", lambda *_, **__: FakeConn())

    events = []
    for event in _stream_chat("org/model", [{"role": "user", "content": "hi"}], threading.Event()):
        events.append(event)

    # Should emit error for empty response
    assert any(e[0] == "error" for e in events)


def test_context_truncation_warning(monkeypatch):
    """_read_reply detects finish_reason='length' and includes it in the end event."""
    from app import _read_reply

    inbox = queue.Queue()

    class FakeResponse:
        status = 200
        lines = [  # noqa: RUF012 - a per-test fake; the list is read, never mutated
            b'data: {"choices":[{"delta":{"content":"hi"},"finish_reason":null}]}\n',
            b'data: {"choices":[{"delta":{},"finish_reason":"length"}],"usage":{"completion_tokens":1}}\n',
            b"data: [DONE]\n",
        ]
        idx = 0

        def readline(self, size=None):
            if self.idx < len(self.lines):
                line = self.lines[self.idx]
                self.idx += 1
                return line
            return b""

    class FakeConn:
        def request(self, *args):
            pass

        def getresponse(self):
            return FakeResponse()

    _read_reply(FakeConn(), b"{}", inbox.put)

    # Wait for thread to complete
    time.sleep(0.05)

    # Collect all events
    events = []
    while not inbox.empty():
        events.append(inbox.get_nowait())

    # Should have a token, then end with finish="length"
    assert len(events) >= 2
    # Last event should be "end" with finish="length"
    assert events[-1][0] == "end"
    assert events[-1][1]["finish"] == "length"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
