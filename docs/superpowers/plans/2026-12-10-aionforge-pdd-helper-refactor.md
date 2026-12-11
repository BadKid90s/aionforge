# AionForge & pdd-helper 极简架构重构 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将仓库从 7 个拆分 Skill + 重型本地图像包彻底重构为遵循 Skill 规范、无 `pyproject.toml` 的双 Skill 体系：`aionforge`（内置工厂实拍底图 + 四步闭环 + PEP 723 纯 AI 重绘脚本）与 `pdd-helper`（内置通用详情图 + 详情图策略 + PEP 723 合规裁剪与 CDP 全量上架脚本）。

**Architecture:** 彻底删除旧的 5 个 `aionforge-*` 子 Skill 与 `skills/aionforge/scripts/aionforge/` Python 包；两个保留 Skill 均采用官方三层结构（`SKILL.md` + `assets/` + `references/` + `scripts/`）及 PEP 723 自包含脚本，通过 `output/<slug>/meta.json` 和约定子目录（`bg_white/`、`main/`、`auxiliary/`）零耦合交接。

**Tech Stack:** Python 3.11+、`uv`（PEP 723 内联依赖）、`httpx`、`pillow`、`websockets`、`pytest`、`ruff`。

**Spec:** `docs/superpowers/specs/2026-12-10-aionforge-pdd-helper-refactor-design.md`

## Global Constraints

- 严格保留且只保留 2 个 Skill：`skills/aionforge` 与 `skills/pdd-helper`（对应 `.agents/skills/aionforge` 与 `.agents/skills/pdd-helper` 软链）。
- 两个 Skill 均严格遵循 Skill 规范（`SKILL.md` 含合法 YAML frontmatter 且正文 `< 500` 行、`scripts/` 下全部为 PEP 723 自包含脚本），**不得包含 `pyproject.toml`**。
- `skills/aionforge` 必须严格保留 **「思考 → 事实锁定 → 生成 → 检查」** 四步闭环，支持**印花图**与**参考图/旧图**双输入模式，全链路纯 AI 多图重绘，不生成详情图。
- `skills/aionforge` 仅内置工厂实拍底图（`short` 4 色正反面、`long` 6 色正反面，支持目录自动发现），不内置固定模特；仓库根目录 `素材/` 保持原样不删除。
- `skills/pdd-helper` 内置通用详情图目录 `assets/detail/`（`common/` + 可选 `short/`、`long/`），支持 `both` / `common` / `main` 三种详情图策略，且 `pdd_cdp_publish.py` 必须真实上传 `03_detail/` 详情图。
- 所有脚本通过 `uv run --with ruff ruff check skills/aionforge/scripts skills/pdd-helper/scripts` 零报错，通过 `uv run --with pytest --with httpx --with pillow --with websockets python -m pytest skills/aionforge/scripts/tests skills/pdd-helper/scripts/tests` 全部通过。
- 本计划执行期间**仅在用户明确要求时才执行 `git commit` / `git push`**；每个任务末尾的验证命令必须真实执行并确认通过。

---

### Task 1: 清理旧 Skill 与旧 Python 包、重命名 `pdd-helper` 并内置工厂实拍素材

**Files:**
- Delete: `skills/aionforge-print/`, `skills/aionforge-product/`, `skills/aionforge-main/`, `skills/aionforge-detail/`, `skills/aionforge-auxiliary/`
- Delete: `.agents/skills/aionforge-print`, `.agents/skills/aionforge-product`, `.agents/skills/aionforge-main`, `.agents/skills/aionforge-detail`, `.agents/skills/aionforge-auxiliary`, `.agents/skills/pdd-help`
- Move: `skills/pdd-help/` → `skills/pdd-helper/`
- Create: `.agents/skills/pdd-helper` (symlink `../../skills/pdd-helper`)
- Delete: `skills/aionforge/scripts/pyproject.toml`, `skills/aionforge/scripts/uv.lock` (if present), `skills/aionforge/scripts/aionforge/`, `skills/aionforge/scripts/tests/`, `skills/aionforge/references/`, `skills/aionforge/agents/`, `skills/aionforge/evals/`
- Create: `skills/aionforge/assets/factory/short/catalog.json` & `白|黑|白灰|浅灰/{front,back}.png`
- Create: `skills/aionforge/assets/factory/long/catalog.json` & `白|黑|白灰|浅灰|深灰|藏青/{front,back}.png`

**Interfaces:**
- Produces:
  - `skills/aionforge/assets/factory/<style>/catalog.json` schema:
    ```json
    {
      "id": "short",
      "name": "短袖T恤",
      "pdd_profile": "短袖",
      "cut": "圆领宽松常规短袖平口下摆纯棉T恤"
    }
    ```
  - `skills/aionforge/assets/factory/<style>/<color>/front.png` 与 `back.png`
  - `skills/pdd-helper/` 目录与 `.agents/skills/pdd-helper` 软链

- [ ] **Step 1: 删除 5 个旧子 Skill 目录及对应 `.agents/skills/` 软链，重命名 `pdd-help` → `pdd-helper`**

Run:
```bash
rm -rf skills/aionforge-print skills/aionforge-product skills/aionforge-main skills/aionforge-detail skills/aionforge-auxiliary
rm -f .agents/skills/aionforge-print .agents/skills/aionforge-product .agents/skills/aionforge-main .agents/skills/aionforge-detail .agents/skills/aionforge-auxiliary .agents/skills/pdd-help
git mv skills/pdd-help skills/pdd-helper
ln -s ../../skills/pdd-helper .agents/skills/pdd-helper
```
Expected: `skills/` 下仅剩 `aionforge` 和 `pdd-helper`；`.agents/skills/` 下仅剩 `aionforge` 和 `pdd-helper`。

- [ ] **Step 2: 清理旧 `skills/aionforge` 重型包、旧参考文档、旧 agents/evals**

Run:
```bash
rm -rf skills/aionforge/scripts/aionforge skills/aionforge/scripts/tests skills/aionforge/scripts/pyproject.toml skills/aionforge/scripts/uv.lock skills/aionforge/scripts/.venv
rm -rf skills/aionforge/references skills/aionforge/agents skills/aionforge/evals
mkdir -p skills/aionforge/scripts/tests skills/aionforge/references skills/aionforge/assets/factory/short skills/aionforge/assets/factory/long
```
Expected: `skills/aionforge/scripts/` 无 `pyproject.toml` 且无旧 `aionforge/` 包目录。

- [ ] **Step 3: 复制工厂实拍素材到 `skills/aionforge/assets/factory/` 并统一命名为 `front.png` / `back.png`**

