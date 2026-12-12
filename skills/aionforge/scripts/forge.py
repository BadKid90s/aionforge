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
DEFAULT_MODELS_DIR = SKILL_DIR / "assets" / "models"
USER_ENV_PATH = Path.home() / ".config" / "aionforge" / ".env"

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
    paths = (
        [dotenv_path]
        if dotenv_path
        else [Path.cwd() / ".env", USER_ENV_PATH, SKILL_DIR / ".env"]
    )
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
    # 显式传入的 env 中的供应商 Key 优先于 .env 文件中的 Key（env_priority）。
    explicit = available_providers(dict(env) if env else {})
    providers = explicit or available_providers(environ)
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
        meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ConfigError(f"无法解析 {meta_path}: {exc}") from exc
        dark_colors = [str(c) for c in (meta.get("dark_colors") or [])]
        dark_set = set(dark_colors)
        colors: list[dict[str, Any]] = []
        for color_dir in sorted(
            p for p in style_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
        ):
            front = _find_side_image(color_dir, ("front", "正面"))
            back = _find_side_image(color_dir, ("back", "背面"))
            if front or back:
                colors.append(
                    {
                        "color": color_dir.name,
                        "front": front,
                        "back": back,
                        "is_dark": color_dir.name in dark_set,
                    }
                )
        if colors:
            styles.append(
                {
                    "id": str(meta.get("id") or style_dir.name),
                    "name": str(meta.get("name") or style_dir.name),
                    "cut": str(meta.get("cut") or ""),
                    "fabric": str(meta.get("fabric") or ""),
                    "print_area": dict(meta.get("print_area") or {}),
                    "dark_colors": dark_colors,
                    "colors": colors,
                }
            )
    if style and not styles:
        raise ConfigError(f"未在 {factory_dir} 中找到款式: {style}")
    return {"factory_dir": str(factory_dir.resolve()), "styles": styles}


def _find_model_image(model_dir: Path, model_id: str) -> str | None:
    preferred = _find_side_image(model_dir, ("ref", "front", "portrait", model_id))
    if preferred:
        return preferred
    for candidate in sorted(model_dir.iterdir()):
        if candidate.is_file() and candidate.suffix.lower() in _IMAGE_EXTS:
            return str(candidate.resolve())
    return None


def discover_models(
    models_dir: Path = DEFAULT_MODELS_DIR, model_id: str | None = None
) -> dict[str, Any]:
    if not models_dir.is_dir():
        raise ConfigError(f"内置模特素材目录不存在: {models_dir}")
    entries: list[dict[str, Any]] = []
    all_ids: list[str] = []
    for model_dir in sorted(
        p for p in models_dir.iterdir() if p.is_dir() and not p.name.startswith(".")
    ):
        profile_path = model_dir / "profile.json"
        if not profile_path.is_file():
            continue
        try:
            raw = json.loads(profile_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"无法解析 {profile_path}: {exc}") from exc
        mid = str(raw.get("id") or model_dir.name).strip()
        all_ids.append(mid)
        if model_id and mid != model_id and model_dir.name != model_id:
            continue
        entry = dict(raw)
        entry["id"] = mid
        entry["dir"] = str(model_dir.resolve())
        entry["image"] = _find_model_image(model_dir, mid)
        entries.append(entry)
    if model_id and not entries:
        raise ConfigError(f"未找到内置模特「{model_id}」，可选：{'、'.join(all_ids)}")
    return {"models_dir": str(models_dir.resolve()), "models": entries}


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


def _new_download_client(timeout: httpx.Timeout) -> httpx.AsyncClient:
    """创建不带供应商鉴权头的独立客户端，用于下载接口返回的图片 URL。"""
    return httpx.AsyncClient(timeout=timeout)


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
    # 用独立的临时客户端下载，避免把带 Authorization 的供应商客户端指向任意返回域名；
    # 同时沿用供应商客户端的超时配置。
    async with _new_download_client(client.timeout) as downloader:
        download = await downloader.get(url)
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
        # 结果 URL 可能指向任意域名，用独立的匿名客户端下载，避免泄露供应商 Key。
        async with _new_download_client(self._client.timeout) as downloader:
            download = await downloader.get(url)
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
            except Exception as exc:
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


