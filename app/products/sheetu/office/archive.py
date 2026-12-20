"""Bound ZIP-based Office input before any document reader or converter opens it."""
import os
import struct
import zipfile

from app.products.sheetu.office import OfficeError

MAX_ARCHIVE_ENTRIES = 10_000
MAX_EXPANDED_BYTES = 512 * 1024 * 1024
MAX_RATIO = 200
MAX_DIRECTORY_BYTES = 16 * 1024 * 1024


def _unsafe():
    return OfficeError("The compressed file exceeds safe expansion limits. Split it into smaller files and upload again.")


def _check_directory(path):
    # Validate the end record before ZipFile allocates objects for the directory.
    with open(path, "rb") as fh:
        size = os.fstat(fh.fileno()).st_size
        n = min(size, 65535 + 22)
        fh.seek(size - n)
        tail = fh.read(n)
    # Find the EOCD whose comment length is consistent with the actual end.
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0 or len(tail) - pos < 22:
        raise OfficeError("Invalid compressed Office file.")
    _, disk, start_disk, disk_count, count, directory_bytes, offset, comment = struct.unpack_from("<4s4H2IH", tail, pos)
    if len(tail) - pos != 22 + comment or disk or start_disk or disk_count != count:
        raise OfficeError("Invalid compressed Office file.")
    # Multi-disk/ZIP64 central directories are unnecessary within these limits.
    if count > MAX_ARCHIVE_ENTRIES or directory_bytes > MAX_DIRECTORY_BYTES or offset + directory_bytes > size - n + pos:
        raise _unsafe()


def validate_archive(path):
    if not zipfile.is_zipfile(path):
        return
    try:
        _check_directory(path)
        with zipfile.ZipFile(path) as z:
            entries = z.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise _unsafe()
            total = 0
            for member in entries:
                total += member.file_size
                if total > MAX_EXPANDED_BYTES or member.file_size > MAX_RATIO * max(member.compress_size, 1):
                    raise _unsafe()
            # Stream decompression with a second actual-byte bound and CRC check,
            # before handing the archive to an Office library.
            expanded = 0
            for member in entries:
                with z.open(member) as src:
                    while chunk := src.read(64 * 1024):
                        expanded += len(chunk)
                        if expanded > MAX_EXPANDED_BYTES:
                            raise _unsafe()
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError) as exc:
        raise OfficeError("Invalid compressed Office file.") from exc
