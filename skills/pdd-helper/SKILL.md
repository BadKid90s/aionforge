---
name: pdd-helper
description: >
  拼多多（PDD）商品自动上架助手：把 aionforge 产出的白底商品图与模特主图，按拼多多平台规范完成
  合规检测与尺寸适配，生成拼多多专属的 2:3 商品长图，生成高权重标题，并通过 CDP 浏览器自动化把主图、
  白底辅助图、商品长图、SKU 图与内置通用详情图一键上传，保存到草稿箱或正式上架。
  当用户说「上架拼多多」「保存到拼多多草稿箱」「正式上架拼多多」「生成拼多多商品长图」
  「生成拼多多高权重标题」「把主图 / 通用详情图上传到商品详情」「导出拼多多素材」「/pdd-helper」时使用。
  基础白底图与模特主图交给 aionforge；本技能负责拼多多专属素材（商品长图等）与上架全流程。
---

# 拼多多（PDD）商品上架助手

参考 `pdd-helper-studio` 浏览器扩展的拼多多商家后台（`mms.pinduoduo.com`）发布流，把本地已有的
主图、白底图、详情图与 SKU 图完成 **合规检测 → 商品长图生成 → 尺寸适配 → 标题生成 → 上架参数确认 → 浏览器自动上传并保存草稿 / 正式上架**。

- 平台图片与文案规则：[pdd-rules.md](references/pdd-rules.md)
- 商家后台 CDP 浏览器操作流：[pdd-mms-flow.md](references/pdd-mms-flow.md)
- CDP 不可用时的通用浏览器上架流：[browser-flow.md](references/browser-flow.md)
- 商品长图 Prompt 与质检红线：[long-image-prompt.md](references/long-image-prompt.md)
- 默认属性 / 价格 / 标题词库配置：[default-config.json](references/default-config.json)

输入是一个商品工作区 `output/<slug>/`（由 `aionforge` 生成），典型结构：

```text
output/<slug>/
  meta.json                       # 款式 / 袖长 / 颜色 / 印花关键词等锁定事实（优先读取）
  bg_white/<style>-<color>.png    # 白底商品图 → SKU 图与 1:1 白底辅助图
  main/<style>-<color>-hero.png   # 模特主图 → 轮播主图与详情图来源
  auxiliary/<style>-long.png      # 拼多多专属 2:3 商品长图（由本 Skill 生成）
```

> 没有 `meta.json` 时回退读取 `.forge/products/*/facts.json`；两者都没有时按目录名与图片推断。
> `meta.json` 的 `style`（`short` / `long`）决定用「短袖」还是「长袖」属性母版。
> 生成 2:3 商品长图时依赖同级的 `aionforge` Skill（`npx skills add BadKid90s/aionforge` 会一并安装两个 Skill）。

推荐使用 `uv run` 直接运行脚本（均内置 PEP 723 文件头，自动按需安装依赖）；若未安装 `uv`，装一次依赖后把命令里的 `uv run` 换成 `python` 即可：

```bash
pip install pillow websockets httpx
```

- `pillow`：合规检测、尺寸适配与长图校正
- `websockets`：CDP 自动上架
- `httpx`：生成商品长图时复用 `aionforge` 的出图脚本

---

## 第一步：盘点素材与合规检测（Check）

1. 确认目标工作区（如 `output/<slug>/`）或用户指定的图片文件夹，扫描 `main/`、`bg_white/`、
   `detail/`、`sku/`、`auxiliary/`，并读取 `meta.json`（回退 `facts.json`）里的款式、袖长与颜色。
2. **商品长图检查**：若 `auxiliary/*-long.png` 缺失，走下一步生成长图（长图是本 Skill 的产出，
   不再回找 `aionforge`）。用户明确不要长图时可跳过，只影响商品长图位，不影响草稿保存。
3. 运行合规检测：
   ```bash
   python skills/pdd-helper/scripts/pdd_prepare.py check <工作区或图片目录>
   ```
   > 以下命令以仓库根目录为当前目录；若 Skill 安装在 agent 的 skills 目录，请把 `skills/pdd-helper` 替换为本 Skill 目录的绝对路径。
   出现 `FAIL` 项（白底不纯、分辨率 < 480、体积 > 3MB 等）时先提示处理。

