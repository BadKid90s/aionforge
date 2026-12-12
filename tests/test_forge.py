from __future__ import annotations

import asyncio
import base64
import importlib.util
import json
import sys
from pathlib import Path

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "skills" / "aionforge" / "scripts" / "forge.py"
ASSET_FACTORY = REPO_ROOT / "skills" / "aionforge" / "assets" / "factory"
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2dIAAAAASUVORK5CYII="
)


def _load_forge():
    spec = importlib.util.spec_from_file_location("forge_script", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["forge_script"] = module
    spec.loader.exec_module(module)
    return module


def test_discover_catalog_reads_builtin_styles() -> None:
    forge = _load_forge()
    result = forge.discover_catalog(ASSET_FACTORY)
    styles = {item["id"]: item for item in result["styles"]}
    assert set(styles) >= {"short", "long"}
    assert "pdd_profile" not in styles["short"]
    assert {c["color"] for c in styles["short"]["colors"]} == {"白", "黑", "白灰", "浅灰"}
    assert {c["color"] for c in styles["long"]["colors"]} == {
        "白",
        "黑",
        "白灰",
        "浅灰",
        "深灰",
        "藏青",
    }
    for style in styles.values():
        for entry in style["colors"]:
            assert Path(entry["front"]).is_file()
            assert Path(entry["back"]).is_file()


def test_discover_catalog_exposes_fabric_print_area_and_dark_colors() -> None:
    forge = _load_forge()
    result = forge.discover_catalog(ASSET_FACTORY)
    styles = {item["id"]: item for item in result["styles"]}

    short = styles["short"]
    assert short["fabric"]
    assert "front" in short["print_area"]
    assert "黑" in short["dark_colors"]
    short_dark = {c["color"]: c["is_dark"] for c in short["colors"]}
    assert short_dark["黑"] is True
    assert short_dark["白"] is False

    long_style = styles["long"]
    long_dark = {c["color"]: c["is_dark"] for c in long_style["colors"]}
    assert long_dark["深灰"] is True
    assert long_dark["藏青"] is True
    assert long_dark["浅灰"] is False


def test_discover_catalog_auto_discovers_new_style_without_catalog_json(tmp_path: Path) -> None:
    forge = _load_forge()
    hoodie = tmp_path / "hoodie" / "黑"
    hoodie.mkdir(parents=True)
    (hoodie / "front.png").write_bytes(TINY_PNG)

    result = forge.discover_catalog(tmp_path)
    assert len(result["styles"]) == 1
    style = result["styles"][0]
    assert style["id"] == "hoodie"
    assert style["colors"][0]["color"] == "黑"
    assert style["colors"][0]["back"] is None


def test_load_image_config_env_priority_and_custom_provider(tmp_path: Path) -> None:
    forge = _load_forge()
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "OPENAI_API_KEY=from-dotenv\nAIONFORGE_IMAGE_MODEL=gpt-image-1\n",
        encoding="utf-8",
    )
    cfg = forge.load_image_config(env={}, dotenv_path=dotenv)
    assert cfg.provider == "openai"
    assert cfg.api_key == "from-dotenv"
    assert cfg.model == "gpt-image-1"
    assert cfg.api == "edits_multipart"

    cfg_override = forge.load_image_config(
        env={"GEMINI_API_KEY": "gem-key"},
        dotenv_path=dotenv,
    )
    assert cfg_override.provider == "gemini"
    assert cfg_override.api == "gemini_generate_content"

    cfg_custom = forge.load_image_config(
        env={
            "AIONFORGE_API_KEY": "custom-key",
            "AIONFORGE_API_BASE": "https://relay.example.com/v1",
            "AIONFORGE_IMAGE_MODEL": "my-model",
        },
        dotenv_path=tmp_path / "missing.env",
    )
    assert cfg_custom.provider == "custom"
    assert cfg_custom.api_base == "https://relay.example.com/v1"