# ---------------------------------------------------------------------------
# kit：印花图 + 模特图 → 整套商品图（bg_white/ 白底图 + main/ 模特主图）
# ---------------------------------------------------------------------------

# 模特主图默认轮换的姿势/景别/场景，按顺序循环使用。
POSE_PRESETS = (
    "正面半身，极简纯色棚拍，双手自然下垂，完整展示胸前印花",
    "七分身，城市自然街拍，单手插兜，身体微侧 15 度",
    "全身，街头漫步抓拍，自然行走姿态",
    "侧身 45 度回眸，柔光棚拍，头颈自然随身体转向",
    "坐姿七分身，明亮咖啡店窗边，放松自然",
    "胸前近景特写，突出印花细节与面料质感",
)

_PLACEMENT_TEXT = {"front": "正面胸腹中央", "back": "背面大幅居中"}


def _style_entry(style: str, factory_dir: Path = DEFAULT_FACTORY_DIR) -> dict[str, Any]:
    return discover_catalog(factory_dir, style=style)["styles"][0]


def _model_entry(model_id: str, models_dir: Path = DEFAULT_MODELS_DIR) -> dict[str, Any]:
    return discover_models(models_dir, model_id=model_id)["models"][0]


def _color_entry(style: dict[str, Any], color: str) -> dict[str, Any]:
    for entry in style["colors"]:
        if entry["color"] == color:
            return entry
    names = "、".join(c["color"] for c in style["colors"])
    raise ConfigError(f"款式 {style['id']} 没有颜色「{color}」，可选：{names}")


def _split(raw: str | None) -> list[str]:
    return [part.strip() for part in (raw or "").replace("，", ",").split(",") if part.strip()]


def white_prompt(
    style: dict[str, Any],
    color: str,
    side: str,
    *,
    mode: str,
    has_print: bool,
    is_dark: bool = False,
) -> str:
    """白底商品图草稿 Prompt（对应 references/prompts.md 第 1 节）。"""
    fabric = f"，{style['fabric']}" if style.get("fabric") else ""
    garment = f"{style['cut'] or style['name']}{fabric}，{color}色"
    tail = (
        "纯白背景 #FFFFFF，无投影、无渐变、无衣架、无模特、无多余衣物与背景杂物；"
        f"电商白底商品图，衣服{'背面' if side == 'back' else '正面'}朝向镜头，居中铺满 1:1 画面。"
    )
    lock = (
        "100% 锁定第 1 张的衣服：长宽比例、肩线、领型、领口罗纹、袖长、袖口与下摆做工、面料垂坠感、底色，"
        "全部保持一致；严禁改衣型、改紧身、改短、改袖长、加口袋、换面料。"
    )
    if not has_print:
        return (
            f"第 1 张参考图是工厂实拍底图，它决定这件衣服的全部物理事实：{garment}。"
            f"这一面是素面，严禁添加任何印花、文字或 logo。{lock}{tail}"
        )
    where = (style.get("print_area") or {}).get(side) or _PLACEMENT_TEXT[side]
    if mode == "reference":
        source = (
            "第 2 张参考图只作为印花/风格参考：提取它的印花图案、文字、配色与图案布局，其余信息全部忽略；"
            "必须明确丢弃第 2 张原图的衣服版型、肩线、袖长、领型、面料、底色与背景，"
            f"整件衣服替换为第 1 张的工厂款式。印花按第 2 张的构图比例重新落到衣服的{where}。"
        )
    else:
        source = (
            "第 2 张参考图是印花素材，只取它的图案、文字、配色与构图比例，"
            f"把印花干净地印在{where}，位置与大小按第 2 张的构图还原。"
        )
    ink = (
        "当前为深色底，印花必须使用高对比浅色/白色墨层保证清晰可见；"
        if is_dark
        else "当前为浅色底，印花使用原色墨层，色彩饱满不发灰；"
    )
    return (
        f"第 1 张参考图是工厂实拍底图，它决定这件衣服的全部物理事实：{garment}。{source}{lock}{ink}"
        "图案与文字必须清晰、边缘锐利、无错字、无变形、无镜像、无重影，像真实丝网/直喷印在面料上，无贴纸感。"
        f"{tail}"
    )


