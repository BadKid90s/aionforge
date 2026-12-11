---
name: pdd-helper
description: >
  拼多多（PDD）商品自动上架助手：把 aionforge 产出的白底商品图、模特主图、商品长图与 SKU 图，
  按拼多多平台规范完成合规检测与尺寸适配，生成高权重标题，并通过 CDP 浏览器自动化把主图、
  白底辅助图、商品长图、SKU 图与内置通用详情图一键上传，保存到草稿箱或正式上架。
  当用户说「上架拼多多」「保存到拼多多草稿箱」「正式上架拼多多」「生成拼多多高权重标题」
  「把主图 / 通用详情图上传到商品详情」「导出拼多多素材」「/pdd-helper」时使用。
  出图交给 aionforge；本技能只负责拼多多上架与草稿保存，不调用图片模型。
---

# 拼多多（PDD）商品上架助手

参考 `pdd-helper-studio` 浏览器扩展的拼多多商家后台（`mms.pinduoduo.com`）发布流，把本地已有的
主图、白底图、详情图与 SKU 图完成 **合规检测 → 尺寸适配 → 标题生成 → 上架参数确认 → 浏览器自动上传并保存草稿 / 正式上架**。

- 平台图片与文案规则：[pdd-rules.md](references/pdd-rules.md)
- 商家后台 CDP 浏览器操作流：[pdd-mms-flow.md](references/pdd-mms-flow.md)
- 默认属性 / 价格 / 标题词库配置：[default-config.json](references/default-config.json)

输入是一个商品工作区 `output/<slug>/`（由 `aionforge` 生成），典型结构：

```text
output/<slug>/
  meta.json                       # 款式 / 袖长 / 颜色 / 印花关键词等锁定事实（优先读取）
  bg_white/<style>-<color>.png    # 白底商品图 → SKU 图与 1:1 白底辅助图
  main/<style>-<color>-hero.png   # 模特主图 → 轮播主图与详情图来源
  auxiliary/<style>-long.png      # 拼多多商品长图（2:3，可选）
```

> 没有 `meta.json` 时回退读取 `.forge/products/*/facts.json`；两者都没有时按目录名与图片推断。

---

## 第一步：盘点素材与合规检测（Check）

1. 确认目标工作区（如 `output/<slug>/`）或用户指定的图片文件夹，扫描 `main/`、`bg_white/`、
   `detail/`、`sku/`、`auxiliary/`，并读取 `meta.json`（回退 `facts.json`）里的款式、袖长与颜色。
2. **商品长图提示（温和，不阻断）**：若 `auxiliary/*-long.png` 缺失，可提示用户：
   > 「还没有 2:3 商品长图，可让 `aionforge` 补生成一张，或直接跳过（只影响商品长图位，不影响草稿保存）。」
   用户不补图就继续，不要卡住上架流程。
3. 运行合规检测：
   ```bash
   uv run skills/pdd-helper/scripts/pdd_prepare.py check <工作区或图片目录>
   ```
   > 以下命令以仓库根目录为当前目录；若 Skill 安装在 agent 的 skills 目录，请把 `skills/pdd-helper` 替换为本 Skill 目录的绝对路径。
   出现 `FAIL` 项（白底不纯、分辨率 < 480、体积 > 3MB 等）时先提示处理。

## 第二步：自动适配并导出上架数据包（Prepare）

```bash
uv run skills/pdd-helper/scripts/pdd_prepare.py prepare <工作区或图片目录> [--profile 短袖|长袖]
```

导出到 `<目标目录>/pdd_ready/`：

- `01_main/`：`800×800` 轮播主图，导出全部生成的主图；`pdd_listing.json` 上架时最多上传 10 张
- `02_white_bg/`：纯白 `#FFFFFF` `800×800` 白底商品图
- `03_detail/`：统一 `750px` 宽详情图（单张超过 `1500px` 自动纵向切分，最多上传 20 张）
- `04_sku/`：`800×800` SKU 规格图（默认取 `bg_white/` 正面白底图，各颜色一一对应）
- `05_auxiliary/`：镜像工作区 `auxiliary/`（通常只有 `2:3` 长图）；`1:1` 白底图来自 `02_white_bg/` 的 `white_bg_image`
- `pdd_manifest.json`、`pdd_attributes.json`（可独立编辑的属性文件）、`pdd_listing.json`（上架数据包）

属性、价格与标题模板默认读取 [default-config.json](references/default-config.json) 的「短袖」「长袖」
两套母版；`--profile` 可显式指定，缺省时从 `meta.json` / 商品名自动识别。
可用 `--config-file` / `--attributes-file` / `--templates-file` / `--pricing-file` 覆盖。

### 详情图来源与策略

详情图由 `prepare --detail-mode {both,common,main}` 决定，默认取 `references/default-config.json`
顶层 `detail_mode`（默认 `both`）：

| 模式 | 取图来源 |
| --- | --- |
| `both`（默认） | 工作区 `detail/` + `main/` 主图 + 内置通用详情图（按解析路径去重） |
| `common` | 工作区 `detail/` + 内置通用详情图；两者都空时回退 `main/` 主图 |
| `main` | 工作区 `detail/` + `main/` 主图 |

