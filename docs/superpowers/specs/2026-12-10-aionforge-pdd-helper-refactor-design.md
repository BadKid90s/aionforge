# AionForge 与 pdd-helper 极简架构重构设计文档

- **日期**：2026-12-10
- **分支**：`refactor/pdd-help-skill`
- **目标**：彻底放弃旧版 6 个拆分 `aionforge-*` Skill 与重型本地图像处理架构，严格按照 Skill 规范（`SKILL.md` + `scripts/` + `references/` + `assets/`，无 `pyproject.toml`）重构为「**`aionforge` 极简纯 AI 重绘生图（内置工厂实拍底图 + 四步闭环）** + **`pdd-helper` 拼多多一键上架（内置通用详情图 + 详情图策略 + CDP 自动上传）**」双 Skill 体系。

---

## 1. 整体架构与目录清理

### 1.1 Skill 职责边界（7 合 2）

| Skill | 目录 | 软链 | 唯一职责 |
| --- | --- | --- | --- |
| **`aionforge`** | `skills/aionforge/` | `.agents/skills/aionforge` | 内置工厂实拍底图；按「思考 → 事实锁定 → 生成 → 检查」四步闭环执行纯 AI 多图重绘生图，产出 `bg_white/`、`main/`、`auxiliary/` 与极简 `meta.json`。 |
| **`pdd-helper`** | `skills/pdd-helper/` | `.agents/skills/pdd-helper` | 内置通用详情图；读取 `output/<slug>/`，完成合规校验、图片尺寸适配、详情图策略拼装、双公式标题生成与拼多多商家后台 CDP 自动上传/存草稿/正式上架。 |

### 1.2 删除的冗余内容
- 删除 5 个旧子 Skill 及其 `.agents/skills/` 软链：`aionforge-print`、`aionforge-product`、`aionforge-main`、`aionforge-detail`、`aionforge-auxiliary`。
- 重命名 `skills/pdd-help` → `skills/pdd-helper`（同步替换 `.agents/skills/pdd-help` → `.agents/skills/pdd-helper`）。
- 删除 `skills/aionforge/scripts/pyproject.toml`、`skills/aionforge/scripts/aionforge/` 全部旧 Python 包（本地抠图、色差适配、像素叠图、坐标放置、规则校验、`facts.json` 状态机等），以及旧 `skills/aionforge/references/`（`contracts/`、`tools/`、`detail-framework.md`、`prompts/` 等重型文档）、`skills/aionforge/agents/`、`skills/aionforge/evals/`。
- 保留仓库根目录 `素材/` 原始工作文件夹不动（只将工厂实拍底图复制到 `skills/aionforge/assets/factory/`）。

### 1.3 仓库元信息与钩子同步
- 更新 `plugin.json`、`.claude-plugin/`、`.codex-plugin/`、`.cursor-plugin/`、`gemini-extension.json`、`GEMINI.md`、`README.md` 中的 Skill 列表与描述。
- 更新 `scripts/pre-commit`（同步检查 `.git/hooks/pre-commit`）为无需 `pyproject.toml` 的 ruff 检查：`uv run --with ruff ruff check skills/aionforge/scripts skills/pdd-helper/scripts`。

---

## 2. `skills/aionforge/` 详细设计

### 2.1 目录结构（遵循 Skill 规范，无 `pyproject.toml`）

```text
skills/aionforge/
├── SKILL.md                      # 清晰触发描述 + <500 行精简流程（严格四步闭环 + 解释为什么）
├── .env.example                  # 图片模型供应商环境变量模板
├── assets/
│   └── factory/                  # 内置工厂实拍底图（按目录自动发现，新增款式即插即用）
│       ├── short/                # 短袖T恤（白、黑、白灰、浅灰）
│       │   ├── catalog.json      # {"name":"短袖T恤","pdd_profile":"短袖","cut":"..."}
│       │   ├── 白/front.png, back.png
│       │   ├── 黑/front.png, back.png
│       │   ├── 白灰/front.png, back.png
│       │   └── 浅灰/front.png, back.png
│       └── long/                 # 长袖T恤平口（白、黑、白灰、浅灰、深灰、藏青）
│           ├── catalog.json      # {"name":"长袖T恤平口","pdd_profile":"长袖","cut":"..."}
│           ├── 白/front.png, back.png
│           ├── 黑/front.png, back.png
│           ├── 白灰/front.png, back.png
│           ├── 浅灰/front.png, back.png
│           ├── 深灰/front.png, back.png
│           └── 藏青/front.png, back.png
├── references/
│   └── prompts.md                # 白底商品图 / 模特主图 / 2:3 长图 Prompt 结构与看图质检清单
└── scripts/
    ├── forge.py                  # 自包含 PEP 723 脚本（# /// script，依赖 httpx）
    └── tests/
        └── test_forge.py         # pytest 单元测试
```

