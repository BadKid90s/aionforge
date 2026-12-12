---
name: aionforge
description: >
  T 恤印花电商纯 AI 出图入口：结合内置工厂实拍底图（短袖 short 4 色 / 长袖 long 6 色），
  把印花图或参考款图重绘为纯白底商品图（bg_white）与模特主图（main）。
  当用户要求「印花出图」「把印花做成 T 恤商品图」「参考图重绘 / 翻新 / 竞品图改款」
  「结合工厂实拍底图生成短袖 / 长袖商品图」「生成模特主图 / 模特换装试穿」
  「电商商品图 / 白底图 / SKU 图」「给印花图和模特图一键出整套图 / 套图」时使用。
  只在修改 AionForge 代码、跑测试或纯讨论方案 / 电商运营而不需要实际出图时不要使用。
---

# AionForge：工厂实拍底图 + 纯 AI 多图重绘出图

你负责把**印花图或参考款图**变成可直接使用的商品图。全程不做本地像素级合成，所有出图都通过
`forge.py edit` 调用图片模型做多图参考重绘。一套商品 = 一个 `output/<slug>/` 交付目录。

本 Skill 只产通用商品图，**不感知任何销售平台的规范**：平台专属素材（详情图、长图、活动图等）
由下游环节各自生成，不在这里出图。

## 交付目录契约（只产出这两类图）

```text
output/<slug>/
  meta.json                                  # 锁定的事实，供自查与下游读取
  plan.white.json                            # 白底阶段计划草稿与执行状态（Agent 可润色）
  plan.model.json                            # 模特阶段计划草稿与执行状态（Agent 可润色）
  bg_white/<style>-<color>.png               # 正面白底商品图（唯一衣服真相源）
  bg_white/<style>-<color>-back.png          # 有背面印花时才生成
  main/<style>-<color>-hero.png              # 模特主图（1:1；同色多张时为 -hero-1/-hero-2…）
  .tmp/                                      # edit 覆盖同名文件前的自动备份
```

`<style>` 取 catalog 的 `id`（`short` / `long`），`<color>` 取 catalog 的颜色名（如 `白`、`黑`）。

**不生成详情图，也不生成商品长图。** 这两类素材与平台排版强绑定，交给下游环节按目标平台规范生成；
本 Skill 只保证 `bg_white/` 与 `main/` 这两类通用素材干净可靠。

## 一键套图（推荐入口）：`kit plan` → Agent 润色 → `kit run`

用户只给**印花参考图**和**模特参考图**时，用 `forge.py kit` 分两阶段协作：**CLI 负责确定性部分**
（底图路径、参考图顺序、命名、并发出图、备份、状态回写），**Agent 负责视觉理解与规划**
（看印花/模特图、润色每张的 `prompt` 与姿势、逐张质检）。

> 以下命令优先用 `uv run`（脚本自带 PEP 723 文件头，自动装 `httpx`）；没有 `uv` 时先 `pip install httpx`，把 `uv run` 换成 `python`。

**开始前必须问清楚（一次问完，用户已说明的就不再问）：**

1. 款式：短袖 `short` 还是长袖 `long`；
2. 颜色：白底图要出哪些颜色（先跑 `catalog --style <款式>` 列出可选色给用户选），主推色是哪个；
3. 模特图：要几张（N），分配方式（全用主推色 / 轮换多个颜色 / 逐张指定颜色与姿势），以及模特来源——用户自有模特图（`--model-ref`）还是从内置 6 位 18–28 岁女性模特里选（跑 `forge.py models` 展示给用户，用 `--model <id>`）；
4. 印花在正面、背面还是两面都有（印花图能看出来就不问）。

**阶段 1：白底商品图（T 恤 + 印花合成）**

```bash
# 1) 生成草稿 plan.white.json 与 meta.json（不调模型）
uv run skills/aionforge/scripts/forge.py kit plan --stage white \
  --slug wild-soul --style short --colors 白,黑,浅灰 --hero-color 白 \
  --front "素材/我的印花.png" [--back "素材/背面印花.png"] \
  --model-ref "素材/模特.jpg" --keywords 美式复古,字母印花

# 2) Agent 先看印花图，按 references/prompts.md 润色 plan.white.json 里每条 job 的 prompt
#    （补充印花文字、画风、配色细节），再并发执行：
uv run skills/aionforge/scripts/forge.py kit run --plan output/wild-soul/plan.white.json
```

- `--front` / `--back` 至少给一个；只给 `--back` 时正面出素面白底图。参考成衣/竞品图加 `--mode reference`。
- 出完**逐张看图质检**（红线见下文第 4 步）。不合格的张：改 `plan.white.json` 里该条的 `prompt`（或用 `--extra` 追加红线），只重跑该 ID：
  ```bash
  uv run skills/aionforge/scripts/forge.py kit run --plan output/wild-soul/plan.white.json --only white-黑-front
  ```
- **白底图全部过检前不要进入阶段 2。**

**阶段 2：模特上身主图（数量由用户决定）**

