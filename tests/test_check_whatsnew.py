"""A release stops if What's new has no notes for its version
(packaging/check_whatsnew.py, run by the windows-exe workflow)."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_whatsnew", Path(__file__).resolve().parent.parent / "packaging" / "check_whatsnew.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

NOTES = {"2.0.0": [("New", "Something", "")], "1.9.0": [("Fixed", "Something else", "")]}


def test_a_version_with_notes_can_be_released():
    assert check.problems("v2.0.0", NOTES, "2.0.0") == []


def test_a_version_without_notes_cannot():
    assert any("no What's new notes" in p for p in check.problems("v2.0.1", NOTES, "2.0.1"))
    assert any("no What's new notes" in p for p in check.problems("v2.0.1", {**NOTES, "2.0.1": []}, "2.0.1"))


def test_the_app_version_must_match_the_release():
    assert any("__version__" in p for p in check.problems("v2.0.0", NOTES, "1.9.0"))


def test_this_copy_has_notes_for_its_own_version():
    assert check.problems(f"v{check.__version__}") == []


def test_packaging_helpers_edge_cases(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packaging"))
    import farmbot_app, locales, release_notes

    assert any("no version number" in p for p in check.problems("latest", NOTES, "2.0.0"))
    md = "## [1.2.0]\n- 修复 A\n\n## 其他说明\n不应该被包含\n"
    extracted = release_notes.extract_section("V1.2.0", md)
    assert "修复 A" in extracted and "不应该被包含" not in extracted
    assert farmbot_app._subcommand(["-c", "a.toml", "-v", "gui"]) == "gui"
    assert farmbot_app._subcommand(["--config=a.toml", "run"]) == "run"
    assert farmbot_app._subcommand(["-v"]) is None

    (tmp_path / "en.json").write_text('{"meta": {"code": "en", "name": "English", "native_name": "English"}}', encoding="utf-8")
    (tmp_path / "bad.json").write_text('{"meta": null}', encoding="utf-8")
    probs = locales.check(tmp_path, code=False)
    assert any("bad.json" in p and "meta needs" in p for p in probs)
