# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "pillow>=10.0.0",
# ]
# ///
"""拼多多专属 2:3 商品长图生成与合规校验。

商品长图（``auxiliary/<style>-long.png``）只服务拼多多商品长图位，因此由本 Skill 负责生成，
不再由 aionforge 产出。出图复用 aionforge 的 ``forge.py kit run``，避免重复实现模型供应商适配；
本脚本只做三件事：挑参考图生成 plan.long.json、调 forge.py kit run 出图、按 PDD 规范校正与校验。
"""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SIZE = (800, 1200)
MIN_SIZE = (400, 600)
MAX_BYTES = 3 * 1024 * 1024
RECOMMENDED_BYTES = 1 * 1024 * 1024
TARGET_RATIO = 2 / 3
RATIO_TOLERANCE = 0.02

STYLE_NAMES = {"short": "短袖T恤", "long": "长袖T恤"}

PROMPT_TEMPLATE = """第 1 张参考图是主推色的模特主图，第 2 张是同款同色白底商品图。
生成一张拼多多商品长图：同一位女模特、同一套衣服，{framing}，单人正面朝向镜头、居中站立，
头顶与脚下留出合理空间，人物完整不裁切；纵向 2:3 构图，800x1200 竖版。
衣服必须与第 2 张 100% 一致：版型、肩线、胸腰宽松量、衣长、袖长、领口罗纹、袖口与下摆做工、
{color}色底色、印花位置/尺寸/图案全部沿用；严禁改紧身、改短、改领型、改袖长、改印花、换面料。
模特身份与第 1 张一致：脸型、五官、发型、肤色不换人；姿态自然，手脚完整无畸变，比例正常。
背景为真实自然的{scene}，有景深与光影层次，但不得抢衣服；
画面必须是真实拍摄感的单张照片，严禁拼图、严禁多图拼接、严禁合成贴图、严禁衣架与模特假人。
画面严禁出现任何文字、标题、价格、促销语、水印、贴纸、牛皮癣、logo 角标与二维码；
背景不得出现其他人物、杂乱招牌或品牌标识。"""


class LongImageError(RuntimeError):
    """可预期的失败：缺参考图、找不到 forge.py、模型调用失败等。"""


# ---------------------------------------------------------------- 事实与素材


def load_meta(workspace: Path) -> dict[str, Any]:
    meta_path = workspace / "meta.json"
    if not meta_path.is_file():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def resolve_style(meta: dict[str, Any], explicit: str | None) -> str:
    raw = (explicit or str(meta.get("style") or "")).strip().lower()
    if raw in STYLE_NAMES:
        return raw
    profile = str(meta.get("pdd_profile") or "").strip()
    if profile == "长袖" or "长袖" in str(meta.get("product_name") or ""):
        return "long"
    return "short"


def resolve_color(meta: dict[str, Any], explicit: str | None) -> str:
    if explicit:
        return explicit.strip()
    hero = str(meta.get("hero_color") or "").strip()
    if hero:
        return hero
    colors = meta.get("colors")
    if isinstance(colors, list):
        for item in colors:
            text = str(item).strip()
            if text:
                return text
    return "白"


def _pick(paths: list[Path]) -> Path | None:
    return min(paths) if paths else None


def find_hero(workspace: Path, style: str, color: str) -> Path | None:
    main_dir = workspace / "main"
    if not main_dir.is_dir():
        return None
    exact = main_dir / f"{style}-{color}-hero.png"
    if exact.is_file():
        return exact
    for pattern in (f"{style}-{color}*.png", f"{style}-*.png", "*.png"):
        found = _pick([p for p in main_dir.glob(pattern) if p.is_file()])
        if found:
            return found
    return None


def find_white_bg(workspace: Path, style: str, color: str) -> Path | None:
    bg_dir = workspace / "bg_white"
    if not bg_dir.is_dir():
        return None
    exact = bg_dir / f"{style}-{color}.png"
    if exact.is_file():
        return exact
    for pattern in (f"{style}-{color}*.png", f"{style}-*.png", "*.png"):
        candidates = [
            p for p in bg_dir.glob(pattern) if p.is_file() and "-back" not in p.stem
        ]
        found = _pick(candidates)
        if found:
            return found
    return None


# ---------------------------------------------------------------- 出图命令


