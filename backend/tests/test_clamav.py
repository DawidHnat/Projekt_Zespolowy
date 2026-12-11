import struct
from unittest.mock import patch

import pytest

from app.modules.fleet.clamav import ClamAVScanner


class Connection:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.sent = bytearray()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def settimeout(self, value):
        assert 0 < value <= 20

    def sendall(self, value):
        self.sent.extend(value)

    def recv(self, size):
        return next(self.replies, b"")


@pytest.mark.parametrize(
    "replies,status",
    [
        ([b"stream: O", b"K\0"], "clean"),
        ([b"stream: Test-Signature FOUND\0"], "rejected"),
        ([b"stream: size limit ERROR\0"], "scanner_unavailable"),
        ([b"stream: OK"], "scanner_unavailable"),
        ([b"unexpected: OK\0"], "scanner_unavailable"),
        ([b"stream: OK\0extra"], "scanner_unavailable"),
        ([b"x" * 1024] * 4, "scanner_unavailable"),
    ],
)
def test_stream_and_fail_closed(tmp_path, replies, status):
    image = tmp_path / "private-image"
    image.write_bytes(b"synthetic-image")
    connection = Connection(replies)
    with patch("socket.create_connection", return_value=connection):
        verdict = ClamAVScanner("clamav").scan(image, mime_type="image/png")
    assert verdict.status == status
    assert connection.sent == b"zINSTREAM\0" + struct.pack("!I", 15) + b"synthetic-image" + bytes(4)


def test_unavailable_scanner_never_publishes(tmp_path):
    with patch("socket.create_connection", side_effect=TimeoutError):
        assert ClamAVScanner("clamav").scan(tmp_path / "x", mime_type="image/jpeg").status == (
            "scanner_unavailable"
        )