Run:
```bash
for color in 白 黑 白灰 浅灰; do
  mkdir -p "skills/aionforge/assets/factory/short/$color"
  cp "素材/短袖T恤/$color/正面.png" "skills/aionforge/assets/factory/short/$color/front.png"
  cp "素材/短袖T恤/$color/背面.png" "skills/aionforge/assets/factory/short/$color/back.png"
done

for color in 白 黑 白灰 浅灰 深灰 藏青; do
  mkdir -p "skills/aionforge/assets/factory/long/$color"
  cp "素材/长袖T恤平口/$color/正面.png" "skills/aionforge/assets/factory/long/$color/front.png"
  cp "素材/长袖T恤平口/$color/背面.png" "skills/aionforge/assets/factory/long/$color/back.png"
done
```
Expected: `short/` 有 8 张 PNG，`long/` 有 12 张 PNG，根目录 `素材/` 完好无损。

- [ ] **Step 4: 写入两个内置款式的 `catalog.json`**

Create `skills/aionforge/assets/factory/short/catalog.json`:
```json
{
  "id": "short",
  "name": "短袖T恤",
  "pdd_profile": "短袖",
  "cut": "圆领宽松常规短袖纯棉T恤，平口下摆，自然垂坠"
}
```

Create `skills/aionforge/assets/factory/long/catalog.json`:
```json
{
  "id": "long",
  "name": "长袖T恤平口",
  "pdd_profile": "长袖",
  "cut": "圆领宽松中长款长袖纯棉T恤，平口袖口非螺纹收口，自然垂坠"
}
```

- [ ] **Step 5: 验证目录与软链结构**

Run:
```bash
ls -la skills/ .agents/skills/ && find skills/aionforge/assets/factory -type f | sort
```
Expected: 20 张工厂实拍 PNG + 2 个 `catalog.json` 全部就位，`.agents/skills/pdd-helper -> ../../skills/pdd-helper` 解析有效。

---

### Task 2: 实现自包含 PEP 723 脚本 `skills/aionforge/scripts/forge.py` 及单元测试

**Files:**
- Create: `skills/aionforge/scripts/tests/test_forge.py`
- Create: `skills/aionforge/scripts/forge.py`

**Interfaces:**
- Consumes: `skills/aionforge/assets/factory/<style>/catalog.json` 与 `<color>/{front,back}.png`
- Produces:
  - CLI `uv run skills/aionforge/scripts/forge.py doctor` → JSON `{provider, model, api, api_base, key_configured, available_providers}`
  - CLI `uv run skills/aionforge/scripts/forge.py catalog [--style <id>] [--factory-dir <path>]` → JSON `{factory_dir, styles: [{id, name, pdd_profile, cut, colors: [{color, front, back}]}]}`
  - CLI `uv run skills/aionforge/scripts/forge.py edit --ref <path> [--ref <path> ...] --prompt <text> --out <path> [--aspect 1:1|2:3] [--backup-dir <dir>]` → JSON `{output, backup, provider, model, refs}`
  - Python functions in `forge.py`: `discover_catalog(factory_dir, style=None)`, `load_image_config(env=None, dotenv_path=None)`, `build_adapter(cfg)`, `edit_image(cfg, prompt, refs, output, aspect=None, backup_dir=None)`

- [ ] **Step 1: 编写失败的单元测试 `skills/aionforge/scripts/tests/test_forge.py`**

Create `skills/aionforge/scripts/tests/test_forge.py`:
```python
from __future__ import annotations

import asyncio
import base64
import importlib.util
import json
import sys
from pathlib import Path

import httpx
import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "forge.py"
ASSET_FACTORY = Path(__file__).resolve().parents[2] / "assets" / "factory"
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
    assert styles["short"]["pdd_profile"] == "短袖"
    assert {c["color"] for c in styles["short"]["colors"]} == {"白", "黑", "白灰", "浅灰"}
    assert styles["long"]["pdd_profile"] == "长袖"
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
```

- [ ] **Step 2: 运行测试确认失败**

Run:
```bash
uv run --with pytest --with httpx python -m pytest skills/aionforge/scripts/tests/test_forge.py -v
```
Expected: FAIL（`forge.py` 尚不存在）。

- [ ] **Step 3: 编写自包含 PEP 723 脚本 `skills/aionforge/scripts/forge.py`**