内置通用详情图放在 `skills/pdd-helper/assets/detail/`：

- `common/`：全款式共用（面料实拍、工艺细节、洗护说明、品质保障等，按文件名字母序读取）；默认留空，可自行放图
- `short/`：短袖款式追加，已内置 6 张（`01.png`–`06.png`）
- `long/`：长袖款式追加，已内置 6 张（`01.jpg`–`06.jpg`）

对应款式目录与 `common/` 都为空时自动回退 `main/` 主图填充并打印警告；若 `main/` 也没有图，详情图将为空。
通用详情图目录可用 `--common-detail-dir` 覆盖，详情策略也可临时用 `--detail-mode` 指定。

## 第三步：生成拼多多高权重标题（Title）

1. `prepare` 已读取 `title_hot_keywords`，按拼多多女装 T 恤双公式生成标题并写入 `pdd_listing.json`
   （`title` 与 `title_candidates`）：
   - **公式 A（高权重核心前置）**：`[核心材质] + [袖长+T恤女] + [年份季节新款] + [版型+领型] + [印花/后背印花] + [热搜风格+热搜卖点+长尾衍生词]`
   - **公式 B（热搜长尾引流）**：`[热搜风格+版型] + [袖长+T恤女] + [季节] + [材质克重] + [领型+印花] + [热搜卖点+场景长尾词]`
   - 内置 ≤ 60 字符（30 汉字）不截断、词根去重、互斥词防护、违禁词过滤与同主题差异化轮换。
2. 需要单独对比候选标题、补印花/卖点词或指定词库时：
   ```bash
   uv run skills/pdd-helper/scripts/pdd_prepare.py generate-title <工作区目录> --keywords <印花/卖点词>
   ```
   （支持 `--profile 短袖|长袖`、`--formula a|b|all`、`--config-file <路径>`、`--json`）
3. 把公式 A / B 候选展示给用户确认或微调；手动改动标题后先校验再写回：
   ```bash
   uv run skills/pdd-helper/scripts/pdd_prepare.py check-title "<最终标题>"
   ```

## 第四步：确认上架参数（Lock）

向用户确认关键参数（禁止擅自编造价格或直接正式发布）：

- **上架模式**：`保存到草稿箱`（默认推荐）或 `正式上架`
- **商品标题 & 类目**：确认最终标题与三级类目（如 `女装/女士精品 > T恤 > T恤`）
- **商品属性**：核对 `pdd_listing.json` / `pdd_attributes.json`（默认对齐「素禾优选女装」按长袖/短袖区分的 16 项属性母版）
- **尺码模板 & 运费模板**：优先读取配置；任一项为空时先 `list-templates` 读取页面可选项并询问用户，禁止擅自决定
- **拼单价 & 单买价 & 库存**：优先读取配置；任一价格为空时必须询问用户确认
- **商品辅助图与 SKU**：确认白底图（`white_bg_image`）、商品长图（`long_image`）、颜色列表与 `04_sku/` 预览映射
- **详情图策略**：确认本次用 `both` / `common` / `main` 哪种详情图策略，以及是否已放好 `assets/detail/` 的通用详情图

## 第五步：CDP 长连接自动上传与上架（Publish）

**必须用 CDP 协议建立 WebSocket 长连接**操作本地浏览器，严格按 [pdd-mms-flow.md](references/pdd-mms-flow.md) 执行：

1. **检测或启动 CDP 端点**（默认 `http://127.0.0.1:9222`，支持 macOS / Linux / Windows）：
   ```bash
   uv run --with websockets python skills/pdd-helper/scripts/pdd_cdp_publish.py check-cdp
   # 未开启时一键拉起带 CDP 端口的 Chrome/Edge/Chromium：
   uv run --with websockets python skills/pdd-helper/scripts/pdd_cdp_publish.py launch-cdp
   ```
2. **建立 CDP 长连接并执行上架 / 草稿保存**：
   ```bash
   # 草稿箱（默认）
   uv run --with websockets python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --mode draft
   # 正式上架（必须先取得用户明确确认）
   uv run --with websockets python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --mode publish --confirm-publish
   ```
3. **会话内自动处理**：
   - 未登录时保持同一条 CDP 长连接等待用户扫码，登录后自动续跑；
   - 通过 CDP `DOM.setFileInputFiles` 依次上传 `01_main/`、辅助图（`white_bg_image` 来自 `02_white_bg/`，`long_image` 来自工作区 `auxiliary/`，先于属性）、`04_sku/` 颜色预览图；
   - 严格按顺序：**上传辅助图（白底图 + 长图）→ 填属性 → 填颜色与预览图 → 选尺码表模板并确认弹窗 → 批量设置价格库存 → 选邮费模板 → 上传商品详情图（`03_detail/`，最多 20 张）→ 保存草稿 / 上架、处理弹窗并关闭标签页**；
   - 商品详情图上传失败只打印 `商品详情图上传失败（不影响草稿保存）: ...`，不中断草稿保存；
   - 调试时可加 `--keep-tab` 保留标签页，`--dry-run` 只校验数据不操作页面。
