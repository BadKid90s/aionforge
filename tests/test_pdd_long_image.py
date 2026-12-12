"""Unit tests for pdd_long_image.py（不调用图片模型）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "pdd-helper" / "scripts"))
import pdd_long_image


def _make_img(path: Path, size: tuple[int, int], color: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)


def _make_workspace(root: Path, meta: dict[str, object] | None = None) -> Path:
    ws = root / "wild-soul"
    _make_img(ws / "main" / "short-白-hero.png", (1024, 1024), (210, 200, 195))
    _make_img(ws / "bg_white" / "short-白.png", (1024, 1024), (255, 255, 255))
    payload = {
        "slug": "wild-soul",
        "product_name": "短袖T恤",
        "style": "short",
        "pdd_profile": "短袖",
        "colors": ["白", "黑"],
        "hero_color": "白",
    }
    if meta:
        payload.update(meta)
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "meta.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return ws


def test_generate_dry_run_builds_pdd_command(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path)
    parser = pdd_long_image.build_parser()
    args = parser.parse_args(["generate", str(ws), "--dry-run", "--forge-cmd", "python"])
    assert args.func(args) == 0


def test_dry_run_payload_shape(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ws = _make_workspace(tmp_path)
    parser = pdd_long_image.build_parser()
    args = parser.parse_args(["generate", str(ws), "--dry-run", "--forge-cmd", "python"])
    args.func(args)
    payload = json.loads(capsys.readouterr().out)

    assert payload["dry_run"] is True
    assert payload["style"] == "short"
    assert payload["color"] == "白"
    assert payload["aspect"] == "2:3"
    assert payload["out"].endswith(str(Path("auxiliary") / "short-long.png"))
    assert len(payload["refs"]) == 2
    assert payload["refs"][0].endswith("short-白-hero.png")
    assert payload["refs"][1].endswith("short-白.png")
    command = payload["command"]
    assert command[0] == "python"
    assert command[2:5] == ["kit", "run", "--plan"]
    assert command[5].endswith("plan.long.json")
    assert "--force" in command
    assert "严禁拼图" in payload["prompt"]
    assert "严禁出现任何文字" in payload["prompt"]


def test_plan_writes_long_plan_json(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path)
    code = pdd_long_image.main(["plan", str(ws)])
    assert code == 0
    plan_path = ws / "plan.long.json"
    assert plan_path.is_file()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    assert plan["stage"] == "long"
    assert len(plan["jobs"]) == 1
    job = plan["jobs"][0]
    assert job["aspect"] == "2:3"
    assert job["status"] == "pending"
    assert Path(job["out"]).name == "short-long.png"


def test_generate_reports_missing_reference(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path)
    (ws / "bg_white" / "short-白.png").unlink()
    (ws / "bg_white").rmdir()
    code = pdd_long_image.main(
        ["generate", str(ws), "--dry-run", "--forge-cmd", "python"]
    )
    assert code == 2


def test_resolve_style_and_color_from_meta(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path, {"style": "long", "pdd_profile": "长袖", "hero_color": "藏青"})
    meta = pdd_long_image.load_meta(ws)
    assert pdd_long_image.resolve_style(meta, None) == "long"
    assert pdd_long_image.resolve_color(meta, None) == "藏青"
    assert pdd_long_image.resolve_style(meta, "short") == "short"


def test_find_white_bg_skips_back_image(tmp_path: Path) -> None:
    ws = _make_workspace(tmp_path)
    _make_img(ws / "bg_white" / "short-黑-back.png", (1024, 1024), (10, 10, 10))
    assert pdd_long_image.find_white_bg(ws, "short", "白") == ws / "bg_white" / "short-白.png"
    fallback = pdd_long_image.find_white_bg(ws, "short", "藏青")
    assert fallback is not None
    assert "-back" not in fallback.stem


def test_normalize_image_fixes_ratio_and_size(tmp_path: Path) -> None:
    src = tmp_path / "auxiliary" / "short-long.png"
    _make_img(src, (1000, 1000), (180, 180, 180))
    result = pdd_long_image.normalize_image(src)

    assert result["width"] == 800
    assert result["height"] == 1200
    assert any("非 2:3" in issue for issue in result["issues"])
    with Image.open(result["path"]) as img:
        assert img.size == (800, 1200)


def test_check_image_flags_non_2_3(tmp_path: Path) -> None:
    path = tmp_path / "short-long.png"
    _make_img(path, (800, 800), (200, 200, 200))
    result = pdd_long_image.check_image(path)
    assert result["status"] == "WARN"
    assert any("非 2:3" in issue for issue in result["issues"])


def test_check_image_passes_standard_long_image(tmp_path: Path) -> None:
    path = tmp_path / "short-long.png"
    _make_img(path, (800, 1200), (200, 200, 200))
    result = pdd_long_image.check_image(path)
    assert result["status"] == "PASS"
    assert result["issues"] == []


def test_check_image_fails_low_resolution(tmp_path: Path) -> None:
    path = tmp_path / "short-long.png"
    _make_img(path, (300, 450), (200, 200, 200))
    result = pdd_long_image.check_image(path)
    assert result["status"] == "FAIL"


def test_resolve_forge_cmd_picks_python_with_httpx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdd_long_image, "_python_candidates", lambda: ["/usr/bin/python3"])
    monkeypatch.setattr(pdd_long_image, "_has_httpx", lambda python: True)
    assert pdd_long_image.resolve_forge_cmd(None) == ["/usr/bin/python3"]


def test_resolve_forge_cmd_falls_back_to_uv_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdd_long_image, "_python_candidates", lambda: ["/usr/bin/python3"])
    monkeypatch.setattr(pdd_long_image, "_has_httpx", lambda _: False)
    monkeypatch.setattr(
        pdd_long_image.shutil, "which", lambda name: "/opt/homebrew/bin/uv" if name == "uv" else None
    )
    assert pdd_long_image.resolve_forge_cmd(None) == ["/opt/homebrew/bin/uv", "run"]


def test_resolve_forge_cmd_errors_when_nothing_usable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdd_long_image, "_python_candidates", lambda: ["/usr/bin/python3"])
    monkeypatch.setattr(pdd_long_image, "_has_httpx", lambda python: False)
    monkeypatch.setattr(pdd_long_image.shutil, "which", lambda _: None)
    with pytest.raises(pdd_long_image.LongImageError):
        pdd_long_image.resolve_forge_cmd(None)


def test_resolve_forge_cmd_honours_explicit() -> None:
    assert pdd_long_image.resolve_forge_cmd("python3 -u") == ["python3", "-u"]