Create `skills/aionforge/scripts/forge.py`:
```python
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "httpx>=0.27",
# ]
# ///
"""AionForge 极简原子出图脚本：内置工厂素材扫描 + 多供应商图片模型编辑。"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import mimetypes
import os
import shutil
import sys
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import httpx

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_FACTORY_DIR = SKILL_DIR / "assets" / "factory"

CUSTOM = "custom"
BUILTIN_PROVIDERS = (
    "grok",
    "openai",
    "gemini",
    "dashscope",
    "ark",
    "hunyuan",
    "qianfan",
)
_PROVIDER_API_BASE = {
    "grok": "https://api.x.ai/v1",
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "dashscope": "https://dashscope.aliyuncs.com/api/v1",
    "ark": "https://ark.cn-beijing.volces.com/api/v3",
    "hunyuan": "https://api.hunyuan.cloud.tencent.com/v1",
    "qianfan": "https://qianfan.baidubce.com/v2",
}
PROVIDER_KEY_ENV = {
    "grok": "XAI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "dashscope": "DASHSCOPE_API_KEY",
    "ark": "ARK_API_KEY",
    "hunyuan": "HUNYUAN_API_KEY",
    "qianfan": "QIANFAN_API_KEY",
    CUSTOM: "AIONFORGE_API_KEY",
}
PROVIDER_BASE_ENV = {
    "grok": "XAI_BASE_URL",
    "openai": "OPENAI_BASE_URL",
    "gemini": "GOOGLE_GEMINI_BASE_URL",
    "dashscope": "DASHSCOPE_BASE_URL",
    "ark": "ARK_BASE_URL",
    "hunyuan": "HUNYUAN_BASE_URL",
    "qianfan": "QIANFAN_BASE_URL",
}
_DEFAULT_MODEL = {
    "grok": "grok-imagine-image-2.0",
    "openai": "gpt-image-2.5-sunburst",
    "gemini": "gemini-3-pro-image",
    "dashscope": "wanx2.1-imageedit",
    "ark": "seedream-4.0",
    "hunyuan": "hy-image-v3",
    "qianfan": "ernie-image",
}
_DEFAULT_API = {
    "grok": "edits_json",
    "openai": "edits_multipart",
    "gemini": "gemini_generate_content",
    "dashscope": "dashscope_async",
    "ark": "edits_multipart",
    "hunyuan": "edits_multipart",
    "qianfan": "edits_multipart",
    CUSTOM: "edits_multipart",
}
_ASPECT_TO_OPENAI_SIZE = {
    "1:1": "1024x1024",
    "2:3": "1024x1536",
    "3:2": "1536x1024",
}
_RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 529}
_MAX_WAIT = 30.0
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_T = TypeVar("_T")


class ConfigError(RuntimeError):
    """环境变量或素材配置不完整。"""


@dataclass(frozen=True)
class ImageConfig:
    provider: str
    model: str
    api_base: str
    api_key: str
    api: str = "edits_multipart"
    timeout: float = 120.0
    retries: int = 2
    backoff: float = 2.0


def _get(env: Mapping[str, str], name: str) -> str:
    return (env.get(name) or "").strip()


def _number(env: Mapping[str, str], name: str, default: float, *, minimum: float = 0.0) -> float:
    raw = _get(env, name)
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name}={raw} 不是数字") from exc
    if value < minimum:
        raise ConfigError(f"{name}={raw} 不能小于 {minimum:g}")
    return value


def _integer(env: Mapping[str, str], name: str, default: int, *, minimum: int = 0) -> int:
    raw = _get(env, name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name}={raw} 不是整数") from exc
    if value < minimum:
        raise ConfigError(f"{name}={raw} 不能小于 {minimum}")
    return value


def read_dotenv(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    result: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key:
            result[key] = value
    return result


def merge_env(
    environ: Mapping[str, str] | None = None, dotenv_path: Path | None = None
) -> dict[str, str]:
    merged = dict(os.environ if environ is None else environ)
    paths = [dotenv_path] if dotenv_path else [Path.cwd() / ".env", SKILL_DIR / ".env"]
    for path in paths:
        for key, value in read_dotenv(path).items():
            merged.setdefault(key, value)
    return merged


def available_providers(env: Mapping[str, str]) -> list[str]:
    found = [p for p in BUILTIN_PROVIDERS if _get(env, PROVIDER_KEY_ENV[p])]
    if _get(env, PROVIDER_KEY_ENV[CUSTOM]) and _get(env, "AIONFORGE_API_BASE"):
        found.append(CUSTOM)
    return found


def load_image_config(
    env: Mapping[str, str] | None = None, dotenv_path: Path | None = None
) -> ImageConfig:
    environ = merge_env(env, dotenv_path)
    providers = available_providers(environ)
    provider = providers[0] if providers else BUILTIN_PROVIDERS[0]

    if provider == CUSTOM:
        api_base = _get(environ, "AIONFORGE_API_BASE")
        if not api_base:
            raise ConfigError("custom 供应商需要 AIONFORGE_API_BASE")
    else:
        api_base = _get(environ, PROVIDER_BASE_ENV.get(provider, "")) or _PROVIDER_API_BASE[provider]

    model = _get(environ, "AIONFORGE_IMAGE_MODEL") or _DEFAULT_MODEL.get(provider, "")
    if not model:
        raise ConfigError(f"供应商 {provider} 没有内置默认模型，请设置 AIONFORGE_IMAGE_MODEL")

    return ImageConfig(
        provider=provider,
        model=model,
        api_base=api_base,
        api_key=_get(environ, PROVIDER_KEY_ENV[provider]),
        api=_DEFAULT_API[provider],
        timeout=_number(environ, "AIONFORGE_HTTP_TIMEOUT", 120.0, minimum=1.0),
        retries=_integer(environ, "AIONFORGE_HTTP_RETRIES", 2, minimum=0),
        backoff=_number(environ, "AIONFORGE_HTTP_BACKOFF", 2.0, minimum=0.0),
    )


def auth_headers(provider: str, api_key: str) -> dict[str, str]:
    if provider == "gemini":
        return {"x-goog-api-key": api_key}
    return {"Authorization": f"Bearer {api_key}"}


def _find_side_image(color_dir: Path, names: tuple[str, ...]) -> str | None:
    for stem in names:
        for ext in _IMAGE_EXTS:
            candidate = color_dir / f"{stem}{ext}"
            if candidate.is_file():
                return str(candidate.resolve())
    return None


def discover_catalog(
    factory_dir: Path = DEFAULT_FACTORY_DIR, style: str | None = None
) -> dict[str, Any]:
    if not factory_dir.is_dir():
        raise ConfigError(f"内置工厂素材目录不存在: {factory_dir}")
    styles: list[dict[str, Any]] = []
    for style_dir in sorted(p for p in factory_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if style and style_dir.name != style:
            continue
        meta_path = style_dir / "catalog.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        colors: list[dict[str, Any]] = []
        for color_dir in sorted(
            p for p in style_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
        ):
            front = _find_side_image(color_dir, ("front", "正面"))
            back = _find_side_image(color_dir, ("back", "背面"))
            if front or back:
                colors.append({"color": color_dir.name, "front": front, "back": back})
        if colors:
            styles.append(
                {
                    "id": str(meta.get("id") or style_dir.name),
                    "name": str(meta.get("name") or style_dir.name),
                    "pdd_profile": str(meta.get("pdd_profile") or ("长袖" if "long" in style_dir.name else "短袖")),
                    "cut": str(meta.get("cut") or ""),
                    "colors": colors,
                }
            )
    if style and not styles:
        raise ConfigError(f"未在 {factory_dir} 中找到款式: {style}")
    return {"factory_dir": str(factory_dir.resolve()), "styles": styles}


def backup_if_exists(output: Path, backup_dir: Path | None) -> Path | None:
    if not output.is_file() or backup_dir is None:
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = backup_dir / f"{output.stem}.{stamp}{output.suffix}"
    counter = 1
    while dest.exists():
        dest = backup_dir / f"{output.stem}.{stamp}-{counter}{output.suffix}"
        counter += 1
    shutil.copy2(output, dest)
    return dest


def _data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


async def _save_image_data(
    client: httpx.AsyncClient, payload: dict[str, Any], output: Path
) -> Path:
    rows = payload.get("data") or []
    if not rows:
        raise RuntimeError("图片接口没有返回 data")
    item = rows[0]
    output.parent.mkdir(parents=True, exist_ok=True)
    if item.get("b64_json"):
        output.write_bytes(base64.b64decode(item["b64_json"]))
        return output
    url = item.get("url")
    if not url:
        raise RuntimeError("图片接口没有 b64_json 或 url")
    download = await client.get(url)
    download.raise_for_status()
    output.write_bytes(download.content)
    return output


class JsonEditsImageAdapter:
    def __init__(self, client: httpx.AsyncClient, model: str) -> None:
        self._client = client
        self._model = model

    async def edit(
        self, prompt: str, images: Sequence[Path], output: Path, *, aspect: str | None = None
    ) -> Path:
        refs = [{"url": _data_url(path), "type": "image_url"} for path in images]
        body: dict[str, Any] = {
            "model": self._model,
            "prompt": prompt,
            "image": refs[0] if len(refs) == 1 else refs,
        }
        if aspect:
            body["aspect_ratio"] = aspect
        response = await self._client.post("/images/edits", json=body)
        response.raise_for_status()
        return await _save_image_data(self._client, response.json(), output)

    async def aclose(self) -> None:
        await self._client.aclose()


class MultipartEditsImageAdapter:
    def __init__(self, client: httpx.AsyncClient, model: str) -> None:
        self._client = client
        self._model = model

    async def edit(
        self, prompt: str, images: Sequence[Path], output: Path, *, aspect: str | None = None
    ) -> Path:
        field = "image" if len(images) == 1 else "image[]"
        files = []
        for path in images:
            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            files.append((field, (path.name, path.read_bytes(), mime)))
        data: dict[str, str] = {"model": self._model, "prompt": prompt}
        if aspect and aspect in _ASPECT_TO_OPENAI_SIZE:
            data["size"] = _ASPECT_TO_OPENAI_SIZE[aspect]
        response = await self._client.post("/images/edits", data=data, files=files)
        response.raise_for_status()
        return await _save_image_data(self._client, response.json(), output)

    async def aclose(self) -> None:
        await self._client.aclose()


class DashScopeImageAdapter:
    def __init__(self, client: httpx.AsyncClient, model: str) -> None:
        self._client = client
        self._model = model

    async def edit(
        self, prompt: str, images: Sequence[Path], output: Path, *, aspect: str | None = None
    ) -> Path:
        if not images:
            raise RuntimeError("DashScope 出图需要至少一张参考图")
        submit = await self._client.post(
            "/services/aigc/image2image/image-synthesis",
            headers={"X-DashScope-Async": "enable"},
            json={
                "model": self._model,
                "input": {"prompt": prompt, "base_image_url": _data_url(images[0])},
                "parameters": {"n": 1},
            },
        )
        submit.raise_for_status()
        task_id = submit.json()["output"]["task_id"]
        while True:
            poll = await self._client.get(f"/tasks/{task_id}")
            poll.raise_for_status()
            result = poll.json()["output"]
            status = result["task_status"]
            if status == "SUCCEEDED":
                url = result["results"][0]["url"]
                break
            if status not in ("RUNNING", "PENDING"):
                raise RuntimeError(f"DashScope 任务失败: {status}")
            await asyncio.sleep(2)
        download = await self._client.get(url)
        download.raise_for_status()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(download.content)
        return output

    async def aclose(self) -> None:
        await self._client.aclose()


class GeminiImageAdapter:
    def __init__(self, client: httpx.AsyncClient, model: str) -> None:
        self._client = client
        self._model = model

    async def edit(
        self, prompt: str, images: Sequence[Path], output: Path, *, aspect: str | None = None
    ) -> Path:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for path in images:
            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            parts.append(
                {
                    "inline_data": {
                        "mime_type": mime,
                        "data": base64.b64encode(path.read_bytes()).decode("ascii"),
                    }
                }
            )
        gen_cfg: dict[str, Any] = {"responseModalities": ["TEXT", "IMAGE"]}
        if aspect:
            gen_cfg["imageConfig"] = {"aspectRatio": aspect}
        response = await self._client.post(
            f"/models/{self._model}:generateContent",
            json={"contents": [{"role": "user", "parts": parts}], "generationConfig": gen_cfg},
        )
        response.raise_for_status()
        encoded = _inline_image_b64(response.json())
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(base64.b64decode(encoded))
        return output

    async def aclose(self) -> None:
        await self._client.aclose()


def _inline_image_b64(payload: dict[str, Any]) -> str:
    for candidate in payload.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            blob = part.get("inlineData") or part.get("inline_data") or {}
            if blob.get("data"):
                return str(blob["data"])
    raise RuntimeError("Gemini 没有返回图片")


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _RETRY_STATUS
    return isinstance(exc, (httpx.TransportError, ConnectionError, TimeoutError))


class RetryingImageAdapter:
    def __init__(self, inner: Any, *, label: str, retries: int = 2, backoff: float = 2.0) -> None:
        self._inner = inner
        self._label = label
        self._retries = max(0, int(retries))
        self._backoff = max(0.0, float(backoff))

    async def edit(
        self, prompt: str, images: Sequence[Path], output: Path, *, aspect: str | None = None
    ) -> Path:
        return await self._run(
            lambda: self._inner.edit(prompt, images, output, aspect=aspect),
            images=images,
        )

    async def aclose(self) -> None:
        await self._inner.aclose()

    async def _run(self, call: Callable[[], Awaitable[_T]], *, images: Sequence[Path]) -> _T:
        attempts = self._retries + 1
        for attempt in range(1, attempts + 1):
            try:
                return await call()
            except Exception as exc:  # noqa: BLE001
                if not _retryable(exc) or attempt >= attempts:
                    detail = (
                        f"HTTP {exc.response.status_code} {exc.response.text[:300]}"
                        if isinstance(exc, httpx.HTTPStatusError)
                        else f"{type(exc).__name__}: {exc}"
                    )
                    raise RuntimeError(
                        f"图片接口 edit 失败: {self._label} (attempt {attempt}/{attempts}, "
                        f"refs={[p.name for p in images]}): {detail}"
                    ) from exc
                wait = min(self._backoff * (2 ** (attempt - 1)), _MAX_WAIT)
                if wait:
                    await asyncio.sleep(wait)
        raise AssertionError("unreachable")


def build_adapter(cfg: ImageConfig) -> RetryingImageAdapter:
    if not cfg.api_key:
        raise ConfigError(f"未配置 {cfg.provider} 的 API Key：请设置 {PROVIDER_KEY_ENV[cfg.provider]}")
    client = httpx.AsyncClient(
        base_url=cfg.api_base.rstrip("/"),
        headers=auth_headers(cfg.provider, cfg.api_key),
        timeout=cfg.timeout,
    )
    if cfg.api == "edits_json":
        inner: Any = JsonEditsImageAdapter(client, cfg.model)
    elif cfg.api == "edits_multipart":
        inner = MultipartEditsImageAdapter(client, cfg.model)
    elif cfg.api == "dashscope_async":
        inner = DashScopeImageAdapter(client, cfg.model)
    elif cfg.api == "gemini_generate_content":
        inner = GeminiImageAdapter(client, cfg.model)
    else:
        raise ConfigError(f"未知图片协议: {cfg.api}")
    return RetryingImageAdapter(
        inner,
        label=f"{cfg.provider}/{cfg.model}",
        retries=cfg.retries,
        backoff=cfg.backoff,
    )


async def edit_image(
    cfg: ImageConfig,
    prompt: str,
    refs: Sequence[Path],
    output: Path,
    *,
    aspect: str | None = None,
    backup_dir: Path | None = None,
) -> dict[str, Any]:
    missing = [str(p) for p in refs if not p.is_file()]
    if missing:
        raise ConfigError(f"参考图不存在: {', '.join(missing)}")
    backup = backup_if_exists(output, backup_dir)
    adapter = build_adapter(cfg)
    try:
        saved = await adapter.edit(prompt, refs, output, aspect=aspect)
    finally:
        await adapter.aclose()
    return {
        "output": str(saved.resolve()),
        "backup": str(backup.resolve()) if backup else None,
        "provider": cfg.provider,
        "model": cfg.model,
        "refs": [str(p.resolve()) for p in refs],
    }


def _cmd_doctor(_: argparse.Namespace) -> int:
    env = merge_env()
    cfg = load_image_config(env)
    payload = {
        "provider": cfg.provider,
        "model": cfg.model,
        "api": cfg.api,
        "api_base": cfg.api_base,
        "key_configured": bool(cfg.api_key),
        "available_providers": available_providers(env),
        "factory_dir": str(DEFAULT_FACTORY_DIR.resolve()),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if cfg.api_key else 1


def _cmd_catalog(args: argparse.Namespace) -> int:
    data = discover_catalog(Path(args.factory_dir), style=args.style)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def _cmd_edit(args: argparse.Namespace) -> int:
    cfg = load_image_config()
    out = Path(args.out)
    backup_dir = Path(args.backup_dir) if args.backup_dir else out.parent.parent / ".tmp"
    refs = [Path(r) for r in args.ref]
    result = asyncio.run(
        edit_image(
            cfg,
            prompt=args.prompt,
            refs=refs,
            output=out,
            aspect=args.aspect,
            backup_dir=backup_dir,
        )
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AionForge 极简原子出图工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="检查当前图片模型供应商配置")
    p_doc.set_defaults(func=_cmd_doctor)

    p_cat = sub.add_parser("catalog", help="列出内置工厂实拍底图款式与颜色")
    p_cat.add_argument("--style", default=None, help="按款式 ID 过滤（如 short / long）")
    p_cat.add_argument(
        "--factory-dir", default=str(DEFAULT_FACTORY_DIR), help="自定义工厂实拍素材目录"
    )
    p_cat.set_defaults(func=_cmd_catalog)

    p_edit = sub.add_parser("edit", help="调用图片模型执行多图参考编辑并落盘")
    p_edit.add_argument("--ref", action="append", required=True, help="参考图路径（可多次传入）")
    p_edit.add_argument("--prompt", required=True, help="生图提示词")
    p_edit.add_argument("--out", required=True, help="输出图片路径")
    p_edit.add_argument("--aspect", default=None, choices=["1:1", "2:3", "3:2"], help="目标画幅比例")
    p_edit.add_argument("--backup-dir", default=None, help="覆盖同名文件前的备份目录（默认 <out>/../.tmp）")
    p_edit.set_defaults(func=_cmd_edit)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ConfigError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: 运行单元测试并验证 `forge.py catalog` 实际可用**

Run:
```bash
uv run --with pytest --with httpx python -m pytest skills/aionforge/scripts/tests/test_forge.py -v
uv run skills/aionforge/scripts/forge.py catalog
```
Expected: 5 passed；`catalog` 输出 `short`（4 色）与 `long`（6 色）JSON。

---

### Task 3: 按 Skill 规范重写 `skills/aionforge/SKILL.md` 与 `skills/aionforge/references/prompts.md`

**Files:**
- Modify: `skills/aionforge/SKILL.md`
- Create: `skills/aionforge/references/prompts.md`

**Interfaces:**
- Consumes: `skills/aionforge/scripts/forge.py`（`doctor`、`catalog`、`edit`）与 `skills/aionforge/assets/factory/`
- Produces:
  - 交付目录契约：`output/<slug>/meta.json`、`output/<slug>/bg_white/<style>-<color>.png`（可选 `-back.png`）、`output/<slug>/main/<style>-<color>-hero.png`、`output/<slug>/auxiliary/<style>-long.png`
  - 交接契约：向 `/pdd-helper` 传递 `output/<slug>/`

- [ ] **Step 1: 编写精简高信噪比的 `skills/aionforge/references/prompts.md`**

Create `skills/aionforge/references/prompts.md` 包含三类图的 Prompt 结构与看图质检项：
- **白底实拍商品图 (`bg_white/`)**：模式 A（印花图 + 工厂底图）与模式 B（参考款图 + 工厂底图）的参考图角色说明、纯白底 `#FFFFFF`、100% 锁定工厂版型/袖口/领口/底色、印花深浅色自适应对比、禁止改衣或留背景杂物。
- **模特主图 (`main/`)**：以已过检的 `bg_white/` 为唯一衣服真相源（用户传模特图时追加锁脸），自然街拍/极简棚拍女模特（不内置固定模特），强制衣服版型/袖口/领口/印花位置与尺寸 100% 沿用 `bg_white/`，杜绝沿用模特原衣。
- **2:3 拼多多商品长图 (`auxiliary/<style>-long.png`)**：以主推色 `main/` 模特图 + 对应 `bg_white/` 为参考，2:3 竖版单人正面居中全身/七分身自然背景，无文字水印牛皮癣。
- **逐图质检清单**：清晰列出 `bg_white/`、`main/`、`auxiliary/` 各自必查红线。