## 第二步：生成拼多多专属 2:3 商品长图（Long Image）

商品长图是拼多多专属素材（`800×1200`、`2:3`、单人正面居中、带背景、非合成、无衣架、无牛皮癣），
由本 Skill 基于工作区里已过检的 `main/` 主图 + `bg_white/` 白底图出图，`aionforge` 不参与。

```bash
# 方式 1：先生成 plan.long.json 草稿，Agent 润色后再出图（推荐）
uv run skills/pdd-helper/scripts/pdd_long_image.py plan <工作区>
uv run skills/pdd-helper/scripts/pdd_long_image.py generate --plan <工作区>/plan.long.json

# 方式 2：一步直接生成（参考图自动取 <style>-<hero_color> 的主图与白底图）
uv run skills/pdd-helper/scripts/pdd_long_image.py generate <工作区>

# 只看将要执行的命令与 Prompt，不调用模型
uv run skills/pdd-helper/scripts/pdd_long_image.py generate <工作区> --dry-run

# 单独校验已有长图是否合规
uv run skills/pdd-helper/scripts/pdd_long_image.py check <工作区>
```

- 产出固定落在 `auxiliary/<style>-long.png`；脚本会自动裁切/缩放到 `800×1200`，超 3MB 时降级为高质量 JPG。
- Prompt 与逐图质检红线见 [long-image-prompt.md](references/long-image-prompt.md)；需要换构图或场景时用
  `--framing 全身|七分身|半身`、`--scene "..."`，要整段改写用 `--prompt` / `--prompt-file` 或直接编辑 `plan.long.json`。
- 复用 `aionforge` 的 `forge.py kit run` 出图，因此同样需要配好图片模型 Key 且同级已安装 `aionforge`；缺 Key 时先停下让用户配置，
  不要跳过也不要编造。运行器优先用已装 `httpx` 的 python，找不到时自动回退到 `uv run`，也可用 `--forge-cmd` 覆盖。
- 每出一张立刻看图质检：是否单人正面居中完整、非拼图非合成、模特与衣服和 `main/` 一致、零文字水印牛皮癣。
  不合格只重跑这一张（旧图自动备份到 `.tmp/`），同一张最多重试 2 次。

## 第三步：自动适配并导出上架数据包（Prepare）

```bash
python skills/pdd-helper/scripts/pdd_prepare.py prepare <工作区或图片目录> [--profile 短袖|长袖]
```

导出到 `<目标目录>/pdd_ready/`：

- `01_main/`：`800×800` 轮播主图，导出全部生成的主图；`pdd_listing.json` 上架时最多上传 10 张
- `02_white_bg/`：纯白 `#FFFFFF` `800×800` 白底商品图
- `03_detail/`：统一 `750px` 宽详情图（单张超过 `1500px` 自动纵向切分，最多上传 20 张）
- `04_sku/`：`800×800` SKU 规格图（默认取 `bg_white/` 正面白底图，各颜色一一对应）
- `05_auxiliary/`：镜像工作区 `auxiliary/`（通常只有 `2:3` 长图）；`1:1` 白底图来自 `02_white_bg/` 的 `white_bg_image`
- `pdd_manifest.json`、`pdd_attributes.json`（可独立编辑的属性文件）、`pdd_listing.json`（上架数据包）

属性、价格与标题模板默认读取 [default-config.json](references/default-config.json) 的 `profiles.short` /
`profiles.long` 两套母版；`--profile` 可显式指定，缺省时从 `meta.json` / 商品名自动识别。
配置用标准 JSON + 英文结构 key：`profiles.long` / `profiles.short`，
其中 `attributes` 是 `{name, value}` 对象数组，`name` 直接写拼多多中文属性名（如「品牌」「重要袖长」），
无需映射表；旧版属性名作 key 的 dict 仍兼容。
热搜词库在 `title_hot_keywords.themes` 与 `title_hot_keywords.long` / `.short`。
可用 `--config-file` / `--attributes-file` / `--templates-file` / `--pricing-file` 覆盖。