### 2.2 自包含脚本 `scripts/forge.py`（PEP 723）
- 文件头声明 `# /// script`、`requires-python = ">=3.11"`、`dependencies = ["httpx>=0.27"]`，可直接通过 `uv run skills/aionforge/scripts/forge.py <subcommand>` 执行，无需安装。
- **配置加载**：沿用现有优先级 `进程环境 > 当前目录 .env > skills/aionforge/.env`，支持全部现有多供应商协议：
  - `edits_multipart`（OpenAI 官方 / 兼容网关 `image` / `image[]`）
  - `edits_json`（xAI / JSON base64 兼容网关）
  - `gemini_generate_content`（Gemini 原生，支持 `imageConfig.aspectRatio`）
  - `dashscope_async`（阿里云百炼异步任务）
  - 统一保留指数退避重试机制（`429` / `5xx` / 网络抖动）。
- **仅 3 个子命令**：
  1. `doctor`：检测已激活的供应商、模型、协议与配置状态，返回结构化 JSON。
  2. `catalog [--style <id>]`：自动扫描 `assets/factory/`，返回所有款式元数据、可用颜色列表与 `front`/`back` 绝对路径 JSON。
  3. `edit --ref <img1> [--ref <img2> ...] --prompt <text> --out <path> [--aspect 1:1|2:3] [--backup-dir <dir>]`：调用图片模型执行多图参考重绘并保存；若目标文件已存在，覆盖前先备份到 `output/<slug>/.tmp/`，避免覆盖坏图无法回溯。

### 2.3 双输入模式与「思考 → 事实锁定 → 生成 → 检查」四步闭环

`SKILL.md` 严格规定每套商品执行以下四步，并向模型讲清楚每一步背后的原因（防止版型漂移、衣服走样、印花文字变形）：

1. **思考（Think）**：
   - 运行 `forge.py catalog` 获取内置工厂实拍款式与颜色。
   - 看图分析用户输入，识别模式：
     - **模式 A（印花图输入）**：提取印花主题、文字/图形元素、判断适合印在正面还是背面（背面大印花可配左胸小标）、匹配内置款式与颜色。
     - **模式 B（参考成衣图 / 竞品图 / 旧图输入）**：吸收其构图、印花风格或氛围，但**明确舍弃原图的衣服版型/袖口/底色**，强制替换为内置工厂实拍底图。
   - 若用户额外提供了模特参考图，记为锁脸模特；未提供则由 AI 自动生成自然实拍女模特。
   - 若款式、颜色或正反面归属存在歧义，向用户简短确认一次；明确时直接推进。

2. **事实锁定（Lock）**：
   - 在 `output/<slug>/` 写入极简 `meta.json`（只锁核心事实，供生成自查与 `pdd-helper` 自动识别）：
     ```json
     {
       "slug": "wild-soul",
       "product_name": "短袖T恤",
       "style": "short",
       "pdd_profile": "短袖",
       "mode": "print | reference",
       "colors": ["白", "黑", "白灰", "浅灰"],
       "hero_color": "白",
       "print_placement": "front | back | both",
       "has_back_print": false,
       "print_keywords": ["美式复古", "字母印花"],
       "model_ref": null
     }
     ```
   - 锁定参考图角色隔离规则：
     - 工厂实拍底图 = 唯一版型/袖口/领口/底色真相源；
     - 已通过质检的 `bg_white/` = 后续模特主图与 `2:3` 长图的唯一衣服真相源。

