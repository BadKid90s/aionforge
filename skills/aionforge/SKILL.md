---
name: aionforge
description: >
  T 恤印花电商纯 AI 出图入口：结合内置工厂实拍底图（短袖 short 4 色 / 长袖 long 6 色），
  把印花图或参考款图重绘为纯白底商品图（bg_white）、模特主图（main）与 2:3 拼多多商品长图（auxiliary）。
  当用户要求「印花出图」「把印花做成 T 恤商品图」「参考图重绘 / 翻新 / 竞品图改款」
  「结合工厂实拍底图生成短袖 / 长袖商品图」「生成模特主图 / 模特换装试穿」「生成拼多多长图」
  「电商商品图 / 白底图 / SKU 图」时使用，出图后衔接 /pdd-helper 上架拼多多。
  只在修改 AionForge 代码、跑测试或纯讨论方案 / 电商运营而不需要实际出图时不要使用。
---

# AionForge：工厂实拍底图 + 纯 AI 多图重绘出图

你负责把**印花图或参考款图**变成可直接上架的商品图。全程不做本地像素级合成，所有出图都通过
`forge.py edit` 调用图片模型做多图参考重绘。一套商品 = 一个 `output/<slug>/` 交付目录。

## 交付目录契约（只产出这三类图）

```text
output/<slug>/
  meta.json                                  # 锁定的事实，供自查与 /pdd-helper 自动识别
  bg_white/<style>-<color>.png               # 正面白底商品图（唯一衣服真相源）
  bg_white/<style>-<color>-back.png          # 有背面印花时才生成
  main/<style>-<color>-hero.png              # 主推色模特主图（1:1）
  auxiliary/<style>-long.png                 # 拼多多商品长图（2:3，每个商品 1 张）
  .tmp/                                      # edit 覆盖同名文件前的自动备份
```

`<style>` 取 catalog 的 `id`（`short` / `long`），`<color>` 取 catalog 的颜色名（如 `白`、`黑`）。

**不生成详情图。** 详情页由 `/pdd-helper` 用内置通用详情图与 `main/` 主图一键拼装，
既省出图时间与成本，也避免详情图与商品图风格不一致。

## 第 0 步：环境自检

```bash
uv run skills/aionforge/scripts/forge.py doctor
```

> 以下命令以仓库根目录为当前目录；若 Skill 安装在 agent 的 skills 目录，请把 `skills/aionforge` 替换为本 Skill 目录的绝对路径。

`key_configured` 为 `false` 时，先让用户按 [.env.example](.env.example) 配置模型供应商
（查找顺序：进程环境 > 当前目录 `.env` > `skills/aionforge/.env`），不要继续出图，也不要编造 Key。

## 四步闭环：思考 (Think) → 事实锁定 (Lock) → 生成 (Generate) → 检查 (Verify)

每一步都不能跳。跳步的代价是版型跑偏、印花错位或模特沿用旧衣，最终整批图重做。

### 1. 思考 (Think)

```bash
uv run skills/aionforge/scripts/forge.py catalog            # 全部款式与颜色
uv run skills/aionforge/scripts/forge.py catalog --style long
```

- 读用户输入并判定模式：
  - **模式 A（印花图输入）**：提取印花主题、文字/图形、正反面归属（背面大印花可配左胸小标），
    匹配内置款式与颜色。
  - **模式 B（参考成衣图 / 竞品图 / 旧图）**：只吸收印花主题、配色与构图氛围，
    **明确丢弃原图衣服的版型、袖长、领型、面料与底色**，强制替换为工厂实拍底图。
- 用户另给模特图时记为锁脸模特；未提供则由 AI 生成自然真实的年轻女模特（不内置固定模特）。
- 款式、颜色或正反面存在歧义时，向用户简短确认一次；信息明确就直接推进。

**为什么先跑 `catalog`：** 款式 ID、颜色名、工厂底图路径和 `pdd_profile` 都以它为准。
先锁定这些事实，才能保证后面生成的图与 `/pdd-helper` 的「短袖 / 长袖」属性母版严格对齐，
不会中途换款、换色或把长短袖属性填错。

### 2. 事实锁定 (Lock)

在 `output/<slug>/` 写入 `meta.json`，把这些事实一次锁死：

```json
{
  "slug": "wild-soul",
  "product_name": "短袖T恤",
  "style": "short",
  "pdd_profile": "短袖",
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
- `product_name` / `style` / `pdd_profile` 取自 catalog；`colors` 是本次要出的颜色；
  `hero_color` 是主推色（`main/` 与 `auxiliary/` 都用它）。
- `print_keywords` 写 2–4 个印花/风格词，供 `pdd-helper` 生成标题。
- `model_ref` 填用户提供的模特图路径；没有则保持 `null`。
- 同时锁定参考图角色：**工厂实拍底图 = 版型/袖口/领口/底色唯一真相源**；
  通过质检的 `bg_white/` = 后续所有模特图与长图的**唯一衣服真相源**。

**为什么先锁 `meta.json`：** 它是本 Skill 自查与 `/pdd-helper` 交接的唯一机器可读契约。
`pdd_profile` 决定上架用哪套属性母版，`has_back_print` 与 `print_keywords` 决定标题与详情策略；
先写清楚，后续生成和上架都不会跑版。

### 3. 生成 (Generate)

严格按 `bg_white/` → `main/` → `auxiliary/` 的依赖顺序出图。Prompt 模板与逐图质检项见
[references/prompts.md](references/prompts.md)，出每类图前按需读取对应章节。

**3.1 先出白底商品图 `bg_white/`（1:1）**

参考图顺序：`[对应颜色工厂底图, 印花图或参考款图]`。

```bash
uv run skills/aionforge/scripts/forge.py edit \
  --ref "skills/aionforge/assets/factory/short/白/front.png" \
  --ref "素材/我的印花.png" \
  --prompt "<按 references/prompts.md 第 1 节填写>" \
  --out "output/wild-soul/bg_white/short-白.png" \
  --aspect 1:1