### 详情图来源与策略

详情图由 `prepare --detail-mode {both,common,main}` 决定，默认取 `references/default-config.json`
顶层 `detail_mode`（默认 `both`）：

| 模式 | 取图来源 |
| --- | --- |
| `both`（默认） | 工作区 `detail/` + 内置通用详情图 + `main/` 主图（先通用详情图再主图，按解析路径去重） |
| `common` | 工作区 `detail/` + 内置通用详情图；两者都空时回退 `main/` 主图 |
| `main` | 工作区 `detail/` + `main/` 主图 |

内置通用详情图放在 `skills/pdd-helper/assets/detail/`：

- `common/`：全款式共用（面料实拍、工艺细节、洗护说明、品质保障等，按文件名字母序读取）；默认留空，可自行放图
- `short/`：短袖款式追加，已内置 6 张（`01.png`–`06.png`）
- `long/`：长袖款式追加，已内置 6 张（`01.jpg`–`06.jpg`）

对应款式目录与 `common/` 都为空时自动回退 `main/` 主图填充并打印警告；若 `main/` 也没有图，详情图将为空。
通用详情图目录可用 `--common-detail-dir` 覆盖，详情策略也可临时用 `--detail-mode` 指定。

## 第四步：生成拼多多高权重标题（Title）

1. `prepare` 已读取 `title_hot_keywords`，按拼多多女装 T 恤双公式生成标题并写入 `pdd_listing.json`
   （`title` 与 `title_candidates`）：
   - **公式 A（高权重核心前置）**：`[核心材质] + [袖长+T恤女] + [年份季节新款] + [版型+领型] + [印花/后背印花] + [热搜风格+热搜卖点+长尾衍生词]`
   - **公式 B（热搜长尾引流）**：`[热搜风格+版型] + [袖长+T恤女] + [季节] + [材质克重] + [领型+印花] + [热搜卖点+场景长尾词]`
   - 内置 ≤ 60 字符（30 汉字）不截断、词根去重、互斥词防护、违禁词过滤与同主题差异化轮换。
2. 需要单独对比候选标题、补印花/卖点词或指定词库时：
   ```bash
   python skills/pdd-helper/scripts/pdd_prepare.py generate-title <工作区目录> --keywords <印花/卖点词>
   ```
   （支持 `--profile 短袖|长袖`、`--formula a|b|all`、`--config-file <路径>`、`--json`）
3. 把公式 A / B 候选展示给用户确认或微调；手动改动标题后先校验再写回：
   ```bash
   python skills/pdd-helper/scripts/pdd_prepare.py check-title "<最终标题>"
   ```

## 第五步：确认上架参数（Lock）

向用户确认关键参数（禁止擅自编造价格或直接正式发布）：

- **上架模式**：`保存到草稿箱`（默认推荐）或 `正式上架`
- **商品标题 & 类目**：确认最终标题与三级类目（如 `女装/女士精品 > T恤 > T恤`）
- **商品属性**：核对 `pdd_listing.json` / `pdd_attributes.json`（默认对齐「素禾优选女装」按长袖/短袖区分的 16 项属性母版）
- **尺码模板 & 运费模板**：优先读取配置；任一项为空时先 `list-templates` 读取页面可选项并询问用户，禁止擅自决定
- **拼单价 & 单买价 & 库存**：优先读取配置；任一价格为空时必须询问用户确认
- **商品辅助图与 SKU**：确认白底图（`white_bg_image`）、商品长图（`long_image`）、颜色列表与 `04_sku/` 预览映射
- **详情图策略**：确认本次用 `both` / `common` / `main` 哪种详情图策略，以及是否已放好 `assets/detail/` 的通用详情图

## 第六步：自动上传与上架（Publish）

用 `pdd_cdp_publish.py` 操作拼多多商家后台。**不扫描安装路径找浏览器**：先查询运行环境中的浏览器，
遵循下面的决策树。详细页面选择器与坑位见 [pdd-mms-flow.md](references/pdd-mms-flow.md)，
手动/任意浏览器照做的通用流程见 [browser-flow.md](references/browser-flow.md)。

