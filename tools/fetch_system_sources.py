"""Fetch and verify exact source packages for bundled Linux OS libraries."""
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT=Path(__file__).resolve().parents[1]/'third_party_sources'
manifest=json.loads((ROOT/'LINUX_SYSTEM_SOURCES.json').read_text(encoding='utf-8'))
assert manifest['status']=='passed'
for package in manifest['packages']:
    for item in package['files']:
        path=(ROOT/item['path']).resolve()
        assert path.is_relative_to(ROOT.resolve())
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            with urllib.request.urlopen(item['url'],timeout=120) as response,path.open('wb') as stream:
                while data:=response.read(1024*1024):stream.write(data)
        with path.open('rb') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==item['sha256'],path.name
        assert path.stat().st_size==item['bytes']
print('Verified exact Linux corresponding-source packages:',len(manifest['packages']))