```bash
# 全用主推色，N 张自动轮换姿势/景别/场景（可加 --model lin-qing 指定内置模特）
uv run skills/aionforge/scripts/forge.py kit plan --stage model --slug wild-soul --count 4 [--model lin-qing]
# 轮换多个颜色
uv run skills/aionforge/scripts/forge.py kit plan --stage model --slug wild-soul --count 4 --colors 白,黑
# 逐张指定「颜色[:姿势]」（优先于 --count；省略姿势则用预设）
uv run skills/aionforge/scripts/forge.py kit plan --stage model --slug wild-soul \
  --shot "白:正面半身极简棚拍" --shot "黑:全身城市街拍" --shot "浅灰"

# Agent 看模特图并按需润色 plan.model.json 的姿势与 prompt 后执行：
uv run skills/aionforge/scripts/forge.py kit run --plan output/wild-soul/plan.model.json
```

- 模特来源优先级：`--model-ref` > `meta.json` 的 `model_ref` > 内置模特目录锁脸图（`assets/models/<id>/ref.png`）；
  指定 `--model <id>` 时会自动把该模特的年龄、身高体重、脸部特征、发型与性格描述注入 Prompt。
- 参考图自动组装为 `[bg_white 正面, bg_white 背面（有则加）, 模特图（有则加）]`。
- 命名：某色只有 1 张时为 `main/<style>-<color>-hero.png`，多张时为 `-hero-1.png`、`-hero-2.png`…
- `kit run` 默认跳过已 `done` 的任务；传 `--only id1,id2` 可精确重跑指定任务，`--force` 重跑全部，`--dry-run` 仅预览，`--concurrency` 控制并发（默认 3）。
- 两阶段跑完并质检通过后，输出交付清单。下文四步闭环是它的详细原理，也适用于需要逐张手工控制的场景。

## 第 0 步：环境自检

推荐使用 `uv run` 直接运行（脚本自带 PEP 723 文件头会自动安装 `httpx`）；无 `uv` 时先 `pip install httpx` 再用 `python`：

```bash
uv run skills/aionforge/scripts/forge.py doctor
```

> 以下命令以仓库根目录为当前目录；若 Skill 安装在 agent 的 skills 目录，请把 `skills/aionforge` 替换为本 Skill 目录的绝对路径。

`key_configured` 为 `false` 时，先让用户按 [.env.example](.env.example) 配置模型供应商
（查找顺序：进程环境 > 当前目录 `.env` > `~/.config/aionforge/.env` > `skills/aionforge/.env`），不要继续出图，也不要编造 Key。

## 四步闭环：思考 (Think) → 事实锁定 (Lock) → 生成 (Generate) → 检查 (Verify)

每一步都不能跳。跳步的代价是版型跑偏、印花错位或模特沿用旧衣，最终整批图重做。

### 1. 思考 (Think)

```bash
python skills/aionforge/scripts/forge.py catalog            # 全部款式与颜色
python skills/aionforge/scripts/forge.py catalog --style long
```

- 读用户输入并判定模式：
  - **模式 A（印花图输入）**：提取印花主题、文字/图形、正反面归属（背面大印花可配左胸小标），
    匹配内置款式与颜色。
  - **模式 B（参考成衣图 / 竞品图 / 旧图）**：只吸收印花主题、配色与构图氛围，
    **明确丢弃原图衣服的版型、袖长、领型、面料与底色**，强制替换为工厂实拍底图。
- 用户另给模特图时记为锁脸模特；未提供时可先跑 `forge.py models` 让用户从内置 6 位 18–28 岁女性模特档案中选择（`--model <id>`），也可自由生成自然真实的年轻女模特。
- 款式、颜色或正反面存在歧义时，向用户简短确认一次；信息明确就直接推进。

**为什么先跑 `catalog`：** 款式 ID、颜色名与工厂底图路径都以它为准。
先锁定这些事实，才能保证后面出的图与选定的款式、颜色严格对齐，不会中途换款、换色或长短袖搞混。

### 2. 事实锁定 (Lock)

在 `output/<slug>/` 写入 `meta.json`，把这些事实一次锁死：

```json
{
  "slug": "wild-soul",
  "product_name": "短袖T恤",
  "style": "short",
  "mode": "print",
  "colors": ["白", "黑", "白灰", "浅灰"],
  "hero_color": "白",
  "print_placement": "front",
  "has_back_print": false,
  "print_keywords": ["美式复古", "字母印花"],
  "model_ref": null
}
```

`mode` 取 `print` 或 `reference`；`print_placement` 取 `front`、`back` 或 `both`。

- `slug` 用印花主题/设计名生成小写 ASCII 短横线短名（如 `wild-soul`），作为交付目录名。
- `product_name` / `style` 取自 catalog；`colors` 是本次要出的颜色；`hero_color` 是主推色（`main/` 用它）。
- `print_keywords` 写 2–4 个印花/风格词，供下游生成标题与文案。
- `model_ref` 填用户提供的模特图路径；没有则保持 `null`。
- 同时锁定参考图角色：**工厂实拍底图 = 版型/袖口/领口/底色唯一真相源**；
  通过质检的 `bg_white/` = 后续所有模特图的**唯一衣服真相源**。