- [ ] **Step 2: 按 Skill 规范重写 `skills/aionforge/SKILL.md`（< 200 行）**

Write `skills/aionforge/SKILL.md`:
- Frontmatter：`name: aionforge`；`description` 主动覆盖所有常见触发词（印花出图、参考图重绘翻新、结合工厂实拍底图生成短袖/长袖商品图、模特主图、拼多多长图、电商出图等），并明确排除仅修改代码或纯讨论场景。
- 正文严格按 **「思考 (Think) → 事实锁定 (Lock) → 生成 (Generate) → 检查 (Verify)」** 四步闭环组织，解释每一步为什么必要：
  - 为什么必须先 `catalog` 并锁定 `meta.json`（确保款式与 `pdd-helper` 属性母版对齐，防止中途跑版）。
  - 为什么必须先出 `bg_white/` 且看图通过后再出 `main/` 和 `auxiliary/`（让 `bg_white/` 成为全链路唯一衣服真相源，避免模特图改袖口/跑印花，同时直接复用为拼多多 SKU 图与 1:1 白底辅助图）。
  - 为什么不出详情图（详情页由 `/pdd-helper` 按通用详情图 / 主图复用策略一键拼装，大幅节省出图时间与成本）。
- 所有脚本调用均用 PEP 723 命令：`uv run skills/aionforge/scripts/forge.py ...`。
- 明确指向按需读取 `references/prompts.md`，末尾自然衔接 `/pdd-helper` 上架。

