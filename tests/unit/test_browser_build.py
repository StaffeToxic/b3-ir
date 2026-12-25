"""The browser version depends on details of index.html; catch a change before the long build."""

import importlib.util
from pathlib import Path

import pytest

BUILD = Path(__file__).resolve().parents[2] / "browser" / "build.py"
spec = importlib.util.spec_from_file_location("browser_build", BUILD)
assert spec is not None
assert spec.loader is not None
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def test_page_has_a_strict_policy_and_links_its_source() -> None:
    page = build.build_page("https://example.test/tree/abc")
    assert "connect-src 'self'; worker-src 'self'" in page
    assert "'unsafe-inline'; img-src" in page  # styles only
    assert "script-src 'self' 'wasm-unsafe-eval' 'sha256-" in page
    assert 'href="https://example.test/tree/abc"' in page
    assert " onclick=" not in page  # the policy would block it


def test_download_with_another_hash_is_refused(tmp_path: Path) -> None:
    (tmp_path / "a.whl").write_bytes(b"changed")
    with pytest.raises(SystemExit, match=r"a\.whl: SHA-256"):
        build.fetch("https://example.test/a.whl", "0" * 64, tmp_path)