def test_multipart_adapter_uses_image_array_and_backs_up_existing_output(tmp_path: Path) -> None:
    forge = _load_forge()
    ref1 = tmp_path / "base.png"
    ref2 = tmp_path / "print.png"
    ref1.write_bytes(TINY_PNG)
    ref2.write_bytes(TINY_PNG)
    out = tmp_path / "bg_white" / "short-白.png"
    out.parent.mkdir(parents=True)
    out.write_bytes(b"old-image")
    backup_dir = tmp_path / ".tmp"

    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = request.read()
        return httpx.Response(
            200,
            json={"data": [{"b64_json": base64.b64encode(TINY_PNG).decode("ascii")}]},
        )

    client = httpx.AsyncClient(
        base_url="https://api.openai.com/v1",
        transport=httpx.MockTransport(handler),
    )
    adapter = forge.MultipartEditsImageAdapter(client, model="gpt-image-1")
    backup = forge.backup_if_exists(out, backup_dir)
    assert backup is not None and backup.read_bytes() == b"old-image"

    asyncio.run(adapter.edit("keep cut", [ref1, ref2], out, aspect="1:1"))
    asyncio.run(adapter.aclose())
    assert out.read_bytes() == TINY_PNG
    assert b'name="image[]"' in captured["body"]


def test_gemini_adapter_passes_aspect_ratio_and_retries_on_429(tmp_path: Path) -> None:
    forge = _load_forge()
    ref = tmp_path / "hero.png"
    ref.write_bytes(TINY_PNG)
    out = tmp_path / "long.png"
    calls = {"count": 0, "payload": None}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        calls["payload"] = json.loads(request.content.decode("utf-8"))
        if calls["count"] == 1:
            return httpx.Response(429, text="rate limited")
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "image/png",
                                        "data": base64.b64encode(TINY_PNG).decode("ascii"),
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
        )

    client = httpx.AsyncClient(
        base_url="https://generativelanguage.googleapis.com/v1beta",
        transport=httpx.MockTransport(handler),
    )
    inner = forge.GeminiImageAdapter(client, model="gemini-3-pro-image")
    retrying = forge.RetryingImageAdapter(inner, label="gemini/test", retries=2, backoff=0.0)
    asyncio.run(retrying.edit("make 2:3", [ref], out, aspect="2:3"))
    asyncio.run(retrying.aclose())

    assert calls["count"] == 2
    assert out.read_bytes() == TINY_PNG
    assert calls["payload"]["generationConfig"]["imageConfig"]["aspectRatio"] == "2:3"


def test_load_image_config_routes_api_and_builds_adapter(tmp_path: Path) -> None:
    forge = _load_forge()
    missing = tmp_path / "missing.env"

    cfg_grok = forge.load_image_config(env={"XAI_API_KEY": "k"}, dotenv_path=missing)
    assert cfg_grok.provider == "grok"
    assert cfg_grok.api == "edits_json"

    cfg_dashscope = forge.load_image_config(
        env={"DASHSCOPE_API_KEY": "k"}, dotenv_path=missing
    )
    assert cfg_dashscope.provider == "dashscope"
    assert cfg_dashscope.api == "dashscope_async"

    for cfg in (cfg_grok, cfg_dashscope):
        adapter = forge.build_adapter(cfg)
        assert isinstance(adapter, forge.RetryingImageAdapter)
        asyncio.run(adapter.aclose())


