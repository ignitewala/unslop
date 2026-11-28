import json

from extension_id import MANIFEST, extension_id_from_manifest
from server import config


def test_manifest_key_matches_server_default():
    # Catches a key change in the manifest that wasn't carried to the server.
    assert extension_id_from_manifest() == config.DEFAULT_EXTENSION_ID


def test_manifest_has_no_web_accessible_resources():
    # LinkedIn is reported to probe for these to detect extensions.
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert "web_accessible_resources" not in manifest
    assert manifest["host_permissions"] == [f"http://{config.HOST}:{config.PORT}/*"]
    # storage holds only the "Check for slop" switch.
    assert manifest.get("permissions") == ["storage"]