### 6.1 确定用哪个浏览器（必须先做）

```bash
python skills/pdd-helper/scripts/pdd_cdp_publish.py list-browsers   # JSON：运行中浏览器 + profile + CDP 端口
python skills/pdd-helper/scripts/pdd_cdp_publish.py launch-cdp      # 查询并复用带 CDP 端口的运行中浏览器
```

按 `launch-cdp` 的输出分三种情况处理：

1. **有带 CDP 端口的运行中浏览器**：脚本直接复用并打印 `已复用运行中的浏览器`，进入 6.2。
2. **有运行中浏览器但都没开 CDP 端口**：脚本打印 `无 CDP 端口`。此时**提示用户**关闭浏览器后用
   原 profile 重启并加 `--remote-debugging-port=9222`（保留登录），或用 `--backend ego` 复用已登录的 Egolite；
   **不要**自己启动新浏览器，也不要换 profile（会丢登录态）。
3. **运行环境没有正在运行的浏览器**（退出码 6，`NEEDS_BROWSER_SELECTION`）：**询问用户**用哪个浏览器
   （Chrome / Edge / Chromium / Brave / Vivaldi / Egolite），拿到答复后再执行
   `launch-cdp --browser <该浏览器的可执行文件路径>` 启动它；不要替用户默认决定。

若浏览器不开放标准 CDP 端口（如已登录的 Egolite），直接用 `--backend ego` 复用其页面级 CDP 通道，
无需 9222 端口，也无需 6.1。

### 6.2 执行上架 / 草稿保存

```bash
# 草稿箱（默认）
python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --mode draft
# 复用已登录的 Egolite
python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --backend ego --mode draft
# 正式上架（必须先取得用户明确确认，且加 --confirm-publish）
python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --mode publish --confirm-publish
# 只校验数据、不操作页面
python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --dry-run
```

未登录时保持连接等待用户扫码，登录后自动续跑。

### 6.3 页面内的操作顺序（脚本按此执行，失败时按此手动接管）

1. **发布页预填**：标题（≤30 汉字/60 字符）→ 上传 `01_main/` 全部轮播主图 →
   核对类目（推荐卡片可能错，例如长袖被推荐成卫衣，需改选 `女装/女士精品 > T恤 > T恤`）→
   点「下一步, 完善商品信息」。
2. **辅助图**：先上传 `white_bg_image`（`02_white_bg/`）与 `long_image`（`auxiliary/` 的 2:3 长图），
   再填属性。按「白底图 / 长图」文字定位输入框，不按索引；新版页面要点「更换 → 本地上传」。
3. **商品属性**：填 `pdd_attributes.json` 的全部属性。排除顶部汇总区（`.local-property-tip`）；
   年份等选项是虚拟列表，要滚内层容器；`重要流行元素` 是多选，勾完要关面板；分批填（4 项/次）避免超时。
4. **颜色分类 + SKU 图**：填 `meta.json` 的 `hero_color`，上传 `04_sku/` 对应预览图。
5. **尺码模板 + 价格库存**：选 `size_template`（如「长袖T恤」，自动勾出 S/M/L/XL/2XL/3XL）→
   逐行填 `stock` / `group_price` / `single_price`（React 重渲染需用原生 setter）。
6. **运费模板**：在「服务与承诺」点「展开修改」→ 选「其他模板」→ 选 `shipping_template`（如「T恤包邮」）。
7. **详情图**：上传 `detail_images`（`03_detail/`，最多 20 张）；失败只打印警告，不中断保存。
8. **保存**：确认错误数为 0，点「保存草稿」，出现「保存成功!」即完成；**不要**点「提交并上架」。
   正式上架仅在用户明确确认后执行。

商品详情图上传失败只打印 `商品详情图上传失败（不影响草稿保存）: ...`，不中断草稿保存。
调试时可加 `--keep-tab` 保留标签页。若 CDP 连接中断，按 6.3 手动接管或走 [browser-flow.md](references/browser-flow.md)。