def _model_persona_text(profile: dict[str, Any]) -> str:
    if profile.get("prompt_desc"):
        return str(profile["prompt_desc"]).strip()
    pieces = []
    if profile.get("age"):
        pieces.append(f"{profile['age']}岁年轻女模特")
    if profile.get("height_cm") and profile.get("weight_kg"):
        pieces.append(f"身高{profile['height_cm']}cm体重{profile['weight_kg']}kg")
    for key in ("face", "hair", "personality"):
        if profile.get(key):
            pieces.append(str(profile[key]))
    return "，".join(pieces)


def model_prompt(
    style: dict[str, Any],
    color: str,
    pose: str,
    *,
    has_back: bool,
    has_model: bool,
    model_profile: dict[str, Any] | None = None,
) -> str:
    """模特主图草稿 Prompt（对应 references/prompts.md 第 2 节）。"""
    garment = f"{style['name']}，{color}色，{style['cut'] or style['name']}"
    parts = [
        f"第 1 张参考图是已通过质检的白底商品图（正面），它是本图衣服的唯一真相源：{garment}。",
    ]
    idx = 2
    if has_back:
        parts.append(f"第 {idx} 张是同一件衣服的背面白底图，背面印花以它为准。")
        idx += 1
    if has_model:
        who = "参考模特"
    elif model_profile:
        who = f"一位{_model_persona_text(model_profile)}"
    else:
        who = "一位自然真实的年轻女模特"
    parts.append(f"让{who}穿上这件衣服，{pose}，1:1 方形，人物居中、画面铺满。")
    if has_model and model_profile:
        parts.append(f"模特外貌与气质参考：{_model_persona_text(model_profile)}。")
    parts.append(
        "衣服必须与白底商品图 100% 一致：版型、肩线、胸腰宽松量、衣长、袖长、领口罗纹、袖口与下摆做工、"
        "印花位置/尺寸/颜色/文字全部沿用；严禁沿用模特原衣，严禁改紧身、改短、改领型、改印花，严禁把商品图当贴纸贴上去。"
    )
    if has_model:
        parts.append(
            f"第 {idx} 张是模特参考图，只锁五官与气质：保留脸型、眼型、瞳色、双眼皮、肤色与发型，"
            "严禁沿用它的衣服、背景与姿势；姿势与光线自然，头颈随身体转向，不要证件照式硬贴正面脸。"
        )
    parts.append("皮肤质感真实，手指完整自然，无肢体畸变；背景干净不抢衣服；画面无任何文字、水印、贴纸与 logo。")
    return "".join(parts)


def plan_white_jobs(
    style: dict[str, Any],
    colors: Sequence[str],
    workdir: Path,
    *,
    front_print: Path | None,
    back_print: Path | None,
    mode: str,
) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for color in colors:
        entry = _color_entry(style, color)
        is_dark = bool(entry.get("is_dark"))
        sides = [("front", front_print, "")]
        if back_print:
            sides.append(("back", back_print, "-back"))
        for side, print_ref, suffix in sides:
            factory = entry.get(side)
            if not factory:
                raise ConfigError(f"{style['id']}/{color} 缺少工厂 {side} 底图")
            refs = [str(Path(factory).resolve())]
            if print_ref:
                refs.append(str(print_ref.resolve()))
            out = (workdir / "bg_white" / f"{style['id']}-{color}{suffix}.png").resolve()
            jobs.append(
                {
                    "id": f"white-{color}-{side}",
                    "kind": "bg_white",
                    "color": color,
                    "side": side,
                    "is_dark": is_dark,
                    "aspect": "1:1",
                    "refs": refs,
                    "out": str(out),
                    "prompt": white_prompt(
                        style, color, side, mode=mode, has_print=bool(print_ref), is_dark=is_dark
                    ),
                    "status": "pending",
                }
            )
    return jobs


def plan_model_shots(
    colors: Sequence[str], count: int, shots: Sequence[str]
) -> list[tuple[str, str]]:
    """返回 [(颜色, 姿势)]。显式 --shot「颜色[:姿势]」优先；否则 count 张轮换颜色与姿势预设。"""
    planned: list[tuple[str, str]] = []
    if shots:
        for i, raw in enumerate(shots):
            color, _, pose = raw.replace("：", ":").partition(":")
            if not color.strip():
                raise ConfigError(f"--shot 格式应为「颜色[:姿势]」: {raw}")
            planned.append((color.strip(), pose.strip() or POSE_PRESETS[i % len(POSE_PRESETS)]))
        return planned
    if count < 1:
        raise ConfigError("--count 至少为 1")
    if not colors:
        raise ConfigError("没有可用于模特图的颜色")
    for i in range(count):
        planned.append((colors[i % len(colors)], POSE_PRESETS[i % len(POSE_PRESETS)]))
    return planned


