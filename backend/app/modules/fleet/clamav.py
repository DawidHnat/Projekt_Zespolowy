"""Bounded ClamD INSTREAM client; only an explicit clean verdict permits publication."""

import socket
import struct
import time
from pathlib import Path

from app.modules.fleet.documents import ScanVerdict


class ClamAVScanner:
    def __init__(self, host: str, port: int = 3310, timeout: int = 20):
        self.host, self.port, self.timeout = host, port, timeout

    def scan(self, path: Path, *, mime_type: str) -> ScanVerdict:
        deadline = time.monotonic() + self.timeout

        def remaining():
            value = deadline - time.monotonic()
            if value <= 0:
                raise TimeoutError("ClamD deadline exceeded")
            return value

        try:
            with socket.create_connection((self.host, self.port), timeout=remaining()) as client:
                client.sendall(b"zINSTREAM\0")
                total = 0
                with path.open("rb") as source:
                    while chunk := source.read(65536):
                        total += len(chunk)
                        if total > 50 * 1024 * 1024:
                            return ScanVerdict("rejected", "SCAN_SIZE_LIMIT")
                        client.settimeout(remaining())
                        client.sendall(struct.pack("!I", len(chunk)) + chunk)
                client.settimeout(remaining())
                client.sendall(b"\0\0\0\0")
                response = bytearray()
                while len(response) < 4096:
                    client.settimeout(remaining())
                    chunk = client.recv(min(1024, 4096 - len(response)))
                    if not chunk:
                        break
                    response.extend(chunk)
                    if b"\0" in chunk:
                        verdict, _, extra = response.partition(b"\0")
                        if extra:
                            break
                        if verdict == b"stream: OK":
                            return ScanVerdict("clean")
                        if verdict.startswith(b"stream: ") and verdict.endswith(b" FOUND"):
                            return ScanVerdict("rejected", "MALWARE_DETECTED")
                        break
        except (OSError, ValueError):
            pass
        return ScanVerdict("scanner_unavailable", "CLAMAV_UNAVAILABLE")
