"""Fetch exact upstream source archives for a Git checkout; verify every digest."""
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1] / "third_party_sources"
sources = json.loads((ROOT / "SOURCES.json").read_text(encoding="utf-8"))
for name, item in sources.items():
    target = ROOT / name
    if not target.exists():
        request = urllib.request.Request(item["url"], headers={"User-Agent": "The-Ascension-Advanced-Chess/1.1.1"})
        with urllib.request.urlopen(request, timeout=60) as response, target.with_suffix(target.suffix + ".part").open("wb") as output:
            while block := response.read(1024 * 1024):
                output.write(block)
        target.with_suffix(target.suffix + ".part").replace(target)
    with target.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"], name
    assert target.stat().st_size == item["bytes"], name
print(f"Verified {len(sources)} exact source archives. Original licenses are preserved in every archive.")
