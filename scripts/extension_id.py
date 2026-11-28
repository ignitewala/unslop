"""Print the Chrome extension ID derived from the `key` in extension/manifest.json.

Chrome takes the SHA-256 of the DER-encoded public key, keeps the first
32 hex characters, and maps 0-f to a-p.
"""

import base64
import hashlib
import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent.parent / "extension" / "manifest.json"


def extension_id_from_key(key_b64: str) -> str:
    digest = hashlib.sha256(base64.b64decode(key_b64)).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest)


def extension_id_from_manifest(manifest: Path = MANIFEST) -> str:
    key = json.loads(manifest.read_text(encoding="utf-8"))["key"]
    return extension_id_from_key(key)


if __name__ == "__main__":
    print(extension_id_from_manifest())
