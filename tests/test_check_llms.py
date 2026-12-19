"""``wg check``: sanity checks for the optional llms.txt / llms-full.txt output."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from core.linkcheck import check_llms_files, check_output, format_text

from cli import build_parser, main
from tests.site_factory import make_site

ON = {"enabled": True, "full_output": False}
FULL = {"enabled": True, "full_output": True}
OFF = {"enabled": False, "full_output": False}
GOOD = "# Test Site\n\n> A site\n\n## Blog\n\n- [Hi](https://example.com/hi/)\n"


def _out(tmp_path: Path, files: dict[str, bytes | str]) -> Path:
    out = tmp_path / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(
        "<html><body><main></main></body></html>", encoding="utf-8"
    )
    for name, content in files.items():
        if isinstance(content, bytes):
            (out / name).write_bytes(content)
        else:
            (out / name).write_text(content, encoding="utf-8")
    return out


def _rules(problems) -> list[tuple[str, str, str]]:
    return [(p.rule, p.severity, p.file) for p in problems]


@pytest.mark.parametrize(
    "settings", [None, {}, OFF, {"enabled": False, "full_output": True}]
)
def test_disabled_llms_reports_nothing_even_when_files_are_missing(tmp_path, settings):
    out = _out(tmp_path, {})
    assert check_llms_files(out, settings) == []
    assert check_output(out, llms=settings).problems == []


def test_healthy_llms_txt_passes(tmp_path):
    out = _out(tmp_path, {"llms.txt": GOOD})
    report = check_output(out, llms=ON)
    assert report.problems == []
    assert report.exit_code(strict=True) == 0


def test_full_output_off_ignores_a_missing_llms_full_txt(tmp_path):
    assert check_llms_files(_out(tmp_path, {"llms.txt": GOOD}), ON) == []


def test_healthy_llms_and_full_pass(tmp_path):
    out = _out(
        tmp_path,
        {
            "llms.txt": GOOD,
            "llms-full.txt": "\ufeff# Test Site\n\n## Hi\nhttps://example.com/hi/\n",
        },
    )
    assert check_llms_files(out, FULL) == []


def test_missing_files_are_errors(tmp_path):
    out = _out(tmp_path, {})
    assert _rules(check_llms_files(out, FULL)) == [
        ("missing-llms", "error", "llms.txt"),
        ("missing-llms", "error", "llms-full.txt"),
    ]
    report = check_output(out, llms=ON)
    assert report.errors == 1
    assert report.exit_code() == 1


def test_missing_full_only(tmp_path):
    out = _out(tmp_path, {"llms.txt": GOOD})
    assert _rules(check_llms_files(out, FULL)) == [
        ("missing-llms", "error", "llms-full.txt")
    ]


@pytest.mark.parametrize("content", ["", "   \n\n\t\n", "\ufeff"])
def test_empty_files_are_errors(tmp_path, content):
    out = _out(tmp_path, {"llms.txt": content, "llms-full.txt": content})
    assert _rules(check_llms_files(out, FULL)) == [
        ("empty-llms", "error", "llms.txt"),
        ("empty-llms", "error", "llms-full.txt"),
    ]


@pytest.mark.parametrize(
    ("content", "line"),
    [
        ("Test Site\n- [a](b)\n", 1),
        ("## Blog\n", 1),
        ("#Test Site\n", 1),
        ("#  \n", 1),
        ("\n\n- [a](https://x/)\n", 3),
    ],
)
def test_files_without_an_h1_heading_are_malformed(tmp_path, content, line):
    out = _out(tmp_path, {"llms.txt": GOOD, "llms-full.txt": content})
    problems = check_llms_files(out, FULL)
    assert _rules(problems) == [("malformed-llms", "error", "llms-full.txt")]
    assert problems[0].line == line
    assert '"# " heading' in problems[0].message


def test_invalid_utf8_is_malformed(tmp_path):
    out = _out(tmp_path, {"llms.txt": b"# Site\n\xff\xfe broken\n"})
    problems = check_llms_files(out, ON)
    assert _rules(problems) == [("malformed-llms", "error", "llms.txt")]
    assert "UTF-8" in problems[0].message


def test_text_report_lists_llms_problems(tmp_path):
    out = _out(tmp_path, {"llms.txt": ""})
    text = format_text(check_output(out, llms=FULL))
    assert "  Missing llms file (1)" in text
    assert "  Empty llms file (1)" in text
    assert "1 empty-llms" in text and "1 missing-llms" in text


def _site(tmp_path, monkeypatch, llms):
    root = make_site(tmp_path / "site", {"llms": llms})
    monkeypatch.chdir(root)
    return root


def _run(*argv: str) -> int:
    return main(list(argv))


@pytest.mark.parametrize(
    "llms",
    [
        {"enabled": False},
        {"enabled": True},
        {"enabled": True, "full_output": True},
    ],
)
def test_wg_check_on_a_real_build_is_clean(tmp_path, monkeypatch, capsys, llms):
    root = _site(tmp_path, monkeypatch, llms)
    assert (
        _run("check", "--strict", "--json", "--config", str(root / "config.yaml")) == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["errors"] == 0
    assert payload["summary"]["warnings"] == 0
    assert (root / "output" / "llms.txt").exists() is bool(llms["enabled"])


def test_wg_check_no_build_flags_a_deleted_llms_full_txt(tmp_path, monkeypatch, capsys):
    root = _site(tmp_path, monkeypatch, {"enabled": True, "full_output": True})
    config = str(root / "config.yaml")
    assert _run("build", "--config", config) == 0
    (root / "output" / "llms-full.txt").unlink()
    (root / "output" / "llms.txt").write_text("not markdown\n", encoding="utf-8")
    capsys.readouterr()
    assert _run("check", "--no-build", "--json", "--config", config) == 1
    payload = json.loads(capsys.readouterr().out)
    rules = sorted((p["rule"], p["file"]) for p in payload["problems"])
    assert rules == [("malformed-llms", "llms.txt"), ("missing-llms", "llms-full.txt")]


def test_parser_still_accepts_check():
    assert build_parser().parse_args(["check"]).command == "check"
