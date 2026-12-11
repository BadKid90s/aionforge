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
