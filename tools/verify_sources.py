"""Verify the supplied upstream source archives without downloading anything."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "third_party_sources"
index = json.loads((root / "SOURCES.json").read_text(encoding="utf-8"))
for name, expected in index.items():
    path = root / name
    assert path.is_file() and path.stat().st_size == expected["bytes"], name
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"], name
print(f"Verified {len(index)} upstream source archives.")