- [ ] **Step 3: 检查行数与引用有效性**

Run:
```bash
wc -l skills/aionforge/SKILL.md skills/aionforge/references/prompts.md
```
Expected: `SKILL.md` < 250 行（远低于 500 行上限）。

---

### Task 4: 为 `skills/pdd-helper` 增加内置通用详情图、`meta.json` 对接与 3 种详情图策略

**Files:**
- Create: `skills/pdd-helper/assets/detail/common/.gitkeep`
- Create: `skills/pdd-helper/assets/detail/short/.gitkeep`
- Create: `skills/pdd-helper/assets/detail/long/.gitkeep`
- Create: `skills/pdd-helper/assets/detail/README.md`
- Modify: `skills/pdd-helper/references/default-config.json`
- Modify: `skills/pdd-helper/scripts/pdd_prepare.py`
- Modify: `skills/pdd-helper/scripts/tests/test_pdd_prepare.py`

**Interfaces:**
- Consumes: `output/<slug>/meta.json`（兼容回退 `.forge/products/*/facts.json`）、`skills/pdd-helper/assets/detail/{common,short,long}/`
- Produces:
  - `pdd_prepare.py` 函数：`_load_workspace_facts(target)`（优先读 `meta.json`）、`_collect_common_detail_images(common_detail_dir, profile)`、`_resolve_detail_sources(categories, detail_mode, common_detail_dir, profile)`
  - `pdd_prepare.py prepare` 新增选项：`--detail-mode {both,common,main}`、`--common-detail-dir <path>`
  - `pdd_listing.json` 新增字段：`"detail_mode": "both" | "common" | "main"`