def plan_model_jobs(
    style: dict[str, Any],
    shots: Sequence[tuple[str, str]],
    workdir: Path,
    *,
    model_ref: Path | None,
    model_profile: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    per_color: dict[str, int] = {}
    for color, _ in shots:
        _color_entry(style, color)
        per_color[color] = per_color.get(color, 0) + 1
    seen: dict[str, int] = {}
    jobs: list[dict[str, Any]] = []
    for color, pose in shots:
        seen[color] = seen.get(color, 0) + 1
        name = f"{style['id']}-{color}-hero"
        if per_color[color] > 1:
            name += f"-{seen[color]}"
        front = (workdir / "bg_white" / f"{style['id']}-{color}.png").resolve()
        back = (workdir / "bg_white" / f"{style['id']}-{color}-back.png").resolve()
        refs = [str(front)]
        if back.is_file():
            refs.append(str(back))
        if model_ref:
            refs.append(str(model_ref.resolve()))
        out = (workdir / "main" / f"{name}.png").resolve()
        job: dict[str, Any] = {
            "id": f"model-{color}-{seen[color]}",
            "kind": "main",
            "color": color,
            "pose": pose,
            "aspect": "1:1",
            "refs": refs,
            "out": str(out),
            "prompt": model_prompt(
                style,
                color,
                pose,
                has_back=back.is_file(),
                has_model=model_ref is not None,
                model_profile=model_profile,
            ),
            "status": "pending",
        }
        if model_profile:
            job["model_id"] = model_profile["id"]
        jobs.append(job)
    return jobs


async def run_jobs(
    cfg: ImageConfig,
    jobs: Sequence[dict[str, Any]],
    *,
    backup_dir: Path,
    concurrency: int = 3,
    extra: str = "",
) -> list[dict[str, Any]]:
    """并发执行出图任务；单张失败不影响其他张，失败信息写进结果。"""
    sem = asyncio.Semaphore(max(1, concurrency))

    async def one(job: dict[str, Any]) -> dict[str, Any]:
        prompt = f"{job['prompt']}{extra}"
        aspect = str(job.get("aspect") or "1:1")
        refs = [Path(p) for p in job["refs"]]
        out = Path(job["out"])
        summary = {k: job[k] for k in ("id", "kind", "color", "side", "pose") if k in job}
        summary.update(aspect=aspect, out=str(out), refs=[str(p) for p in refs], prompt=prompt)
        async with sem:
            try:
                await edit_image(cfg, prompt, refs, out, aspect=aspect, backup_dir=backup_dir)
                summary.update(ok=True, status="done")
            except (ConfigError, RuntimeError) as exc:
                summary.update(ok=False, status="failed", error=str(exc))
        return summary

    return list(await asyncio.gather(*(one(job) for job in jobs)))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _cmd_kit_plan(args: argparse.Namespace) -> int:
    workdir = (Path(args.out_root) / args.slug).resolve()
    plan_path = Path(args.plan_out).resolve() if args.plan_out else workdir / f"plan.{args.stage}.json"

    if args.stage == "white":
        if not args.style:
            raise ConfigError("white 阶段必须指定 --style（如 short / long）")
        front = Path(args.front) if args.front else None
        back = Path(args.back) if args.back else None
        if not front and not back:
            raise ConfigError("至少提供 --front 或 --back 印花图之一")
        for ref in (front, back, Path(args.model_ref) if args.model_ref else None):
            if ref and not ref.is_file():
                raise ConfigError(f"参考图不存在: {ref}")
        colors = _split(args.colors)
        if not colors:
            raise ConfigError("请用 --colors 指定要出的颜色（如 白,黑）")
        style = _style_entry(args.style)
        if args.model:
            _model_entry(args.model)
        jobs = plan_white_jobs(style, colors, workdir, front_print=front, back_print=back, mode=args.mode)

        meta_path = workdir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
        hero = args.hero_color or meta.get("hero_color") or colors[0]
        meta.update(
            slug=args.slug,
            product_name=style["name"],
            style=style["id"],
            mode=args.mode,
            colors=list(dict.fromkeys([*(meta.get("colors") or []), *colors])),
            hero_color=hero,
            print_placement="both" if front and back else ("front" if front else "back"),
            has_back_print=bool(back),
            print_keywords=_split(args.keywords) or meta.get("print_keywords") or [],
            model_id=args.model or meta.get("model_id"),
            model_ref=str(Path(args.model_ref).resolve()) if args.model_ref else meta.get("model_ref"),
            print_refs={
                "front": str(front.resolve()) if front else None,
                "back": str(back.resolve()) if back else None,
            },
        )
        _write_json(meta_path, meta)
        plan = {
            "version": 1,
            "stage": "white",
            "slug": args.slug,
            "workdir": str(workdir),
            "style": style["id"],
            "jobs": jobs,
        }
    else:
        meta_path = workdir / "meta.json"
        if not meta_path.is_file():
            raise ConfigError(f"未找到 {meta_path}，请先运行 kit plan --stage white")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        style = _style_entry(args.style or meta["style"])
        colors = _split(args.colors) or [meta.get("hero_color") or meta["colors"][0]]
        shots = plan_model_shots(colors, args.count, args.shot or [])
        model_id = args.model or meta.get("model_id")
        model_profile = _model_entry(model_id) if model_id else None
        model_ref = args.model_ref or meta.get("model_ref") or (
            model_profile.get("image") if model_profile else None
        )
        model_path = Path(model_ref) if model_ref else None
        if model_path and not model_path.is_file():
            raise ConfigError(f"模特参考图不存在: {model_path}")
        jobs = plan_model_jobs(
            style, shots, workdir, model_ref=model_path, model_profile=model_profile
        )
        missing = sorted({j["refs"][0] for j in jobs if not Path(j["refs"][0]).is_file()})
        if missing and not args.allow_missing:
            raise ConfigError(
                f"缺少白底图，请先完成 white 阶段并通过质检（或加 --allow-missing）: {', '.join(missing)}"
            )
        plan = {
            "version": 1,
            "stage": "model",
            "slug": args.slug,
            "workdir": str(workdir),
            "style": style["id"],
            "jobs": jobs,
        }

    _write_json(plan_path, plan)
    print(json.dumps({"plan_path": str(plan_path), **plan}, ensure_ascii=False, indent=2))
    return 0


def _cmd_kit_run(args: argparse.Namespace) -> int:
    plan_path = Path(args.plan).resolve()
    if not plan_path.is_file():
        raise ConfigError(f"计划文件不存在: {plan_path}")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"无法解析计划文件 {plan_path}: {exc}") from exc

    all_jobs: list[dict[str, Any]] = list(plan.get("jobs") or [])
    only_ids = _split(args.only)
    if only_ids:
        by_id = {str(j.get("id")): j for j in all_jobs}
        unknown = [jid for jid in only_ids if jid not in by_id]
        if unknown:
            raise ConfigError(f"计划中不存在这些任务 ID: {', '.join(unknown)}")
        selected = [by_id[jid] for jid in only_ids]
    elif args.force:
        selected = all_jobs
    else:
        selected = [j for j in all_jobs if j.get("status") != "done"]

    if args.dry_run:
        print(
            json.dumps(
                {"dry_run": True, "plan": str(plan_path), "jobs": selected},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not selected:
        print(
            json.dumps(
                {"ok": True, "plan": str(plan_path), "results": [], "skipped_all": True},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    workdir = Path(plan["workdir"]) if plan.get("workdir") else plan_path.parent
    extra = f" {args.extra.strip()}" if args.extra else ""
    results = asyncio.run(
        run_jobs(
            load_image_config(),
            selected,
            backup_dir=workdir / ".tmp",
            concurrency=args.concurrency,
            extra=extra,
        )
    )
    by_id_result = {r.get("id"): r for r in results if r.get("id") is not None}
    for job in all_jobs:
        res = by_id_result.get(job.get("id"))
        if res is None:
            continue
        job["status"] = res["status"]
        if res["ok"]:
            job.pop("error", None)
        else:
            job["error"] = res.get("error", "")
    _write_json(plan_path, plan)

    failed = [r for r in results if not r["ok"]]
    print(
        json.dumps(
            {"ok": not failed, "plan": str(plan_path), "results": results},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 2 if failed else 0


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


def _cmd_models(args: argparse.Namespace) -> int:
    data = discover_models(Path(args.models_dir), model_id=args.id)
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

    p_models = sub.add_parser("models", help="列出内置女性模特档案与可选锁脸参考图")
    p_models.add_argument("--id", default=None, help="按模特 ID 过滤（如 su-tang / lin-qing）")
    p_models.add_argument(
        "--models-dir", default=str(DEFAULT_MODELS_DIR), help="自定义模特素材目录"
    )
    p_models.set_defaults(func=_cmd_models)

    p_edit = sub.add_parser("edit", help="调用图片模型执行多图参考编辑并落盘")
    p_edit.add_argument("--ref", action="append", required=True, help="参考图路径（可多次传入）")
    p_edit.add_argument("--prompt", required=True, help="生图提示词")
    p_edit.add_argument("--out", required=True, help="输出图片路径")
    p_edit.add_argument("--aspect", default=None, choices=["1:1", "2:3", "3:2"], help="目标画幅比例")
    p_edit.add_argument("--backup-dir", default=None, help="覆盖同名文件前的备份目录（默认 <out>/../.tmp）")
    p_edit.set_defaults(func=_cmd_edit)

    p_kit = sub.add_parser("kit", help="套件出图：plan 生成草稿 plan.json，run 并发执行")
    kit_sub = p_kit.add_subparsers(dest="kit_command", required=True)

    p_plan = kit_sub.add_parser("plan", help="生成 white / model 阶段草稿 plan.<stage>.json（不调用模型）")
    p_plan.add_argument("--stage", required=True, choices=["white", "model"], help="出图阶段")
    p_plan.add_argument("--slug", required=True, help="交付目录名（小写 ASCII 短横线）")
    p_plan.add_argument("--out-root", default="output", help="交付根目录（默认 output）")
    p_plan.add_argument("--plan-out", default=None, help="计划文件输出路径（默认 <workdir>/plan.<stage>.json）")
    p_plan.add_argument("--style", default=None, help="款式 ID（short / long；white 阶段必填）")
    p_plan.add_argument("--colors", default=None, help="颜色列表，逗号分隔（如 白,黑）")
    p_plan.add_argument("--front", default=None, help="正面印花图或参考款图（white 阶段）")
    p_plan.add_argument("--back", default=None, help="背面印花图（white 阶段）")
    p_plan.add_argument("--mode", default="print", choices=["print", "reference"], help="print=印花图；reference=参考成衣图")
    p_plan.add_argument("--hero-color", default=None, help="主推色（默认第一个颜色）")
    p_plan.add_argument("--model", default=None, help="内置女性模特 ID（见 forge.py models）")
    p_plan.add_argument("--model-ref", default=None, help="模特参考图路径")
    p_plan.add_argument("--keywords", default=None, help="印花/风格关键词，逗号分隔")
    p_plan.add_argument("--count", type=int, default=1, help="模特图张数（model 阶段，默认 1）")
    p_plan.add_argument("--shot", action="append", help="逐张指定「颜色[:姿势]」（model 阶段，优先于 --count）")
    p_plan.add_argument("--allow-missing", action="store_true", help="model 阶段允许白底图尚未生成时先出草稿")
    p_plan.set_defaults(func=_cmd_kit_plan)

    p_run = kit_sub.add_parser("run", help="执行 plan.json 中的出图任务并写回状态")
    p_run.add_argument("--plan", required=True, help="计划文件路径（如 output/<slug>/plan.white.json）")
    p_run.add_argument("--only", default=None, help="只执行指定任务 ID，逗号分隔（忽略已完成状态）")
    p_run.add_argument("--force", action="store_true", help="强制重跑计划中的全部任务")
    p_run.add_argument("--concurrency", type=int, default=3, help="并发出图数（默认 3）")
    p_run.add_argument("--extra", default="", help="追加到每条 Prompt 末尾的加强要求（重跑时用）")
    p_run.add_argument("--dry-run", action="store_true", help="只打印将执行的任务，不调用模型")
    p_run.set_defaults(func=_cmd_kit_run)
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