**为什么先锁 `meta.json`：** 它是本 Skill 自查与下游交接的唯一机器可读契约。
`style` / `colors` / `has_back_print` / `print_keywords` 决定了后续所有派生素材能取到什么事实；
先写清楚，后面无论谁来消费这份产物都不会跑版。

### 3. 生成 (Generate)

严格按 `bg_white/` → `main/` 的依赖顺序出图。Prompt 模板与逐图质检项见
[references/prompts.md](references/prompts.md)，出每类图前按需读取对应章节。

**3.1 先出白底商品图 `bg_white/`（1:1）**

参考图顺序：`[对应颜色工厂底图, 印花图或参考款图]`。

```bash
python skills/aionforge/scripts/forge.py edit \
  --ref "skills/aionforge/assets/factory/short/白/front.png" \
  --ref "素材/我的印花.png" \
  --prompt "<按 references/prompts.md 第 1 节填写>" \
  --out "output/wild-soul/bg_white/short-白.png" \
  --aspect 1:1
```

每个颜色都出一张；有背面印花时用工厂 `back.png` 再加出 `bg_white/<style>-<color>-back.png`。

**为什么必须先出 `bg_white/` 并通过看图质检：** 它是最干净的商品主体素材，
更是后面模特主图的唯一衣服真相源。衣服的问题先在这层暴露，比在模特图里返工便宜得多；
只有质检通过的白底图，才能保证模特图不改袖口、不跑印花。

**3.2 再出模特主图 `main/`（1:1）**

参考图顺序：`[对应颜色 bg_white 正面图]`；用户提供模特图时追加 `[模特图]` 锁脸。

```bash
python skills/aionforge/scripts/forge.py edit \
  --ref "output/wild-soul/bg_white/short-白.png" \
  --prompt "<按 references/prompts.md 第 2 节填写>" \
  --out "output/wild-soul/main/short-白-hero.png" \
  --aspect 1:1
```

主推色至少 1 张 `hero`；需要多姿势时保持同一套衣服事实，按需补图。Prompt 必须强制衣服
版型/袖口/领口/印花位置与尺寸 100% 沿用 `bg_white/`，**杜绝沿用模特原衣**。

到这里本 Skill 的出图就结束了：只交付 `bg_white/` 与 `main/`。平台专属素材（商品长图、详情图、
活动图等）不在本 Skill 范围，交给下游环节按各自平台规范生成。

### 4. 检查 (Verify)

**每出一张就立刻看图质检，不要等整批出完才查。** 红线摘要：

| 目录 | 必查红线 |
| --- | --- |
| `bg_white/` | 纯白 `#FFFFFF`；版型/肩线/袖长/领口/袖口/下摆与工厂底图一致；颜色与 catalog 一致；印花位置大小正确、正背面不串位；文字零错字零变形；深色底对比清晰；无模特/衣架/水印/背景杂物 |
| `main/` | 衣服与 `bg_white/` 100% 一致（尤其印花位置与尺寸、袖长、领型）；未沿用模特原衣；锁脸模特五官一致；手部肢体无畸变；1:1 居中无留白；无文字水印 |

不合格就**只重跑单张**：保留原 `--out`，`forge.py edit` 会自动把旧图备份到 `output/<slug>/.tmp/`；
优先在 Prompt 里加强对应红线后重跑，同一张最多重试 2 次，仍不合格就把问题图交给用户拍板。

全部通过后，输出交付清单（每个文件的路径与对应的颜色/款式），并说明 `output/<slug>/` 可直接交给下游使用。

## 资源地图

| 什么时候读 | 文件 |
| --- | --- |
| 两类图的 Prompt 模板与逐图质检清单 | `references/prompts.md` |
| 模型供应商环境变量模板与查找顺序 | `.env.example` |
| 内置工厂底图（由 catalog 自动发现，新增款式即插即用） | `assets/factory/<style>/<color>/{front,back}.png` |
| 内置女性模特素材库（每位模特独立目录，含档案与可选锁脸照） | `assets/models/<id>/profile.json`、`assets/models/README.md` |
| 出图、款式/模特扫描与环境自检命令 | `scripts/forge.py`（`doctor` / `catalog` / `models` / `edit` / `kit plan` / `kit run`） |

## 交付与下游

`output/<slug>/` 是稳定契约，下游任何环节都可以直接读：

- `meta.json` → `style` / `colors` / `hero_color` / `has_back_print` / `print_keywords` 等锁定事实；
- `bg_white/` → 纯白底商品主体图（含 `-back` 背面图）；
- `main/` → 主推色模特主图。

需要平台专属素材（长图、详情图、上架图等）时，由对应的下游 Skill 自行基于 `bg_white/` 与 `main/`
生成，本 Skill 不感知平台规范，也不直接操作任何后台。