- [ ] **Step 1: 创建内置通用详情图目录与说明文档，更新 `default-config.json`**

Run:
```bash
mkdir -p skills/pdd-helper/assets/detail/common skills/pdd-helper/assets/detail/short skills/pdd-helper/assets/detail/long
touch skills/pdd-helper/assets/detail/common/.gitkeep skills/pdd-helper/assets/detail/short/.gitkeep skills/pdd-helper/assets/detail/long/.gitkeep
```
Create `skills/pdd-helper/assets/detail/README.md` 说明：
- `common/`：全款式共用的通用详情图（如面料实拍、工艺细节、洗护说明、品质保障），按文件名字母序（建议 `01_*.png`、`02_*.png`）自动读取。
- `short/`：可选，仅短袖款式追加的通用详情图（如短袖尺码表）。
- `long/`：可选，仅长袖款式追加的通用详情图（如长袖尺码表）。
- 若上述目录暂未放图，`pdd_prepare.py` 会自动使用生成的 `main/` 主图填充详情图，不会报错或留空。

Update `skills/pdd-helper/references/default-config.json` 顶部新增 `"detail_mode": "both"`。

- [ ] **Step 2: 在 `skills/pdd-helper/scripts/tests/test_pdd_prepare.py` 中新增失败测试**

在 `skills/pdd-helper/scripts/tests/test_pdd_prepare.py` 末尾追加以下测试用例：
```python
def test_prepare_reads_meta_json_and_reuses_bg_white(tmp_path: Path) -> None:
    ws = tmp_path / "wild-soul"
    _make_img(ws / "bg_white" / "short-白.png", (1000, 1000), (255, 255, 255))
    _make_img(ws / "main" / "short-白-hero.png", (1000, 1000), (200, 180, 170))
    _make_img(ws / "auxiliary" / "short-long.png", (800, 1200), (190, 190, 190))
    (ws / "meta.json").write_text(
        json.dumps(
            {
                "slug": "wild-soul",
                "product_name": "短袖T恤",
                "style": "short",
                "pdd_profile": "短袖",
                "has_back_print": False,
                "print_keywords": ["美式复古", "字母印花"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    common_dir = tmp_path / "detail_assets"
    _make_img(common_dir / "common" / "01_fabric.png", (900, 1200), (230, 230, 230))
    _make_img(common_dir / "short" / "02_size.png", (900, 1000), (240, 240, 240))

    rc = mod.main(
        [
            "prepare",
            str(ws),
            "--detail-mode",
            "both",
            "--common-detail-dir",
            str(common_dir),
        ]
    )
    assert rc == 0
    listing = json.loads((ws / "pdd_ready" / "pdd_listing.json").read_text(encoding="utf-8"))
    assert listing["profile"] == "短袖"
    assert listing["detail_mode"] == "both"
    assert len(listing["detail_images"]) == 3  # 1 main + 1 common + 1 short
    assert Path(listing["white_bg_image"]).is_file()
    assert Path(listing["long_image"]).is_file()
    assert listing["sku_colors"][0]["color"] == "白"


def test_prepare_detail_modes_common_main_and_empty_fallback(tmp_path: Path) -> None:
    ws = tmp_path / "sunflower"
    _make_img(ws / "bg_white" / "long-黑.png", (1000, 1000), (255, 255, 255))
    _make_img(ws / "main" / "long-黑-hero.png", (1000, 1000), (120, 120, 120))
    (ws / "meta.json").write_text(
        json.dumps({"product_name": "长袖T恤平口", "pdd_profile": "长袖"}, ensure_ascii=False),
        encoding="utf-8",
    )

    common_dir = tmp_path / "detail_assets"
    _make_img(common_dir / "common" / "01_fabric.png", (900, 1200), (230, 230, 230))

    # mode=common -> only common detail images
    assert (
        mod.main(
            [
                "prepare",
                str(ws),
                "--out",
                str(tmp_path / "out_common"),
                "--detail-mode",
                "common",
                "--common-detail-dir",
                str(common_dir),
            ]
        )
        == 0
    )
    listing_common = json.loads(
        (tmp_path / "out_common" / "pdd_listing.json").read_text(encoding="utf-8")
    )
    assert len(listing_common["detail_images"]) == 1
    assert "01_fabric" in listing_common["detail_images"][0]

    # mode=main -> only main images uploaded to detail
    assert (
        mod.main(
            [
                "prepare",
                str(ws),
                "--out",
                str(tmp_path / "out_main"),
                "--detail-mode",
                "main",
                "--common-detail-dir",
                str(common_dir),
            ]
        )
        == 0
    )
    listing_main = json.loads(
        (tmp_path / "out_main" / "pdd_listing.json").read_text(encoding="utf-8")
    )
    assert len(listing_main["detail_images"]) == 1
    assert "long-黑-hero" in listing_main["detail_images"][0]

    # mode=common with empty common_dir -> falls back to main images
    empty_dir = tmp_path / "empty_assets"
    (empty_dir / "common").mkdir(parents=True)
    assert (
        mod.main(
            [
                "prepare",
                str(ws),
                "--out",
                str(tmp_path / "out_fallback"),
                "--detail-mode",
                "common",
                "--common-detail-dir",
                str(empty_dir),
            ]
        )
        == 0
    )
    listing_fb = json.loads(
        (tmp_path / "out_fallback" / "pdd_listing.json").read_text(encoding="utf-8")
    )
    assert len(listing_fb["detail_images"]) == 1
    assert "long-黑-hero" in listing_fb["detail_images"][0]
```