def test_dashscope_adapter_submits_base_image_and_polls_until_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = _load_forge()
    ref = tmp_path / "base.png"
    ref.write_bytes(TINY_PNG)
    out = tmp_path / "out.png"
    polls = {"count": 0}
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith(
            "/services/aigc/image2image/image-synthesis"
        ):
            captured["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json={"output": {"task_id": "task-1"}})
        if request.method == "GET" and path.endswith("/tasks/task-1"):
            polls["count"] += 1
            if polls["count"] == 1:
                return httpx.Response(200, json={"output": {"task_status": "RUNNING"}})
            return httpx.Response(
                200,
                json={
                    "output": {
                        "task_status": "SUCCEEDED",
                        "results": [{"url": "https://img.example/x.png"}],
                    }
                },
            )
        if str(request.url) == "https://img.example/x.png":
            captured["image_headers"] = dict(request.headers)
            return httpx.Response(200, content=TINY_PNG)
        return httpx.Response(404, text=f"unexpected: {request.method} {request.url}")

    client = httpx.AsyncClient(
        base_url="https://dashscope.aliyuncs.com/api/v1",
        headers={"Authorization": "Bearer k"},
        timeout=42.0,
        transport=httpx.MockTransport(handler),
    )

    def fake_download_client(timeout: httpx.Timeout) -> httpx.AsyncClient:
        captured["download_timeout"] = timeout
        return httpx.AsyncClient(timeout=timeout, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(forge, "_new_download_client", fake_download_client)

    adapter = forge.DashScopeImageAdapter(client, model="wanx2.1-imageedit")
    asyncio.run(adapter.edit("make white bg", [ref], out, aspect="1:1"))
    asyncio.run(adapter.aclose())

    assert polls["count"] == 2
    assert out.read_bytes() == TINY_PNG
    body = captured["body"]
    assert isinstance(body, dict)
    base_image_url = body["input"]["base_image_url"]
    assert str(base_image_url).startswith("data:image/png;base64,")
    # 结果图用匿名客户端下载：不带供应商 Authorization，且沿用配置的超时。
    image_headers = captured["image_headers"]
    assert isinstance(image_headers, dict)
    assert "authorization" not in image_headers
    assert captured["download_timeout"] == client.timeout


def test_plan_model_shots_supports_count_rotation_and_explicit_shots() -> None:
    forge = _load_forge()
    rotated = forge.plan_model_shots(["白", "黑"], 3, [])
    assert [c for c, _ in rotated] == ["白", "黑", "白"]
    assert [p for _, p in rotated] == list(forge.POSE_PRESETS[:3])

    explicit = forge.plan_model_shots(["白"], 9, ["黑:全身街拍", "白"])
    assert explicit == [("黑", "全身街拍"), ("白", forge.POSE_PRESETS[1])]

    with pytest.raises(forge.ConfigError):
        forge.plan_model_shots(["白"], 0, [])


def test_kit_plan_edit_then_run_white_and_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    forge = _load_forge()
    front = tmp_path / "print.png"
    back = tmp_path / "back.png"
    model = tmp_path / "model.png"
    for p in (front, back, model):
        p.write_bytes(TINY_PNG)

    calls: list[tuple[str, list[str], str, str | None]] = []

    async def fake_edit(cfg, prompt, refs, output, *, aspect=None, backup_dir=None):
        calls.append((prompt, [Path(r).name for r in refs], str(output), aspect))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(TINY_PNG)
        return {}

    monkeypatch.setattr(forge, "edit_image", fake_edit)
    monkeypatch.setattr(forge, "load_image_config", lambda *a, **k: None)
    root = tmp_path / "output"

    code = forge.main(
        [
            "kit", "plan", "--stage", "white",
            "--slug", "demo", "--out-root", str(root),
            "--style", "short", "--colors", "白,黑",
            "--front", str(front), "--back", str(back), "--model-ref", str(model),
        ]
    )
    assert code == 0
    assert calls == []
    meta = json.loads((root / "demo" / "meta.json").read_text(encoding="utf-8"))
    assert meta["colors"] == ["白", "黑"] and meta["hero_color"] == "白"
    assert meta["print_placement"] == "both" and meta["has_back_print"] is True

    white_plan_path = root / "demo" / "plan.white.json"
    white_plan = json.loads(white_plan_path.read_text(encoding="utf-8"))
    assert len(white_plan["jobs"]) == 4
    assert white_plan["jobs"][0]["status"] == "pending"

    white_plan["jobs"][0]["prompt"] = "AGENT_REFINED_PROMPT"
    white_plan_path.write_text(json.dumps(white_plan, ensure_ascii=False, indent=2), encoding="utf-8")

    capsys.readouterr()
    code = forge.main(["kit", "run", "--plan", str(white_plan_path)])
    assert code == 0
    assert any(p == "AGENT_REFINED_PROMPT" for p, _, _, _ in calls)
    outs = sorted(Path(o).name for _, _, o, _ in calls)
    assert outs == ["short-白-back.png", "short-白.png", "short-黑-back.png", "short-黑.png"]
    updated_plan = json.loads(white_plan_path.read_text(encoding="utf-8"))
    assert all(j["status"] == "done" for j in updated_plan["jobs"])

    calls.clear()
    target_id = updated_plan["jobs"][0]["id"]
    code = forge.main(["kit", "run", "--plan", str(white_plan_path), "--only", target_id, "--extra", "加强袖口"])
    assert code == 0
    assert len(calls) == 1
    assert calls[0][0].endswith("加强袖口")

    calls.clear()
    code = forge.main(
        [
            "kit", "plan", "--stage", "model",
            "--slug", "demo", "--out-root", str(root),
            "--count", "3", "--colors", "白,黑",
        ]
    )
    assert code == 0
    model_plan_path = root / "demo" / "plan.model.json"
    model_plan = json.loads(model_plan_path.read_text(encoding="utf-8"))
    assert sorted(Path(j["out"]).name for j in model_plan["jobs"]) == [
        "short-白-hero-1.png",
        "short-白-hero-2.png",
        "short-黑-hero.png",
    ]
    capsys.readouterr()
    code = forge.main(["kit", "run", "--plan", str(model_plan_path)])
    assert code == 0
    assert len(calls) == 3
    for prompt, refs, _, aspect in calls:
        assert refs[-1] == "model.png" and len(refs) == 3
        assert aspect == "1:1"
        assert "模特参考图" in prompt
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_kit_run_honors_per_job_aspect_and_skips_done_without_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = _load_forge()
    ref = tmp_path / "ref.png"
    ref.write_bytes(TINY_PNG)
    seen: list[tuple[str, str | None]] = []

    async def fake_edit(cfg, prompt, refs, output, *, aspect=None, backup_dir=None):
        seen.append((Path(output).name, aspect))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(TINY_PNG)
        return {}

    monkeypatch.setattr(forge, "edit_image", fake_edit)
    monkeypatch.setattr(forge, "load_image_config", lambda *a, **k: None)

    plan_path = tmp_path / "plan.long.json"
    plan_path.write_text(
        json.dumps(
            {
                "version": 1,
                "stage": "long",
                "slug": "demo",
                "workdir": str(tmp_path),
                "jobs": [
                    {
                        "id": "done-job",
                        "kind": "long",
                        "aspect": "2:3",
                        "refs": [str(ref)],
                        "out": str(tmp_path / "skip.png"),
                        "prompt": "skip",
                        "status": "done",
                    },
                    {
                        "id": "long-short-白",
                        "kind": "long",
                        "aspect": "2:3",
                        "refs": [str(ref)],
                        "out": str(tmp_path / "short-long.png"),
                        "prompt": "pdd long",
                        "status": "pending",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    code = forge.main(["kit", "run", "--plan", str(plan_path)])
    assert code == 0
    assert seen == [("short-long.png", "2:3")]


def test_kit_plan_model_requires_white_images_unless_allow_missing(tmp_path: Path) -> None:
    forge = _load_forge()
    workdir = tmp_path / "demo"
    workdir.mkdir()
    (workdir / "meta.json").write_text(
        json.dumps({"style": "short", "colors": ["白"], "hero_color": "白"}), encoding="utf-8"
    )
    assert forge.main(["kit", "plan", "--stage", "model", "--slug", "demo", "--out-root", str(tmp_path)]) == 2
    assert (
        forge.main(
            ["kit", "plan", "--stage", "model", "--slug", "demo", "--out-root", str(tmp_path), "--allow-missing"]
        )
        == 0
    )


def test_discover_models_reads_builtin_profiles_and_optional_image(tmp_path: Path) -> None:
    forge = _load_forge()
    result = forge.discover_models()
    models = result["models"]
    assert len(models) >= 6
    required_keys = {"id", "name", "age", "height_cm", "weight_kg", "face", "hair", "personality", "prompt_desc"}
    for m in models:
        assert required_keys <= set(m)
        assert 18 <= m["age"] <= 28

    # 验证每位模特独立子目录与可选锁脸参考图自动发现
    custom_dir = tmp_path / "models" / "su-tang"
    custom_dir.mkdir(parents=True)
    (custom_dir / "profile.json").write_text(
        json.dumps({"id": "su-tang", "name": "苏糖", "age": 19, "prompt_desc": "19岁少女"}),
        encoding="utf-8",
    )
    (custom_dir / "ref.png").write_bytes(TINY_PNG)
    discovered = forge.discover_models(tmp_path / "models", model_id="su-tang")["models"][0]
    assert discovered["image"] == str((custom_dir / "ref.png").resolve())


def test_kit_plan_model_injects_builtin_model_persona(tmp_path: Path) -> None:
    forge = _load_forge()
    workdir = tmp_path / "demo"
    (workdir / "bg_white").mkdir(parents=True)
    (workdir / "bg_white" / "short-白.png").write_bytes(TINY_PNG)
    (workdir / "meta.json").write_text(
        json.dumps({"style": "short", "colors": ["白"], "hero_color": "白"}), encoding="utf-8"
    )
    code = forge.main(
        [
            "kit", "plan", "--stage", "model",
            "--slug", "demo", "--out-root", str(tmp_path),
            "--count", "2", "--model", "lin-qing",
        ]
    )
    assert code == 0
    plan = json.loads((workdir / "plan.model.json").read_text(encoding="utf-8"))
    assert len(plan["jobs"]) == 2
    for job in plan["jobs"]:
        assert job["model_id"] == "lin-qing"
        assert "168cm" in job["prompt"]
        assert "黑长直" in job["prompt"]


def test_merge_env_reads_user_config_between_cwd_and_skill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = _load_forge()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    user_env = tmp_path / "user.env"
    skill_dir = tmp_path / "skill"
    skill_dir.mkdir()

    (cwd / ".env").write_text("XAI_API_KEY=from-cwd\n", encoding="utf-8")
    user_env.write_text(
        "XAI_API_KEY=from-user\nOPENAI_API_KEY=from-user\n", encoding="utf-8"
    )
    (skill_dir / ".env").write_text(
        "OPENAI_API_KEY=from-skill\nGEMINI_API_KEY=from-skill\n", encoding="utf-8"
    )

    monkeypatch.chdir(cwd)
    monkeypatch.setattr(forge, "USER_ENV_PATH", user_env)
    monkeypatch.setattr(forge, "SKILL_DIR", skill_dir)

    merged = forge.merge_env({"PROC_ONLY": "1"})
    assert merged["XAI_API_KEY"] == "from-cwd"
    assert merged["OPENAI_API_KEY"] == "from-user"
    assert merged["GEMINI_API_KEY"] == "from-skill"


def test_skills_follow_spec_without_pyproject() -> None:
    skills_dir = REPO_ROOT / "skills"
    skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
    assert [p.name for p in skill_dirs] == ["aionforge", "pdd-helper"]

    for skill in skill_dirs:
        skill_md = skill / "SKILL.md"
        assert skill_md.is_file()
        lines = skill_md.read_text(encoding="utf-8").splitlines()
        assert len(lines) < 500, f"{skill.name}/SKILL.md 超过 500 行"
        assert lines[0].strip() == "---"
        frontmatter = "\n".join(lines[1 : lines.index("---", 1)])
        assert f"name: {skill.name}" in frontmatter
        assert "description:" in frontmatter
        assert not (skill / "scripts" / "pyproject.toml").exists()

        symlink = REPO_ROOT / ".agents" / "skills" / skill.name
        assert symlink.is_symlink()
        assert symlink.resolve() == skill.resolve()

        for py_file in (skill / "scripts").glob("*.py"):
            head = "\n".join(py_file.read_text(encoding="utf-8").splitlines()[:6])
            assert "# /// script" in head, f"{py_file.name} 缺少 PEP 723 文件头"