3. **生成（Generate）**（严格按依赖顺序出图，绝不跳步）：
   - **第 1 步 `bg_white/`（白底实拍商品图，兼作 SKU 图与 1:1 白底辅助图）**：
     - 对每个颜色生成 `bg_white/<style>-<color>.png`（若有背面印花则同时生成 `bg_white/<style>-<color>-back.png`）。
     - 参考图：`[内置工厂实拍底图, 用户印花图或参考图]`，`--aspect 1:1`。
   - **第 2 步 `main/`（1:1 模特主图）**：
     - 基于**已过检的** `bg_white/` 生成 `main/<style>-<color>-hero.png`（主推色可按需派生多姿势图）。
     - 参考图：`[对应颜色 bg_white/]`（用户提供模特图时追加 `[模特图]` 锁脸），`--aspect 1:1`。
     - Prompt 强制衣服 100% 沿用 `bg_white/`，杜绝沿用模特原衣或改变袖长/领型/印花比例。
   - **第 3 步 `auxiliary/`（1 张 `2:3` 竖版拼多多商品长图）**：
     - 生成 `auxiliary/<style>-long.png`。
     - 参考图：`[主推色 main/ 模特主图, 对应 bg_white/]`，`--aspect 2:3`。
     - 不再单独生成 `1:1` 白底辅助图与详情图（由 `pdd-helper` 复用 `bg_white/` 与通用详情图/主图完成）。

4. **检查（Verify）**：
   - 每完成一个子步骤立刻**逐张看图质检**（不等全部出完才查）：
     - `bg_white/`：纯白背景、袖口/领型/版型/颜色严格对齐工厂实拍、印花清晰无错字变形、深浅色对比清晰。
     - `main/`：衣服款式/印花/袖长与 `bg_white/` 100% 一致、模特自然无肢体畸变、无水印文字。
     - `auxiliary/`：`2:3` 竖版比例、单人正面居中、自然背景、无牛皮癣贴纸文字、模特与主图一致。
   - 不合格单张立即调整 Prompt 重生（最多重试 2 次；仍不合格向用户报告由用户拍板）。
   - 全部通过后输出交付清单，并提示调用 `/pdd-helper` 完成拼多多上架。

---

## 3. `skills/pdd-helper/` 详细设计

### 3.1 目录结构（遵循 Skill 规范，无 `pyproject.toml`）

```text
skills/pdd-helper/
├── SKILL.md                      # name: pdd-helper，<500 行，清晰触发描述与 5 步上架流
├── assets/
│   └── detail/                   # 内置通用详情图目录（用户放入图片即自动生效）
│       ├── common/               # 全款式通用详情图（按文件名排序）
│       ├── short/                # 可选：短袖专属通用详情图
│       ├── long/                 # 可选：长袖专属通用详情图
│       └── README.md             # 放置规范与命名排序说明
├── references/
│   ├── default-config.json       # 短袖/长袖属性母版、热搜词库、模板、价格、detail_mode 默认值
│   ├── pdd-rules.md              # 拼多多图片与文案合规规则
│   └── pdd-mms-flow.md           # 拼多多商家后台 CDP 自动化操作流
└── scripts/
    ├── pdd_prepare.py            # 自包含 PEP 723（pillow），检测/裁剪/详情图策略/标题生成
    ├── pdd_cdp_publish.py        # 自包含 PEP 723（websockets），CDP 长连接上传（含详情图）与上架
    └── tests/
        ├── test_pdd_prepare.py
        └── test_pdd_cdp_publish.py
```

### 3.2 内置通用详情图与 3 种详情图策略
- 在 `references/default-config.json` 新增顶级配置项 `"detail_mode": "both"`（可选值 `"both"` | `"common"` | `"main"`）。
- `pdd_prepare.py prepare` 新增 CLI 参数：
  - `--detail-mode {both,common,main}`（优先级：CLI 参数 > `default-config.json` > 默认 `both`）
  - `--common-detail-dir <path>`（默认指向 `skills/pdd-helper/assets/detail/`）
- **通用详情图扫描规则**：
  - 自动读取 `assets/detail/common/` 下全部图片（按文件名排序），再追加对应款式目录（`short/` 或 `long/`，根据 `profile` 映射：`短袖 -> short`，`长袖 -> long`）下的图片。
- **详情图拼装规则**：
  - 若工作区自身存在 `detail/` 专属图，始终排在最前保留，不丢弃用户手工素材；
  - `main`：仅使用生成的 `main/` 主图作为详情图；
  - `common`：仅使用内置通用详情图；若内置目录为空，打印明确提示并自动回退为使用 `main/` 主图，防止上架详情为空；
  - `both`（默认）：先排 `main/` 主图，再追加内置通用详情图（按路径去重）；若内置目录为空则自然只包含 `main/` 主图。
- 所有详情图统一缩放至 `750px` 宽（超过 `1500px` 纵向自动切分）写入 `pdd_ready/03_detail/`，并把最终顺序列表写入 `pdd_listing.json` 的 `detail_images` 字段与 `detail_mode` 字段。