- [ ] **Step 3: 运行测试确认新用例失败**

Run:
```bash
uv run --with pytest --with pillow python -m pytest skills/pdd-helper/scripts/tests/test_pdd_prepare.py -v
```
Expected: 新增的 2 个测试 FAIL（`--detail-mode` 尚未支持）。

- [ ] **Step 4: 更新 `skills/pdd-helper/scripts/pdd_prepare.py`**

在 `skills/pdd-helper/scripts/pdd_prepare.py` 中做以下精准修改：
1. 新增常量 `DEFAULT_DETAIL_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "detail"`、`DETAIL_MODES = ("both", "common", "main")`。
2. 更新 `_load_workspace_facts(target)`：优先读取 `target / "meta.json"` 并兼容映射字段（`product_name`、`pdd_profile`、`slug`、`has_back_print`、`print_keywords`），不存在时回退读取 `.forge/products/*/facts.json`。
3. 更新 `_normalize_profile_name`、`_has_back_print`、`_extract_print_descriptor` 以识别 `meta.json` 中的 `pdd_profile`、`has_back_print`、`print_keywords`。
4. 新增 `_load_default_detail_mode(config_path)`，读取 `default-config.json` 的 `"detail_mode"`（默认 `"both"`）。
5. 新增 `_collect_common_detail_images(common_detail_dir: Path, profile: str) -> list[Path]`：依次收集 `common/` 与款式子目录（`短袖 -> short`，`长袖 -> long`）的排序图片列表。
6. 新增 `_resolve_detail_sources(categories, detail_mode, common_detail_dir, profile) -> tuple[list[Path], str]`：
   - 保留工作区自身 `detail/`（若有）；
   - `main`：追加 `categories["main"]`；
   - `common`：追加通用详情图；若通用图和工作区 `detail/` 均为空，打印警告并回退追加 `categories["main"]`；
   - `both`：追加 `categories["main"]` 再追加通用详情图（按解析路径去重）。
7. 在 `cmd_prepare` 中解析 `resolved_profile` 与 `detail_mode`，用 `_resolve_detail_sources` 的结果生成 `03_detail/`，并在 `pdd_listing.json` 写入 `"detail_mode": detail_mode`。
8. 在 `p_prep`（`prepare` 子命令 parser）新增 `--detail-mode`（`choices=DETAIL_MODES, default=None`）与 `--common-detail-dir`（`default=None`）。

- [ ] **Step 5: 运行全部 `test_pdd_prepare.py` 测试确认通过**

Run:
```bash
uv run --with pytest --with pillow python -m pytest skills/pdd-helper/scripts/tests/test_pdd_prepare.py -v
```
Expected: 全部测试 PASS。

---

### Task 5: 补齐 `skills/pdd-helper/scripts/pdd_cdp_publish.py` 的详情图 CDP 上传能力

**Files:**
- Modify: `skills/pdd-helper/scripts/tests/test_pdd_cdp_publish.py`
- Modify: `skills/pdd-helper/scripts/pdd_cdp_publish.py`

**Interfaces:**
- Consumes: `listing["detail_images"]`（来自 `pdd_listing.json`）
- Produces: `async def _upload_detail_images(cdp: CDPClient, detail_images: list[str]) -> dict[str, int]`（返回 `{"uploaded": N, "total": M}`）

- [ ] **Step 1: 在 `skills/pdd-helper/scripts/tests/test_pdd_cdp_publish.py` 新增失败测试**

在 `skills/pdd-helper/scripts/tests/test_pdd_cdp_publish.py` 末尾追加：
```python
def test_upload_detail_images_filters_and_caps_to_20(tmp_path: Path) -> None:
    files = []
    for i in range(25):
        p = tmp_path / f"d_{i:02d}.png"
        p.write_bytes(b"fake")
        files.append(str(p))
    files.append(str(tmp_path / "missing.png"))

    calls: list[tuple[str, dict[str, object]]] = []

    class FakeCDP:
        async def eval_js(self, expr: str):
            calls.append(("eval_js", {"expr": expr}))
            return True

        async def call(self, method: str, params: dict[str, object] | None = None):
            calls.append((method, params or {}))
            if method == "DOM.getDocument":
                return {"root": {"nodeId": 1}}
            if method == "DOM.querySelector":
                return {"nodeId": 42}
            return {}

    res = asyncio.run(mod._upload_detail_images(FakeCDP(), files))
    assert res["total"] == 20
    assert res["uploaded"] == 20
    set_calls = [p for m, p in calls if m == "DOM.setFileInputFiles"]
    assert len(set_calls) == 1
    assert set_calls[0]["nodeId"] == 42
    assert len(set_calls[0]["files"]) == 20
```

- [ ] **Step 2: 运行测试确认失败**

Run:
```bash
uv run --with pytest --with websockets python -m pytest skills/pdd-helper/scripts/tests/test_pdd_cdp_publish.py -v
```
Expected: FAIL（`_upload_detail_images` 尚不存在）。

- [ ] **Step 3: 在 `skills/pdd-helper/scripts/pdd_cdp_publish.py` 实现 `_upload_detail_images` 并接入主发布流**

