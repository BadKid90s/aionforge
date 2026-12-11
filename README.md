# AionForge

女装电商 AI 出图 + 拼多多自动上架插件。整套流程只有 **2 个 Skill**：

- **`aionforge`**：内置工厂实拍底图的**纯 AI 重绘生图**。把印花图或参考款图交给 Agent，它会严格遵循 **「思考 → 事实锁定 → 生成 → 检查」** 闭环，用内置的短袖 / 长袖工厂实拍底图，重绘出白底商品图（`bg_white`）与模特主图（`main`）。它只产通用商品图，不感知任何平台规范。
- **`pdd-helper`**：拼多多专属环节。基于 `main/` 与 `bg_white/` 生成拼多多专属 `2:3` 商品长图（`auxiliary`），按拼多多规范做合规检测与尺寸适配，生成高权重标题，再通过 CDP 浏览器自动化把主图、白底辅助图、商品长图、SKU 图与**内置通用详情图**一键上传，保存到草稿箱或正式上架。

两个 Skill 的脚本都是普通 python 脚本，依赖写在文件头的 [PEP 723](https://peps.python.org/pep-0723/) 块里作声明，
用 `pip install` 装一次即可直接运行，不需要 `pyproject.toml`、虚拟环境或额外包管理器。

支持 **Claude Code**、**Codex**、**Cursor**、**Gemini CLI**、**Grok Build**，以及其他支持 Agent Skills 的工具。

## 快速开始

### 1. 安装依赖

脚本只需要三个常见库，用你平时的 python 装一次就行：

```bash
pip install httpx pillow websockets
```

| 依赖 | 用于 |
| --- | --- |
| `httpx` | `aionforge` 调图片模型；`pdd-helper` 生成长图时复用它的出图脚本 |
| `pillow` | `pdd-helper` 的合规检测、尺寸适配与长图校正 |
| `websockets` | `pdd-helper` 的 CDP 浏览器自动化上架 |

### 2. 安装插件

**通用方式（推荐）**：一条命令装到本机所有支持 Skills 的 Agent（Claude Code、Codex、Cursor、Gemini CLI、OpenCode 等 70+ 种），需要 Node.js：

```bash
npx skills add BadKid90s/aionforge -g
```

`-g` 装到用户目录，所有项目都能用；去掉则只装到当前项目。只装给某个 Agent 用 `-a claude-code`。

也可以用各平台自己的插件系统安装：

**Claude Code**（在 Claude Code 对话框里输入）

```
/plugin marketplace add BadKid90s/aionforge
/plugin install aionforge@aionforge
```

**Grok Build**

```bash
grok plugin install BadKid90s/aionforge
```

**Codex / ChatGPT 桌面版**

```bash
codex plugin marketplace add BadKid90s/aionforge
```

然后在 Codex 的 `/plugins`（或 ChatGPT 桌面版的 Plugins）里安装 `aionforge`。

**Cursor**：用上面的通用方式 `npx skills add BadKid90s/aionforge -g -a cursor`。

**Gemini CLI**

```bash
gemini extensions install https://github.com/BadKid90s/aionforge
```

> 其他 Agent：从 [Releases](https://github.com/BadKid90s/aionforge/releases) 下载 `skills.zip`，解压到 Agent 的 skills 目录（如 `~/.claude/skills/`），会得到 `aionforge` 与 `pdd-helper` 两个 Skill。

### 3. 配置图片模型 Key

至少配一个。一等供应商用各自的 Key + 可选 Base URL；其余 OpenAI 兼容网关走通用三件套。

| 供应商 | Key | Base URL（可选） | 默认模型 |
| --- | --- | --- | --- |
| xAI Grok | `XAI_API_KEY` | `XAI_BASE_URL` | `grok-imagine-image-2.0` |
| OpenAI | `OPENAI_API_KEY` | `OPENAI_BASE_URL` | `gpt-image-2.5-sunburst` |
| Google Gemini | `GEMINI_API_KEY` | `GOOGLE_GEMINI_BASE_URL` | `gemini-3-pro-image` |
| 阿里通义万相 | `DASHSCOPE_API_KEY` | `DASHSCOPE_BASE_URL` | `wanx2.1-imageedit` |
| 火山引擎豆包 | `ARK_API_KEY` | `ARK_BASE_URL` | `seedream-4.0` |
| 腾讯混元 | `HUNYUAN_API_KEY` | `HUNYUAN_BASE_URL` | `hy-image-v3` |
| 百度千帆 | `QIANFAN_API_KEY` | `QIANFAN_BASE_URL` | `ernie-image` |
| 其它 OpenAI 兼容 | `AIONFORGE_API_KEY` | `AIONFORGE_API_BASE` | `AIONFORGE_IMAGE_MODEL` |

两套写法：

```bash
# 一等（例：阿里）
DASHSCOPE_API_KEY=...
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/api/v1
AIONFORGE_IMAGE_MODEL=wanx2.1-imageedit

# 通用 OpenAI 兼容
AIONFORGE_API_BASE=https://xxx/v1
AIONFORGE_API_KEY=...
AIONFORGE_IMAGE_MODEL=模型名
```

硅基流动、智谱、MiniMax 以及任意中转站只用第二套。

**方式 A：写进 shell 配置（推荐，所有项目通用）**

```bash
echo 'export XAI_API_KEY=xai-你的key' >> ~/.zshrc   # bash 用户写 ~/.bashrc
source ~/.zshrc
```

改完要**重启 Agent**（Claude Code / Grok / Codex），新开的进程才能读到。

**方式 B：在工作目录放 `.env`（只对这个目录生效）**

在你打算出图的目录新建 `.env`：

```bash
XAI_API_KEY=xai-你的key
```

完整模板见 [`skills/aionforge/.env.example`](skills/aionforge/.env.example)。别把 `.env` 提交到 git。

> 配了多个 Key 时按 Grok > OpenAI > Gemini > 通义万相 > 豆包 > 混元 > 千帆 的顺序自动选；都没有一等 Key、且同时配了 `AIONFORGE_API_BASE` + `AIONFORGE_API_KEY` 时才走其它 OpenAI 兼容网关。换模型用 `AIONFORGE_IMAGE_MODEL`。

### 4. 开始出图

在放素材的目录启动 Agent，先说：

```
帮我检查一下 aionforge 的环境
```

Agent 会跑 `forge.py doctor`，Key 通过就可以用了。然后把印花图或参考款图拖进对话框：

- 「把这批印花做成短袖 T 恤的白底商品图和模特主图」
- 「参考这张竞品图，用工厂实拍底图重绘成纯白底商品图，不要照搬原图版型」
- 「保留这个模特的脸，用刚才的 T 恤商品图生成主图」

出图完成后接着上架（`pdd-helper` 会先生成拼多多专属 `2:3` 商品长图，再导出素材并上传）：

```
运行 /pdd-helper 把这套图存到拼多多草稿箱
```

## 内置素材

### 工厂实拍底图 `skills/aionforge/assets/factory/`

- `short/`：短袖 4 色（白 / 黑 / 白灰 / 浅灰）
- `long/`：长袖 6 色（白 / 黑 / 白灰 / 浅灰 / 深灰 / 藏青）

每个颜色都有 `front.png` / `back.png` 两张实拍，共 20 张。它们是**版型、袖口、领口、底色的唯一真相源**。新增款式只需在 `assets/factory/<style>/<color>/` 放入 `front.png` / `back.png` 与可选的 `catalog.json`，`forge.py catalog` 会自动发现。

### 通用详情图 `skills/pdd-helper/assets/detail/`

- `common/`：全款式共用的通用详情图（面料实拍、工艺细节、洗护说明、品质保障等）；默认留空，可自行放图
- `short/`：短袖款式追加，已内置 6 张（`01.png`–`06.png`）
- `long/`：长袖款式追加，已内置 6 张（`01.jpg`–`06.jpg`）

对应款式目录与 `common/` 都为空时，`pdd_prepare.py` 会自动回退用 `main/` 主图填充；若 `main/` 也没有图，详情图将为空。

## 输出目录

一个商品 = 一个 `output/<slug>/` 交付目录：

```text
output/
  wild-soul/
    meta.json                         # 锁定的事实，供自查与 pdd-helper 自动识别
    bg_white/
      short-白.png                    # 正面白底商品图（唯一衣服真相源）
      short-白-back.png               # 有背面印花时才生成
      short-黑.png
    main/
      short-白-hero.png               # 模特主图（1:1）
    auxiliary/
      short-long.png                  # 拼多多专属商品长图（2:3，由 pdd-helper 生成）
    .tmp/                             # 同名覆盖前的自动备份
```

- `bg_white` 是重绘后的纯白底商品图，也是后续模特图与商品长图的唯一衣服真相源；`-back` 是背面商品图。
- `main` 是模特主图，拼多多轮播主图与详情图来源。
- `auxiliary/<style>-long.png` 是 `2:3` 拼多多专属商品长图，**由 `pdd-helper` 生成**，`aionforge` 不产出。
- 同名重跑会覆盖成品，旧图自动进 `.tmp/`。

上架时 `pdd-helper` 会导出到 `output/<slug>/pdd_ready/`：

```text
pdd_ready/
  01_main/           # 800×800 轮播主图（全部导出，上架最多上传 10 张）
  02_white_bg/       # 纯白 800×800 白底图
  03_detail/         # 统一 750px 宽详情图（超 1500px 自动切分）
  04_sku/            # 800×800 SKU 图
  05_auxiliary/      # 镜像工作区 auxiliary/（通常只有 2:3 长图；1:1 白底图来自 02_white_bg/）
  pdd_manifest.json
  pdd_attributes.json
  pdd_listing.json   # 上架数据包（标题、属性、价格、图片列表）
```

## 两个 Skill 的分工

| Skill | 职责 | 产出 |
| --- | --- | --- |
| `aionforge` | 读印花 / 参考款图，锁事实，用工厂实拍底图纯 AI 重绘 | `meta.json`、`bg_white/`、`main/` |
| `pdd-helper` | 拼多多专属长图生成、合规检测、尺寸适配、标题生成、上架参数确认、CDP 自动上传 | `auxiliary/`、`pdd_ready/`、草稿箱或正式上架 |

依赖是单向的：`pdd-helper` 读 `aionforge` 的产物，`aionforge` 完全不知道拼多多的存在。

`aionforge` 不生成详情图，也不直接操作商家后台；详情页由 `pdd-helper` 用内置通用详情图与 `main/` 主图一键拼装。

## 拼多多详情图策略

`pdd_prepare.py prepare` 用 `--detail-mode {both,common,main}` 控制详情图来源，默认读取 `references/default-config.json` 顶层 `detail_mode`（默认 `both`）：

| 模式 | 取图来源 |
| --- | --- |
| `both`（默认） | 工作区 `detail/` + `main/` 主图 + 内置通用详情图（按解析路径去重） |
| `common` | 工作区 `detail/` + 内置通用详情图；两者都空时回退 `main/` 主图 |
| `main` | 工作区 `detail/` + `main/` 主图 |

详情图统一缩放到 `750px` 宽，单张超过 `1500px` 自动纵向切分，上架时最多上传 20 张。

### 配置文件格式

`skills/pdd-helper/references/default-config.json` 用**标准 JSON + 英文结构 key**：

- `profiles.long` / `profiles.short`：分别对应长袖、短袖；里面是 `size_template`、`shipping_template`、
  `group_price`、`single_price`、`stock` 与 `attributes`。
- `attributes` 是 `{name, value}` 对象数组，`name` 直接写拼多多后台的中文属性名：
  ```json
  "attributes": [
    { "name": "品牌", "value": "十介美" },
    { "name": "重要袖长", "value": "长袖" }
  ]
  ```
  不需要额外映射表，输出时原样落到 `pdd_attributes.json`。
- `title_hot_keywords.themes` 与 `title_hot_keywords.long` / `.short`：标题热搜词。

旧版用属性名作 key 的 dict 配置仍然能读，不需要迁移。

## 常见问题

**doctor 提示没有可用 Key**：Key 没被读到。环境变量方式要重启 Agent；`.env` 方式要确认文件在 Agent 的当前工作目录。

**成品带素材站水印**：换有授权的无水印源文件再跑，不要把带水印的预览图直接上架。

**401 / 403**：Key 无效、过期，或账户没开通图片模型权限。

**提示 ModuleNotFoundError: httpx / PIL / websockets**：依赖没装。执行 `pip install httpx pillow websockets`，注意要装在跑脚本的那个 python 里（`python -c "import sys; print(sys.executable)"` 可以确认是哪个）。

**`python` 命令不存在**：macOS / Linux 上把命令里的 `python` 换成 `python3`。

**中断了想续跑**：告诉 Agent 继续上次的任务，沿用同一个 `output/<slug>/` 目录接着出剩下的图。

**想换商品名 / slug**：换一个新的 `output/<slug>/` 目录重新生成即可。

**上架时提示缺尺码 / 运费模板或价格**：`pdd-helper` 会先读取 `references/default-config.json`；为空时会询问你选择，不会擅自决定。

**更新插件**：`npx skills update`；Claude Code 里 `/plugin marketplace update aionforge`；Grok 用 `grok plugin update aionforge`；Gemini 用 `gemini extensions update aionforge`。

## 进阶

### 全部配置项

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `XAI_BASE_URL` | `https://api.x.ai/v1` | xAI 接口地址 |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI 接口地址 |
| `GOOGLE_GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta` | Gemini 接口地址 |
| `DASHSCOPE_BASE_URL` | `https://dashscope.aliyuncs.com/api/v1` | 通义万相接口地址 |
| `ARK_BASE_URL` | `https://ark.cn-beijing.volces.com/api/v3` | 豆包接口地址 |
| `HUNYUAN_BASE_URL` | `https://api.hunyuan.cloud.tencent.com/v1` | 混元接口地址 |
| `QIANFAN_BASE_URL` | `https://qianfan.baidubce.com/v2` | 千帆接口地址 |
| `AIONFORGE_IMAGE_MODEL` | 见上表 | 覆盖默认模型 |
| `AIONFORGE_API_BASE` | — | 其它 OpenAI 兼容网关地址（仅 custom） |
| `AIONFORGE_HTTP_TIMEOUT` | `120` | 图片接口超时秒数 |
| `AIONFORGE_HTTP_RETRIES` | `2` | 断连 / 5xx 自动重试次数 |
| `AIONFORGE_HTTP_BACKOFF` | `2` | 重试退避基数秒数（指数递增） |

读取顺序：进程环境 > 当前目录 `.env` > Skill `.env`。一等供应商的专用 Base 优先于 `AIONFORGE_API_BASE`（后者只用于其它 OpenAI 兼容网关）。

### 脚本命令

Agent 会自动调用，一般不用手动跑。脚本用当前 python 直接执行即可（依赖见「安装依赖」）。
以下命令以仓库根目录为当前目录；若 Skill 安装在 agent 的 skills 目录，请把 `skills/aionforge` / `skills/pdd-helper` 替换为本 Skill 目录的绝对路径。

```bash
# 出图（aionforge）
python skills/aionforge/scripts/forge.py doctor
python skills/aionforge/scripts/forge.py catalog
python skills/aionforge/scripts/forge.py edit --ref <图> --ref <图> --prompt "<提示词>" --out <输出.png> --aspect 1:1
```

| `forge.py` 命令 | 作用 |
| --- | --- |
| `doctor` | 检查当前图片模型供应商配置与工厂素材目录 |
| `catalog` | 列出内置工厂实拍底图款式与颜色 |
| `edit` | 多图参考编辑并落盘，`--aspect` 支持 `1:1` / `2:3` / `3:2` |

```bash
# 上架（pdd-helper）
python skills/pdd-helper/scripts/pdd_prepare.py check <工作区或图片目录>
python skills/pdd-helper/scripts/pdd_prepare.py prepare <工作区或图片目录>
python skills/pdd-helper/scripts/pdd_prepare.py generate-title <工作区目录>
python skills/pdd-helper/scripts/pdd_prepare.py check-title "<最终标题>"
python skills/pdd-helper/scripts/pdd_cdp_publish.py check-cdp
python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --mode draft
```

详细流程见 [`skills/aionforge/SKILL.md`](skills/aionforge/SKILL.md) 与 [`skills/pdd-helper/SKILL.md`](skills/pdd-helper/SKILL.md)。

### 项目结构

```text
.claude-plugin/
  plugin.json             # Claude Code / Grok Build 插件清单
  marketplace.json        # 插件市场目录
.codex-plugin/
  plugin.json             # Codex 插件清单
.agents/skills/
  aionforge -> ../../skills/aionforge
  pdd-helper -> ../../skills/pdd-helper
plugin.json               # 通用 Agent Plugins 清单
.cursor-plugin/
  plugin.json             # Cursor 插件清单（上架 Cursor 市场用）
gemini-extension.json     # Gemini CLI 扩展清单，上下文入口 GEMINI.md
scripts/
  pre-commit              # 提交前 Ruff 检查
  bump-version.sh         # 统一修改版本号
skills/
  aionforge/
    SKILL.md              # 入口：四步闭环 + Prompt 与质检
    .env.example
    assets/factory/       # 内置工厂实拍底图（short / long）
    references/prompts.md # 白底图 / 主图 Prompt 模板与质检清单
    scripts/forge.py      # doctor / catalog / edit（PEP 723）
  pdd-helper/
    SKILL.md              # 拼多多上架六步流程
    assets/detail/        # 内置通用详情图（common / short / long）
    references/           # 平台规则、MMS / 通用浏览器上架流程、长图 Prompt、默认配置
    scripts/pdd_prepare.py        # 合规检测 / 适配 / 标题（PEP 723）
    scripts/pdd_long_image.py     # 拼多多专属 2:3 商品长图生成（PEP 723）
    scripts/pdd_cdp_publish.py    # CDP 长连接自动上架（PEP 723）
```

## 开发

```bash
# 全量测试
pip install pytest httpx pillow websockets
python -m pytest skills/aionforge/scripts/tests skills/pdd-helper/scripts/tests -v

# Ruff 规范检查
pip install ruff && ruff check skills/aionforge/scripts skills/pdd-helper/scripts

# 校验 SKILL.md 是否符合 Agent Skills 规范（在仓库根目录）
for d in skills/aionforge skills/pdd-helper; do
  npx -y skills-ref validate "$d"
done
```

发布新版本：

```bash
scripts/bump-version.sh            # 查看各清单当前版本是否一致
scripts/bump-version.sh X.Y.Z      # 统一改版本号
git commit -am "chore: release vX.Y.Z" && git tag -a vX.Y.Z -m vX.Y.Z && git push --follow-tags
git archive --format=zip -o dist/skills.zip HEAD:skills
gh release create vX.Y.Z dist/skills.zip --title vX.Y.Z --generate-notes
```

## License

[MIT](LICENSE)