def resolve_forge_script(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise LongImageError(f"指定的 forge.py 不存在: {path}")
        return path
    candidates = [
        SKILL_DIR.parent / "aionforge" / "scripts" / "forge.py",
        Path.cwd() / "skills" / "aionforge" / "scripts" / "forge.py",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise LongImageError(
        "找不到 aionforge 的 forge.py：pdd-helper 依赖 aionforge Skill，请确认已同时安装"
        "（npx skills add BadKid90s/aionforge），或用 --forge-script 指定路径。"
    )


def _python_candidates() -> list[str]:
    """收集能用来直接跑 forge.py 的解释器（需要能 import httpx）。"""
    binaries: list[str] = [sys.executable]
    for name in ("python", "python3"):
        found = shutil.which(name)
        if found:
            binaries.append(found)
    return list(dict.fromkeys(b for b in binaries if b))


def _has_httpx(python: str) -> bool:
    """forge.py 只依赖 httpx，有 httpx 的解释器就能直接跑。"""
    try:
        probe = subprocess.run(
            [python, "-c", "import httpx"],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return probe.returncode == 0


def resolve_forge_cmd(explicit: str | None) -> list[str]:
    """解析运行 forge.py 的命令前缀：优先用已装 httpx 的 python，否则回退到 uv run。"""
    if explicit:
        return shlex.split(explicit)
    for binary in _python_candidates():
        if _has_httpx(binary):
            return [binary]
    uv = shutil.which("uv")
    if uv:
        return [uv, "run"]
    raise LongImageError(
        "没有可用的环境跑 forge.py：请安装 uv（自动按 PEP 723 装依赖）或执行 `pip install httpx`，"
        "也可以用 --forge-cmd 指定解释器，例如 --forge-cmd \"python\"。"
    )


def build_prompt(color: str, framing: str, scene: str) -> str:
    return PROMPT_TEMPLATE.format(color=color, framing=framing, scene=scene)


def build_long_plan(
    workspace: Path,
    *,
    style: str,
    color: str,
    hero: Path,
    white_bg: Path,
    prompt: str,
    out: Path,
    aspect: str,
) -> dict[str, Any]:
    return {
        "version": 1,
        "stage": "long",
        "slug": workspace.name,
        "workdir": str(workspace.resolve()),
        "style": style,
        "jobs": [
            {
                "id": f"long-{style}-{color}",
                "kind": "long",
                "color": color,
                "aspect": aspect,
                "refs": [str(hero.resolve()), str(white_bg.resolve())],
                "out": str(out.resolve()),
                "prompt": prompt,
                "status": "pending",
            }
        ],
    }


def build_command(
    forge_cmd: list[str],
    forge_script: Path,
    plan_path: Path,
) -> list[str]:
    return [
        *forge_cmd,
        str(forge_script),
        "kit",
        "run",
        "--plan",
        str(plan_path),
        "--force",
    ]


# ---------------------------------------------------------------- 规范校正


def normalize_image(
    path: Path, size: tuple[int, int] = DEFAULT_SIZE, *, allow_jpeg: bool = True
) -> dict[str, Any]:
    """把成图裁切/缩放到 2:3 标准尺寸，并在超 3MB 时降级为高质量 JPG。"""
    issues: list[str] = []
    with Image.open(path) as raw:
        img = ImageOps.exif_transpose(raw).convert("RGB")
        src_w, src_h = img.size
        ratio = src_w / max(1, src_h)
        if abs(ratio - TARGET_RATIO) > RATIO_TOLERANCE:
            issues.append(f"原图比例 {src_w}x{src_h} 非 2:3，已居中裁切校正")
        out_img = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS)

    out_img.save(path, format="PNG", optimize=True)
    final = path
    size_bytes = final.stat().st_size
    if size_bytes > MAX_BYTES and allow_jpeg:
        jpeg_path = path.with_suffix(".jpg")
        out_img.save(jpeg_path, format="JPEG", quality=90, optimize=True, progressive=True)
        if jpeg_path.stat().st_size < size_bytes:
            path.unlink(missing_ok=True)
            final = jpeg_path
            size_bytes = jpeg_path.stat().st_size
            issues.append("PNG 超过 3MB，已转为高质量 JPG")
        else:
            jpeg_path.unlink(missing_ok=True)

    return {
        "path": str(final),
        "source_width": src_w,
        "source_height": src_h,
        "width": out_img.width,
        "height": out_img.height,
        "size_kb": round(size_bytes / 1024, 1),
        "issues": issues,
    }


def check_image(path: Path) -> dict[str, Any]:
    """按拼多多商品长图规范校验已有长图。"""
    issues: list[str] = []
    status = "PASS"
    size_bytes = path.stat().st_size

    with Image.open(path) as raw:
        w, h = ImageOps.exif_transpose(raw).size

    if size_bytes > MAX_BYTES:
        issues.append(f"体积超限 ({size_bytes / 1024 / 1024:.2f}MB > 3MB)")
        status = "FAIL"
    elif size_bytes > RECOMMENDED_BYTES:
        issues.append(f"体积偏大 ({size_bytes / 1024 / 1024:.2f}MB，建议 ≤ 1MB)")
        status = "WARN"

    if w < MIN_SIZE[0] or h < MIN_SIZE[1]:
        issues.append(f"分辨率过低 ({w}x{h} < {MIN_SIZE[0]}x{MIN_SIZE[1]})")
        status = "FAIL"
    elif abs(w / max(1, h) - TARGET_RATIO) > RATIO_TOLERANCE:
        issues.append(f"非 2:3 竖版 ({w}x{h})，建议适配为 {DEFAULT_SIZE[0]}x{DEFAULT_SIZE[1]}")
        if status == "PASS":
            status = "WARN"
    elif (w, h) != DEFAULT_SIZE:
        issues.append(f"当前为 {w}x{h}，拼多多标准推荐 {DEFAULT_SIZE[0]}x{DEFAULT_SIZE[1]}")
        if status == "PASS":
            status = "WARN"

    return {
        "status": status,
        "image": str(path),
        "width": w,
        "height": h,
        "size_kb": round(size_bytes / 1024, 1),
        "issues": issues,
    }


# ---------------------------------------------------------------- 子命令


def _prepare_long_plan(args: argparse.Namespace) -> tuple[Path, Path, dict[str, Any]]:
    if not args.workspace:
        raise LongImageError("请传入工作区路径或 --plan <plan.long.json>")
    workspace = Path(args.workspace).expanduser().resolve()
    if not workspace.is_dir():
        raise LongImageError(f"工作区不存在: {workspace}")

    meta = load_meta(workspace)
    style = resolve_style(meta, args.style)
    color = resolve_color(meta, args.color)

    hero = find_hero(workspace, style, color)
    white_bg = find_white_bg(workspace, style, color)
    missing = [name for name, path in (("main/", hero), ("bg_white/", white_bg)) if path is None]
    if missing:
        raise LongImageError(
            f"缺少 {'、'.join(missing)} 素材，商品长图需要 aionforge 先交付主图与白底图。"
        )
    assert hero is not None and white_bg is not None

    out = Path(args.out).expanduser() if args.out else workspace / "auxiliary" / f"{style}-long.png"
    prompt = args.prompt or (
        Path(args.prompt_file).read_text(encoding="utf-8").strip()
        if args.prompt_file
        else build_prompt(color, args.framing, args.scene)
    )
    plan_path = (
        Path(args.plan_out).expanduser().resolve()
        if getattr(args, "plan_out", None)
        else workspace / "plan.long.json"
    )
    plan = build_long_plan(
        workspace,
        style=style,
        color=color,
        hero=hero,
        white_bg=white_bg,
        prompt=prompt,
        out=out,
        aspect=args.aspect,
    )
    return workspace, plan_path, plan


def cmd_plan(args: argparse.Namespace) -> int:
    _, plan_path, plan = _prepare_long_plan(args)
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"plan_path": str(plan_path), **plan}, ensure_ascii=False, indent=2))
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    if args.plan:
        plan_path = Path(args.plan).expanduser().resolve()
        if not plan_path.is_file():
            raise LongImageError(f"长图计划文件不存在: {plan_path}")
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise LongImageError(f"无法解析长图计划文件 {plan_path}: {exc}") from exc
        jobs = plan.get("jobs") or []
        if not jobs:
            raise LongImageError(f"长图计划中没有任务: {plan_path}")
        job = jobs[0]
        style = str(plan.get("style") or "short")
        color = str(job.get("color") or "白")
        out = Path(job["out"])
    else:
        _, plan_path, plan = _prepare_long_plan(args)
        job = plan["jobs"][0]
        style = str(plan["style"])
        color = str(job["color"])
        out = Path(job["out"])

    forge_script = resolve_forge_script(args.forge_script)
    forge_cmd = resolve_forge_cmd(args.forge_cmd)
    command = build_command(forge_cmd, forge_script, plan_path)

    payload: dict[str, Any] = {
        "style": style,
        "style_name": STYLE_NAMES.get(style, style),
        "color": color,
        "plan_path": str(plan_path),
        "refs": list(job["refs"]),
        "out": str(out),
        "aspect": str(job.get("aspect") or args.aspect),
        "prompt": str(job["prompt"]),
        "command": command,
    }

    if args.dry_run:
        payload["dry_run"] = True
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if not args.plan:
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    out.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-600:]
        raise LongImageError(f"forge.py kit run 失败（exit {result.returncode}）: {detail}")
    if not out.is_file():
        raise LongImageError(f"forge.py 未产出文件: {out}")

    normalized = normalize_image(out, allow_jpeg=not args.no_jpeg)
    payload["image"] = normalized
    payload["check"] = check_image(Path(normalized["path"]))
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload["check"]["status"] != "FAIL" else 1