在 `_upload_auxiliary_images` 后新增：
```python
async def _upload_detail_images(cdp: CDPClient, detail_images: list[str]) -> dict[str, int]:
    """在商品信息页定位商品详情区，批量上传本地详情图（拼多多上限 20 张）。"""
    valid_files = [
        str(Path(p).resolve()) for p in detail_images if p and Path(p).is_file()
    ][:20]
    if not valid_files:
        return {"uploaded": 0, "total": 0}

    marked = await cdp.eval_js(
        """(() => {
            document.querySelectorAll('input[data-pdd-detail-upload]')
                .forEach(el => el.removeAttribute('data-pdd-detail-upload'));
            const needles = ['商品详情', '图文详情', '详情图'];
            const groups = Array.from(document.querySelectorAll('.mui-form-group, section, div'))
                .filter(el => {
                    const txt = el.innerText || '';
                    return needles.some(n => txt.includes(n)) && el.querySelector('input[type="file"]');
                });
            // 选择最内层（DOM 文本最短）的匹配区块，避免误中整个表单的第一个 file input
            groups.sort((a, b) => (a.innerText || '').length - (b.innerText || '').length);
            for (const group of groups) {
                const inputs = Array.from(group.querySelectorAll('input[type="file"]'));
                const target = inputs.find(el => el.multiple) || inputs[0];
                if (target) {
                    group.scrollIntoView({ block: 'center' });
                    target.setAttribute('data-pdd-detail-upload', '1');
                    return true;
                }
            }
            return false;
        })()"""
    )
    uploaded = 0
    if marked:
        doc = await cdp.call("DOM.getDocument", {"depth": -1})
        root_id = doc["root"]["nodeId"]
        qres = await cdp.call(
            "DOM.querySelector",
            {"nodeId": root_id, "selector": 'input[data-pdd-detail-upload="1"]'},
        )
        node_id = qres.get("nodeId", 0)
        if node_id:
            await cdp.call(
                "DOM.setFileInputFiles",
                {"nodeId": node_id, "files": valid_files},
            )
            uploaded = len(valid_files)
            await asyncio.sleep(min(8.0, 1.5 + 0.35 * uploaded))
        await cdp.eval_js(
            "document.querySelectorAll('input[data-pdd-detail-upload]')"
            ".forEach(el => el.removeAttribute('data-pdd-detail-upload'))"
        )
    return {"uploaded": uploaded, "total": len(valid_files)}
```

并在 `publish_via_cdp` 主流程的「# 8. 选择邮费模板」之后、「保存草稿或正式上架」之前接入：
```python
        # 9. 上传商品详情图（主图 / 内置通用详情图 / 两者合并）
        detail_imgs = listing.get("detail_images")
        if isinstance(detail_imgs, list) and detail_imgs:
            detail_res = await _upload_detail_images(cdp, [str(p) for p in detail_imgs])
            print(
                f"商品详情图上传: {detail_res['uploaded']}/{detail_res['total']} 张"
            )
```

- [ ] **Step 4: 运行全部 `test_pdd_cdp_publish.py` 测试确认通过**

Run:
```bash
uv run --with pytest --with websockets python -m pytest skills/pdd-helper/scripts/tests/test_pdd_cdp_publish.py -v
```
Expected: 全部测试 PASS。

---

### Task 6: 按 Skill 规范重写 `skills/pdd-helper/SKILL.md`、同步仓库元信息/钩子与 Skill 规范测试

**Files:**
- Modify: `skills/pdd-helper/SKILL.md`
- Modify: `skills/pdd-helper/references/pdd-mms-flow.md`
- Modify: `plugin.json`, `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `gemini-extension.json`, `GEMINI.md`, `README.md`
- Modify: `scripts/pre-commit` (and `.git/hooks/pre-commit`)
- Modify: `skills/aionforge/scripts/tests/test_forge.py` (append Skill 规范校验测试)

**Interfaces:**
- Produces: 完整的 Skill 规范合规性测试（检查 2 个 Skill 的 frontmatter、`<500` 行上限、PEP 723 文件头、无 `pyproject.toml`、`.agents/skills/` 软链正确、无旧子 Skill 残留引用）。

- [ ] **Step 1: 重写 `skills/pdd-helper/SKILL.md` 并更新 `references/pdd-mms-flow.md`**

Update `skills/pdd-helper/SKILL.md`:
- Frontmatter：`name: pdd-helper`；清晰主动的 `description`（覆盖拼多多上架、存草稿、生成拼多多高权重标题、上传通用详情图/主图到详情、`/pdd-helper` 等）。
- 彻底去掉旧的「阶段 5 `aionforge-auxiliary`」强耦合；若缺少 `auxiliary/*-long` 长图，温和提示可让 `aionforge` 补生成一张 `2:3` 长图或跳过。
- 明确说明内置通用详情图目录 `skills/pdd-helper/assets/detail/` 与 3 种详情图上传策略（`both` / `common` / `main`），在第四步「确认上架参数」中一起确认。
- 所有脚本调用均改为无 `--project` 的 PEP 723 命令：
  - `uv run skills/pdd-helper/scripts/pdd_prepare.py ...`
  - `uv run skills/pdd-helper/scripts/pdd_cdp_publish.py ...`
- 在 `references/pdd-mms-flow.md` 补充第 9 步「上传商品详情图（`03_detail/`）」。

- [ ] **Step 2: 同步仓库元信息文件与 pre-commit 钩子**

- 更新 `plugin.json`、`.claude-plugin/marketplace.json`、`.claude-plugin/plugin.json`、`.codex-plugin/plugin.json`、`.cursor-plugin/plugin.json`、`gemini-extension.json` 的描述为新的双 Skill 定位（内置工厂实拍纯 AI 重绘生图 + 拼多多自动上架）。
- 更新 `GEMINI.md` 仅引用 `@./skills/aionforge/SKILL.md` 与 `@./skills/pdd-helper/SKILL.md`，并将 ruff 命令改为 `uv run --with ruff ruff check skills/aionforge/scripts skills/pdd-helper/scripts`。
- 更新 `README.md` 反映极简重构后的 2 个 Skill 结构、PEP 723 运行方式、内置工厂素材与通用详情图用法。
- 更新 `scripts/pre-commit` 与 `.git/hooks/pre-commit`：
```bash
#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel)"
echo "[pre-commit] Running ruff check..."
uv run --with ruff ruff check "$REPO_ROOT/skills/aionforge/scripts" "$REPO_ROOT/skills/pdd-helper/scripts"
```

- [ ] **Step 3: 在 `skills/aionforge/scripts/tests/test_forge.py` 追加 Skill 规范合规性测试**

追加到 `skills/aionforge/scripts/tests/test_forge.py`：
```python
REPO_ROOT = Path(__file__).resolve().parents[4]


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
```

- [ ] **Step 4: 执行全量测试与 Ruff 规范检查**

Run:
```bash
uv run --with pytest --with httpx --with pillow --with websockets python -m pytest skills/aionforge/scripts/tests skills/pdd-helper/scripts/tests -v
uv run --with ruff ruff check skills/aionforge/scripts skills/pdd-helper/scripts
```
Expected: 所有测试 100% PASS，Ruff 检查 0 warnings / 0 errors。
