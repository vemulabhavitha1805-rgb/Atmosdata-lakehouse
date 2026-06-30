"""
AtmosData Lakehouse — Storage Abstraction.

Provides a unified file-system interface for local and cloud (S3/GCS) storage
via fsspec. All lake I/O goes through this module so the pipeline can switch
from local to cloud storage by changing a protocol prefix.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import fsspec

from config import LAKE_BASE_PATH


def get_filesystem(protocol: str = "file") -> fsspec.AbstractFileSystem:
    """
    Return an fsspec filesystem for the given protocol.

    Args:
        protocol: "file" for local, "s3" for S3-compatible, "gcs" for GCS.

    Returns:
        An fsspec filesystem instance.
    """
    return fsspec.filesystem(protocol)


def ensure_path(path: Path, fs: Optional[fsspec.AbstractFileSystem] = None) -> None:
    """
    Ensure a directory exists, creating intermediate directories as needed.

    Args:
        path: Directory path to ensure exists.
        fs: Optional fsspec filesystem; defaults to local.
    """
    fs = fs or get_filesystem("file")
    fs.makedirs(str(path), exist_ok=True)


def resolve_lake_path(*parts: str, protocol: str = "file") -> str:
    """
    Resolve a path within the lake base directory.

    Args:
        *parts: Path components relative to LAKE_BASE_PATH.
        protocol: Storage protocol prefix.

    Returns:
        Full path string (e.g., "file:///abs/path/lake/bronze/..." for local).
    """
    resolved = LAKE_BASE_PATH.joinpath(*parts)
    if protocol == "file":
        return str(resolved)
    return f"{protocol}://{resolved}"


def get_lake_base_path() -> Path:
    """Return the absolute base path for the lake storage."""
    return LAKE_BASE_PATH.resolve()
