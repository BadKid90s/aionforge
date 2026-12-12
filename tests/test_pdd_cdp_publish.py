"""Unit tests for pdd_cdp_publish.py."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "pdd-helper" / "scripts"))
import pdd_cdp_publish


class _FakeWebSocket:
    def __init__(self, responses: dict[str, dict[str, Any]]) -> None:
        self.responses = responses
        self.sent: list[dict[str, Any]] = []
        self._queue: list[str] = []

    async def send(self, raw: str) -> None:
        msg = json.loads(raw)
        self.sent.append(msg)
        method = msg["method"]
        result = self.responses.get(method, {})
        self._queue.append(json.dumps({"id": msg["id"], "result": result}))

    async def recv(self) -> str:
        return self._queue.pop(0)

    async def close(self) -> None:
        return None


def test_publish_requires_confirm_flag(tmp_path: Path) -> None:
    listing = tmp_path / "pdd_listing.json"
    listing.write_text(json.dumps({"title": "纯棉短袖T恤", "mode": "publish"}), encoding="utf-8")

    parser = pdd_cdp_publish.build_parser()
    args = parser.parse_args(["run", str(listing), "--mode", "publish"])
    assert args.func(args) == 2


def test_cdp_client_persistent_calls_and_set_file_input() -> None:
    fake_ws = _FakeWebSocket(
        {
            "DOM.getDocument": {"root": {"nodeId": 1}},
            "DOM.querySelector": {"nodeId": 42},
            "DOM.setFileInputFiles": {},
            "Runtime.evaluate": {"result": {"value": "https://mms.pinduoduo.com/goods/goods_add"}},
        }
    )

    async def _run() -> None:
        client = pdd_cdp_publish.CDPClient("ws://127.0.0.1:9222/devtools/page/1")
        client._ws = fake_ws
        url = await client.eval_js("location.href")
        assert url == "https://mms.pinduoduo.com/goods/goods_add"
        ok = await client.set_file_input('input[type="file"]', ["/tmp/a.jpg"])
        assert ok is True
        assert fake_ws.sent[-1]["method"] == "DOM.setFileInputFiles"
        assert fake_ws.sent[-1]["params"] == {"nodeId": 42, "files": ["/tmp/a.jpg"]}

    asyncio.run(_run())


def test_pick_existing_mms_target(monkeypatch: Any) -> None:
    monkeypatch.setattr(
        pdd_cdp_publish,
        "discover_targets",
        lambda _url: [
            {"id": "1", "url": "https://www.baidu.com", "webSocketDebuggerUrl": "ws://1"},
            {
                "id": "2",
                "url": "https://mms.pinduoduo.com/goods/goods_add/index",
                "webSocketDebuggerUrl": "ws://2",
            },
        ],
    )
    target = pdd_cdp_publish.pick_or_create_mms_target("http://127.0.0.1:9222")
    assert target["id"] == "2"
    assert target["webSocketDebuggerUrl"] == "ws://2"


def test_running_browser_discovery_from_process_list(monkeypatch: Any) -> None:
    """从运行环境进程列表识别浏览器，提取 CDP 端口与 profile。"""
    import json as json_mod

    rows = [
        {
            "ProcessId": 123,
            "Name": "chrome.exe",
            "ExecutablePath": r"C://chrome.exe",
            "CommandLine": r"C://chrome.exe --remote-debugging-port=9222 --user-data-dir=C://profile about:blank",
        },
        {
            "ProcessId": 456,
            "Name": "chrome.exe",
            "ExecutablePath": r"C://chrome.exe",
            "CommandLine": r"C://chrome.exe --type=renderer --remote-debugging-port=9222",
        },
    ]

    def fake_run(*args, **kwargs):
        import subprocess as sp

        return sp.CompletedProcess(args, 0, stdout=json_mod.dumps(rows), stderr="")

    monkeypatch.setattr(pdd_cdp_publish.subprocess, "run", fake_run)
    browsers = pdd_cdp_publish.list_running_browsers(platform="win32")
    assert len(browsers) == 1
    assert browsers[0]["label"] == "Chrome"
    assert browsers[0]["cdp_port"] == 9222
    assert browsers[0]["profile"] == r"C://profile"


def test_fill_attributes_via_cdp() -> None:
    fake_ws = _FakeWebSocket(
        {
            "Runtime.evaluate": {
                "result": {"value": {"filled": ["面料/材质", "领型"], "skipped": []}}
            }
        }
    )

    async def _run() -> None:
        client = pdd_cdp_publish.CDPClient("ws://127.0.0.1:9222/devtools/page/1")
        client._ws = fake_ws
        res = await pdd_cdp_publish._fill_attributes(
            client, {"面料/材质": "棉", "领型": "圆领"}
        )
        assert res == {"filled": ["面料/材质", "领型"], "skipped": []}
        assert fake_ws.sent[-1]["method"] == "Runtime.evaluate"

    asyncio.run(_run())


def test_fetch_and_select_templates_via_cdp() -> None:
    fake_ws = _FakeWebSocket(
        {
            "Runtime.evaluate": {
                "result": {
                    "value": {
                        "size_templates": ["短袖T恤", "长袖T恤"],
                        "shipping_templates": ["新疆西藏收费默认模板", "短袖T恤包邮"],
                    }
                }
            }
        }
    )

    async def _run() -> None:
        client = pdd_cdp_publish.CDPClient("ws://127.0.0.1:9222/devtools/page/1")
        client._ws = fake_ws
        res = await pdd_cdp_publish._fetch_page_templates(client)
        assert "短袖T恤" in res["size_templates"]
        assert "短袖T恤包邮" in res["shipping_templates"]

    asyncio.run(_run())


def test_batch_set_sku_prices_via_cdp() -> None:
    fake_ws = _FakeWebSocket({"Runtime.evaluate": {"result": {"value": 3}}})

    async def _run() -> None:
        client = pdd_cdp_publish.CDPClient("ws://127.0.0.1:9222/devtools/page/1")
        client._ws = fake_ws
        filled = await pdd_cdp_publish._batch_set_sku_prices(client, 39.9, 49.9, 100)
        assert filled == 3
        assert fake_ws.sent[-1]["method"] == "Runtime.evaluate"

    asyncio.run(_run())


def test_select_size_template_includes_confirm_modal_handler() -> None:
    fake_ws = _FakeWebSocket({"Runtime.evaluate": {"result": {"value": True}}})

    async def _run() -> None:
        client = pdd_cdp_publish.CDPClient("ws://127.0.0.1:9222/devtools/page/1")
        client._ws = fake_ws
        ok = await pdd_cdp_publish._select_template_dropdown(client, "size", "长袖T恤")
        assert ok is True
        expr = fake_ws.sent[-1]["params"]["expression"]
        assert "确认切换" in expr and "确定" in expr

    asyncio.run(_run())


def test_upload_auxiliary_images_via_cdp(tmp_path: Path) -> None:
    white_img = tmp_path / "white.jpg"
    long_img = tmp_path / "long.jpg"
    white_img.write_bytes(b"fake")
    long_img.write_bytes(b"fake")

    fake_ws = _FakeWebSocket(
        {
            "Runtime.evaluate": {"result": {"value": True}},
            "DOM.getDocument": {"root": {"nodeId": 1}},
            "DOM.querySelector": {"nodeId": 42},
            "DOM.setFileInputFiles": {},
        }
    )

    async def _run() -> None:
        client = pdd_cdp_publish.CDPClient("ws://127.0.0.1:9222/devtools/page/1")
        client._ws = fake_ws
        res = await pdd_cdp_publish._upload_auxiliary_images(
            client, str(white_img), str(long_img)
        )
        assert res["white_bg"] is True
        assert res["long_image"] is True
        set_calls = [m for m in fake_ws.sent if m["method"] == "DOM.setFileInputFiles"]
        assert len(set_calls) == 2

    asyncio.run(_run())


def test_upload_detail_images_filters_and_caps_to_20(tmp_path: Path) -> None:
    files = []
    for i in range(10):
        p = tmp_path / f"d_{i:02d}.png"
        p.write_bytes(b"fake")
        files.append(str(p))
    missing = tmp_path / "missing.png"
    files.append(str(missing))
    for i in range(10, 25):
        p = tmp_path / f"d_{i:02d}.png"
        p.write_bytes(b"fake")
        files.append(str(p))

    calls: list[tuple[str, dict[str, object]]] = []

    class FakeCDP:
        async def eval_js(self, expr: str):
            calls.append(("eval_js", {"expr": expr}))
            return True

        async def call(self, method: str, params: dict[str, object] | None = None):
            calls.append((method, params or {}))
            return {}

        async def set_file_input(self, selector: str, paths: list[str]):
            calls.append(("DOM.setFileInputFiles", {"selector": selector, "files": paths}))
            return True

    res = asyncio.run(pdd_cdp_publish._upload_detail_images(FakeCDP(), files))
    assert res["total"] == 20
    assert res["uploaded"] == 20
    set_calls = [p for m, p in calls if m == "DOM.setFileInputFiles"]
    assert len(set_calls) == 1
    assert set_calls[0]["selector"] == 'input[data-pdd-detail-upload="1"]'
    payload_files = set_calls[0]["files"]
    assert isinstance(payload_files, list)
    assert len(payload_files) == 20
    assert str(missing.resolve()) not in payload_files
    assert len([p for p in payload_files if Path(p).is_file()]) == 20


def test_browser_launch_hint_is_browser_agnostic(monkeypatch) -> None:
    hint = pdd_cdp_publish.browser_launch_hint(9222, platform="win32")
    assert "--remote-debugging-port=9222" in hint
    assert "Ego" in hint
    assert "profile" in hint


def test_ego_cdp_client_reads_marker_from_stderr(monkeypatch) -> None:
    """ego-browser 把 console.log 输出到 stderr，解析不能只看 stdout。"""
    import subprocess as sp

    def fake_run(*args, **kwargs):
        payload = pdd_cdp_publish.EgoCdpClient.RESULT_MARKER + '"https://mms.pinduoduo.com"'
        return sp.CompletedProcess(args, 0, stdout="", stderr=payload + "\n")

    monkeypatch.setattr(pdd_cdp_publish.subprocess, "run", fake_run)
    monkeypatch.setattr(pdd_cdp_publish, "find_ego_browser_cli", lambda: "ego-browser")
    client = pdd_cdp_publish.EgoCdpClient()
    assert client._run_script("page.evaluate('location.href')") == "https://mms.pinduoduo.com"
