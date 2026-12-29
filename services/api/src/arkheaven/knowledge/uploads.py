"""Checks an uploaded file, and reads its text within time and memory limits."""

import asyncio
import logging
import subprocess
import sys
from collections.abc import AsyncIterable
from pathlib import PurePath

from arkheaven.core.errors import AppError
from arkheaven.knowledge.parsers import UNREADABLE, UnreadableFile

log = logging.getLogger(__name__)

MAX_SIZE = 10 * 1024 * 1024
MAX_SECONDS = 60


class FileTooLarge(AppError):
    status = 413
    code = "file_too_large"

    def __init__(self) -> None:
        super().__init__("This file is larger than 10 MB. Upload a smaller one.")


class UnsupportedFile(AppError):
    status = 415
    code = "unsupported_file"


async def receive_file(name: str, body: AsyncIterable[bytes]) -> bytes:
    """Read an upload, stopping as soon as it is too large."""
    data = bytearray()
    async for part in body:
        data += part
        if len(data) > MAX_SIZE:
            raise FileTooLarge
    check_type(name, data)
    return bytes(data)


def check_type(name: str, data: bytes | bytearray) -> None:
    if not data:
        raise UnsupportedFile("This file is empty.")
    match PurePath(name).suffix.lower():
        case ".pdf":
            matches = b"%PDF-" in data[:1024]
        case ".docx":
            matches = data.startswith(b"PK\x03\x04")
        case ".txt" | ".md":
            matches = data.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\0" not in data
        case _:
            raise UnsupportedFile("Upload a PDF, Word (.docx), text (.txt) or Markdown (.md) file.")
    if not matches:
        raise UnsupportedFile(
            "This file is locked, damaged or not the type its name says."
            " Save it again as a PDF without a password and upload that."
        )


async def extract_text(name: str, data: bytes) -> str:
    # A thread, because asyncio cannot start processes on the Windows loop psycopg needs.
    return await asyncio.to_thread(_run_parser, name, data)


def _run_parser(name: str, data: bytes) -> str:
    command = [sys.executable, "-m", "arkheaven.knowledge.parsers", name]
    try:
        result = subprocess.run(command, input=data, capture_output=True, timeout=MAX_SECONDS)
    except subprocess.TimeoutExpired:
        raise UnreadableFile("This file took too long to read. Try a smaller one.") from None

    output = result.stdout.decode()
    if result.returncode == UNREADABLE:
        raise UnreadableFile(output)
    if result.returncode != 0:
        # The error output is not logged, because it can quote the file.
        log.warning("the file parser stopped with exit code %s", result.returncode)
        raise UnreadableFile("We could not read this file. It may be damaged. Try saving it again.")
    return output
