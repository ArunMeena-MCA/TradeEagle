"""File intake helpers: MIME sniffing, ZIP expansion and malware scanning (used by te_engine.verification)."""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Protocol

from te_core.config import get_settings

ALLOWED = {
    "application/pdf": b"%PDF",
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG",
    "image/tiff": None,  # II*\0 or MM\0*
    "application/zip": b"PK\x03\x04",
}


def sniff_mime(data: bytes, declared: str | None, filename: str) -> str | None:
    """Trust magic bytes, not the client's Content-Type or the extension."""
    for mime, magic in ALLOWED.items():
        if magic and data.startswith(magic):
            return mime
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    if is_plain_text(data):  # e.g. a SWIFT MT700 exported as .txt
        return "text/plain"
    return None


def is_plain_text(data: bytes) -> bool:
    """Printable text only (UTF-8 or Latin-1, no NUL / control bytes): no binary can pass as text."""
    if not data or b"\x00" in data[:65536]:
        return False
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    sample = text[:65536]
    bad = sum(1 for ch in sample if ord(ch) < 32 and ch not in "\r\n\t\f")
    return bad == 0 and any(ch.isalnum() for ch in sample)


class MalwareScanner(Protocol):
    async def scan(self, data: bytes) -> str: ...  # clean | infected | skipped


class NoopScanner:
    async def scan(self, data: bytes) -> str:
        return "skipped"


class ClamdScanner:
    """ClamAV daemon over TCP (INSTREAM). Enabled when CLAMD_HOST is set."""

    def __init__(self, host: str, port: int = 3310) -> None:
        self.host, self.port = host, port

    async def scan(self, data: bytes) -> str:
        import asyncio
        import struct

        reader, writer = await asyncio.open_connection(self.host, self.port)
        writer.write(b"zINSTREAM\0")
        for i in range(0, len(data), 65536):
            chunk = data[i:i + 65536]
            writer.write(struct.pack(">I", len(chunk)) + chunk)
        writer.write(struct.pack(">I", 0))
        await writer.drain()
        resp = await reader.read(4096)
        writer.close()
        return "infected" if b"FOUND" in resp else "clean"


def get_scanner() -> MalwareScanner:
    import os

    host = os.environ.get("CLAMD_HOST")
    return ClamdScanner(host) if host else NoopScanner()


@dataclass
class Upload:
    filename: str
    content_type: str | None
    data: bytes


def _expand(uploads: list[Upload]) -> list[tuple[Upload, str | None]]:
    """Expand ZIPs (one level, no nested archives, zip-bomb guard). Returns (upload, parent_zip_name)."""
    out: list[tuple[Upload, str | None]] = []
    max_total = get_settings().max_upload_mb * 1024 * 1024 * 4
    for u in uploads:
        if sniff_mime(u.data, u.content_type, u.filename) != "application/zip":
            out.append((u, None))
            continue
        with zipfile.ZipFile(io.BytesIO(u.data)) as zf:
            total = 0
            for info in zf.infolist():
                if info.is_dir() or info.filename.startswith("__MACOSX"):
                    continue
                total += info.file_size
                if total > max_total:
                    raise ValueError("zip expands beyond the allowed size")
                name = PurePosixPath(info.filename).name
                out.append((Upload(name, None, zf.read(info)), u.filename))
    return out