### 3.3 对接极简 `aionforge` 产物（去旧耦合）
- **`meta.json` 优先读取**：`pdd_prepare.py` 优先读取 `output/<slug>/meta.json` 获取 `product_name`、`pdd_profile`、`has_back_print`、`print_keywords`、`slug`；若不存在，向后兼容回退到旧版 `.forge/products/*/facts.json`。
- **白底图与 SKU 图复用**：
  - `bg_white/` 正面图（不含 `-back`）自动生成 `04_sku/` 颜色预览图和 `02_white_bg/`；
  - `white_bg_image` 优先取 `05_auxiliary/*-white`，不存在时自动复用 `02_white_bg/` 首张正面图（已满足极简快上需求）。
- **清理旧阶段 5 耦合**：`pdd-helper/SKILL.md` 移除调用旧 `aionforge-auxiliary` 的说明；检测若缺少 `auxiliary/*-long` 长图，仅提示用户可让 `aionforge` 补生成一张 `2:3` 长图或直接跳过继续上架。
- **统一 PEP 723 命令调用**：文档与脚本全部改为直接 `uv run skills/pdd-helper/scripts/pdd_prepare.py ...` 和 `uv run skills/pdd-helper/scripts/pdd_cdp_publish.py ...`（在 `pdd_cdp_publish.py` 顶部补全 `# /// script` 依赖声明 `websockets>=12.0`）。

### 3.4 补齐 `pdd_cdp_publish.py` 详情图上传
- 新增 `_upload_detail_images(cdp, detail_images)` 辅助函数：
  - 在商品信息页（第二步）定位「商品详情 / 图文详情」区域的上传按钮或 `input[type="file"]` 控件（与主图、辅助图、SKU 预览图控件明确区分，按区块标题关键字匹配 `商品详情` / `详情图` / `图文详情`）。
  - 通过 `DOM.setFileInputFiles` 批量上传 `listing["detail_images"]`（最多 20 张，符合拼多多限制），并在日志中输出 `商品详情图上传: 成功 N 张 / SKIP`。
  - 上传顺序放在「选择邮费模板」之后、「保存草稿或正式上架」之前（与拼多多商家后台页面从上到下的表单顺序一致），失败不阻塞草稿保存但明确打印原因供排查。

---

## 4. 错误处理与测试策略

### 4.1 关键容错
- **生图失败保护**：`forge.py edit` 覆盖同名文件前先备份到 `.tmp/`；网络或 API 429/5xx 自动指数退避重试；返回错误时输出明确退出码和错误信息，绝不静默产出损坏图片。
- **内置素材为空保护**：`forge.py catalog` 缺文件时明确报错；`pdd_prepare.py` 遇到 `assets/detail/` 为空时在 `common` 模式下自动降级用 `main/` 主图并输出警告。
- **上架安全门槛**：`pdd-helper` 默认只保存草稿（`--mode draft`），正式上架必须经用户明确确认并传 `--mode publish --confirm-publish`；模板或价格缺失时暂停并询问用户。

### 4.2 自动化测试范围
1. `skills/aionforge/scripts/tests/test_forge.py`：
   - 内置工厂实拍 `catalog` 扫描（覆盖 `short` 4色正反面、`long` 6色正反面及新增款式目录自动发现）
   - `.env` 多级加载优先级与多供应商协议路由（`edits_multipart` / `edits_json` / `gemini_generate_content` / `dashscope_async`）
   - `edit` 多图请求构造、`aspect` 参数透传、覆盖前备份与重试行为
   - Skill 规范自检（两个 Skill 的 frontmatter、`<500` 行约束、无 `pyproject.toml`、无旧子 Skill 残留、`.agents/skills/` 软链正确）
2. `skills/pdd-helper/scripts/tests/test_pdd_prepare.py`：
   - 保留现有全部测试并新增：`meta.json` 读取、`both`/`common`/`main` 三种详情图模式、按款式追加 `assets/detail/<style>/`、内置通用目录为空时的安全降级、`bg_white` 自动复用为白底辅助图与 SKU 图。
3. `skills/pdd-helper/scripts/tests/test_pdd_cdp_publish.py`：
   - 保留现有全部测试并新增：`_upload_detail_images` 的文件过滤、上限截断（20 张）与 CDP 定位调用测试。

所有测试均无需 `pyproject.toml`，统一使用 `uv run --with pytest --with httpx --with pillow --with websockets python -m pytest skills/aionforge/scripts/tests skills/pdd-helper/scripts/tests` 一键验证，并用 `uv run --with ruff ruff check skills/aionforge/scripts skills/pdd-helper/scripts` 验证代码规范。