def _locate_long_images(workspace: Path) -> list[Path]:
    aux = workspace / "auxiliary"
    if not aux.is_dir():
        return []
    return sorted(p for p in aux.glob("*-long.*") if p.is_file())


def cmd_check(args: argparse.Namespace) -> int:
    targets: list[Path] = []
    if args.image:
        targets = [Path(args.image).expanduser()]
    elif args.workspace:
        workspace = Path(args.workspace).expanduser().resolve()
        targets = _locate_long_images(workspace)
        if not targets:
            raise LongImageError(f"{workspace} 下没有 auxiliary/*-long.* 商品长图")
    else:
        raise LongImageError("请传入工作区路径或 --image <长图路径>")

    results = [check_image(p) for p in targets]
    failed = any(item["status"] == "FAIL" for item in results)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for item in results:
            print(f"[{item['status']}] {item['image']}")
            print(f"  {item['width']}x{item['height']} · {item['size_kb']}KB")
            for issue in item["issues"]:
                print(f"  - {issue}")
    return 1 if failed else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdd_long_image",
        description="拼多多专属 2:3 商品长图生成与合规校验（复用 aionforge 的 forge.py kit run）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def _add_plan_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--style", choices=sorted(STYLE_NAMES), help="款式（默认读 meta.json 的 style）")
        p.add_argument("--color", help="主推色（默认读 meta.json 的 hero_color）")
        p.add_argument("--out", help="输出路径（默认 <workspace>/auxiliary/<style>-long.png）")
        p.add_argument("--prompt", help="直接覆盖内置 Prompt")
        p.add_argument("--prompt-file", help="从文件读取 Prompt（覆盖内置 Prompt）")
        p.add_argument("--aspect", default="2:3", choices=["2:3"], help="画幅比例（固定 2:3）")
        p.add_argument("--framing", default="七分身", help="构图（默认七分身，可选全身/半身）")
        p.add_argument(
            "--scene", default="生活场景（极简室内或自然街头）", help="背景场景描述（默认极简室内或自然街头）"
        )

    p_plan = sub.add_parser("plan", help="生成 plan.long.json 草稿供 Agent 润色（不调用模型）")
    p_plan.add_argument("workspace", help="商品工作区（如 output/<slug>）")
    _add_plan_args(p_plan)
    p_plan.add_argument("--plan-out", help="计划输出路径（默认 <workspace>/plan.long.json）")
    p_plan.set_defaults(func=cmd_plan)

    p_gen = sub.add_parser("generate", help="生成 auxiliary/<style>-long.png 商品长图")
    p_gen.add_argument("workspace", nargs="?", help="商品工作区（如 output/<slug>；传 --plan 时可省略）")
    p_gen.add_argument("--plan", help="直接使用已润色的 plan.long.json 执行")
    _add_plan_args(p_gen)
    p_gen.add_argument("--forge-script", help="aionforge 的 forge.py 路径（默认自动探测同级 skill）")
    p_gen.add_argument(
        "--forge-cmd",
        help="运行 forge.py 的命令前缀（默认优先已装 httpx 的 python，否则回退 uv run）",
    )
    p_gen.add_argument("--no-jpeg", action="store_true", help="超 3MB 时不降级为 JPG")
    p_gen.add_argument("--dry-run", action="store_true", help="只打印将执行的命令与 Prompt，不调用模型")
    p_gen.set_defaults(func=cmd_generate)

    p_check = sub.add_parser("check", help="校验已有商品长图是否符合拼多多规范")
    p_check.add_argument("workspace", nargs="?", help="商品工作区（自动查找 auxiliary/*-long.*）")
    p_check.add_argument("--image", help="直接指定长图路径")
    p_check.add_argument("--json", action="store_true", help="以 JSON 输出")
    p_check.set_defaults(func=cmd_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except LongImageError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
