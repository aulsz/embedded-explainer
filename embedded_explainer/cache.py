"""
SHA-256-based response cache.
Key = hash(file_content + "::" + depth) so the same file at different depths
gets separate cache entries.

Cache lives in ~/.cache/embedded-explainer/ — one JSON file per hash.
"""

import hashlib
import json
from pathlib import Path

CACHE_DIR = Path.home() / ".cache" / "embedded-explainer"


def compute_hash(content: str, depth: str) -> str:
    key = f"{content}::{depth}"
    return hashlib.sha256(key.encode()).hexdigest()[:20]


def get_cached(file_hash: str) -> str | None:
    cache_file = CACHE_DIR / f"{file_hash}.json"
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            return data.get("response")
        except (json.JSONDecodeError, KeyError):
            return None
    return None


def save_cache(file_hash: str, response: str) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"{file_hash}.json"
    cache_file.write_text(
        json.dumps({"response": response}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def clear_cache() -> int:
    """Remove all cached responses. Returns number of files deleted."""
    if not CACHE_DIR.exists():
        return 0
    files = list(CACHE_DIR.glob("*.json"))
    for f in files:
        f.unlink()
    return len(files)