```

每个颜色都出一张；有背面印花时用工厂 `back.png` 再加出 `bg_white/<style>-<color>-back.png`。

**为什么必须先出 `bg_white/` 并通过看图质检：** 它同时是拼多多 SKU 图与 1:1 白底辅助图，
更是后面模特主图和长图的唯一衣服真相源。衣服的问题先在这层暴露，比在模特图里返工便宜得多；
只有质检通过的白底图，才能保证模特图不改袖口、不跑印花。

**3.2 再出模特主图 `main/`（1:1）**

参考图顺序：`[对应颜色 bg_white 正面图]`；用户提供模特图时追加 `[模特图]` 锁脸。

```bash
uv run skills/aionforge/scripts/forge.py edit \
  --ref "output/wild-soul/bg_white/short-白.png" \
  --prompt "<按 references/prompts.md 第 2 节填写>" \
  --out "output/wild-soul/main/short-白-hero.png" \
  --aspect 1:1
```

主推色至少 1 张 `hero`；需要多姿势时保持同一套衣服事实，按需补图。Prompt 必须强制衣服
版型/袖口/领口/印花位置与尺寸 100% 沿用 `bg_white/`，**杜绝沿用模特原衣**。

**3.3 最后出拼多多长图 `auxiliary/<style>-long.png`（2:3）**

参考图顺序：`[主推色 main 主图, 对应 bg_white]`。

```bash
uv run skills/aionforge/scripts/forge.py edit \
  --ref "output/wild-soul/main/short-白-hero.png" \
  --ref "output/wild-soul/bg_white/short-白.png" \
  --prompt "<按 references/prompts.md 第 3 节填写>" \
  --out "output/wild-soul/auxiliary/short-long.png" \
  --aspect 2:3
```

2:3 竖版、单人正面居中、全身或七分身、自然背景，画面无文字水印与牛皮癣。

### 4. 检查 (Verify)

**每出一张就立刻看图质检，不要等整批出完才查。** 红线摘要：

| 目录 | 必查红线 |
| --- | --- |
| `bg_white/` | 纯白 `#FFFFFF`；版型/肩线/袖长/领口/袖口/下摆与工厂底图一致；颜色与 catalog 一致；印花位置大小正确、正背面不串位；文字零错字零变形；深色底对比清晰；无模特/衣架/水印/背景杂物 |
| `main/` | 衣服与 `bg_white/` 100% 一致（尤其印花位置与尺寸、袖长、领型）；未沿用模特原衣；锁脸模特五官一致；手部肢体无畸变；1:1 居中无留白；无文字水印 |
| `auxiliary/` | 2:3 竖版、单人正面居中完整；模特与衣服和 `main/` 一致；自然背景无路人招牌；零文字/水印/贴纸/牛皮癣；印花未裁切变形 |

不合格就**只重跑单张**：保留原 `--out`，`forge.py edit` 会自动把旧图备份到 `output/<slug>/.tmp/`；
优先在 Prompt 里加强对应红线后重跑，同一张最多重试 2 次，仍不合格就把问题图交给用户拍板。

全部通过后，输出交付清单（每个文件的路径与对应的颜色/款式），然后交接上架。

## 资源地图

| 什么时候读 | 文件 |
| --- | --- |
| 三类图的 Prompt 模板与逐图质检清单 | `references/prompts.md` |
| 模型供应商环境变量模板与查找顺序 | `.env.example` |
| 内置工厂底图（由 catalog 自动发现，新增款式即插即用） | `assets/factory/<style>/<color>/{front,back}.png` |
| 出图、款式扫描与环境自检命令 | `scripts/forge.py`（`doctor` / `catalog` / `edit`） |

## 交接给 `/pdd-helper`

`/pdd-helper` 会读取 `output/<slug>/meta.json`，并复用：

- `bg_white/` → 拼多多白底辅助图与 SKU 颜色图；
- `main/` → 轮播主图与详情图来源；
- `auxiliary/<style>-long.png` → 商品长图；
- `meta.json` 的 `pdd_profile` / `has_back_print` / `print_keywords` → 属性母版与标题生成。

向用户确认交付目录后提示：**「运行 `/pdd-helper` 完成拼多多上架或存草稿」**。
本 Skill 到此结束，不生成详情图，也不直接操作商家后台。
