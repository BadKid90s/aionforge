# 拼多多商家后台（MMS）CDP 长连接上架操作流

本流程参考 `pdd-helper-studio` 浏览器扩展的实测页面流转与选择器，通过 **CDP（Chrome DevTools Protocol）** 接管本地已登录的浏览器，在 `https://mms.pinduoduo.com` 上完成主图、白底图、长图、详情图、SKU 图的上传与保存草稿/正式上架。

**不扫描安装路径查找浏览器**：先从运行环境查询**正在运行**的浏览器进程（`list-browsers`），
有带 CDP 端口的就复用；有浏览器但没端口就提示用户开启；完全没有运行浏览器就询问用户用哪个，
再由 `--browser <路径>` 启动。若浏览器本身不开放 CDP 端口（例如 Egolite 运行时），用 `--backend ego`
复用其已登录页面，通过页面级 CDP 通道执行同一套步骤。

> CDP 端点拉不起来或连接中断时，改用 [browser-flow.md](browser-flow.md) 的通用流程（已实测可完成保存草稿），不要卡住上架任务。

---

## 一、CDP 准备与检测（支持 macOS / Linux / Windows，不限定浏览器）

1. 先查询运行环境中的浏览器（不扫描安装目录）：
   ```bash
   python skills/pdd-helper/scripts/pdd_cdp_publish.py list-browsers
   python skills/pdd-helper/scripts/pdd_cdp_publish.py launch-cdp
   ```
   - 有带 CDP 端口的实例 → 直接复用，进入下一步；
   - 有浏览器但都没端口 → 提示用户用原 profile 重启并加 `--remote-debugging-port=9222`，或改用 ego 后端；
   - 没有运行中的浏览器（退出码 6）→ 询问用户用哪个，再用
     `launch-cdp --browser <路径>` 启动。
2. 检测 CDP 端点（`/json/list`）及各标签页 `webSocketDebuggerUrl`：
   ```bash
   python skills/pdd-helper/scripts/pdd_cdp_publish.py check-cdp
   ```
3. **复用已登录的 Egolite**：它运行时不开放标准 9222 端口，改用页面级 CDP 通道：
   ```bash
   python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_ready>/pdd_listing.json --backend ego --mode draft
   ```
   该模式无需 `launch-cdp` / `check-cdp`，直接使用已登录的 Egolite 页面执行同样的上架步骤。
4. **优势**：复用真实登录态；通过文件输入直接传本地绝对路径；标准 CDP 模式全程保持一条
   `ws://127.0.0.1:9222/devtools/page/<targetId>` WebSocket 长连接。

---

## 二、登录态检测与保持等待

1. 脚本通过 CDP `Page.navigate` 打开 `https://mms.pinduoduo.com/goods/category?msfrom=mms_sidenav`。
2. 若检测到登录页（URL 含 `login`/`passport` 或页面出现「商家登录」「扫码登录」）：
   - **保持当前 CDP WebSocket 长连接不断开**，每 2 秒通过 `Runtime.evaluate` 轮询登录状态；
   - 用户在 Chrome 窗口完成扫码登录后，自动无缝继续执行后续步骤。

---

## 三、新版发布页预填（主图 + 标题 + 类目）

1. **填写商品标题**（≤ 30 汉字 / 60 字符）：
   - 通过 `Runtime.evaluate` 调用原生 `HTMLInputElement.prototype.value` setter 并派发 `input` / `change` 事件，确保 React 受控状态同步。
2. **上传轮播主图（`01_main/`，最多 10 张）**：
   - 通过 `DOM.getDocument` → `DOM.querySelector('input[type="file"]')` → `DOM.setFileInputFiles` 直接注入本地 `01_main/` 文件列表。
3. **选定商品类目并进入下一步**：
   - 匹配推荐分类卡片（如 `女装/女士精品 > T恤 > T恤`），点击「下一步，完善商品信息」进入完整编辑页。

---

## 四、完整编辑页填充（辅助图 → 属性/颜色 → 尺码表 → 价格库存 → 邮费模板 → 详情图）

进入完整商品编辑页（`/goods/goods_add/index` 或 `/goods/goods_edit`）后，在同一 CDP 长连接会话中严格按以下顺序完成：

4. **商品辅助图（白底图 + 长图）**：在填写商品属性之前，定位 `.activity-materials-pic` 区域，分别上传 `white_bg_image`（`1:1` 纯白底图）与 `long_image`（`2:3` 竖版长图）。
5. **商品属性填充与颜色分类预览图**：
   - 遍历商品属性行，自动识别输入框或下拉/虚拟滚动列表（如 `品牌`、`重要面料俗称`、`成分含量`、`重要上市时节` 等）；
   - 在各单行 `.new-spec-single-color` 容器内填写主色名称并上传对应颜色预览图（`04_sku/`，不触碰价格及库存批量设置栏）。
6. **选择尺码表模板**：选择对应款式的尺码模板（如 `长袖T恤` / `短袖T恤`），并自动点击确认切换弹窗。
7. **批量设置价格与库存**：在尺码表联动刷新价格及库存区域后，点击「批量设置」填入 `stock`、`group_price`（拼单价）与 `single_price`（单买价）。
8. **选择邮费模板**：选定「其他模板」并选择对应运费模板（如 `T恤包邮`）。
9. **上传商品详情图（`03_detail/`）**：在商品详情区定位「商品详情 / 图文详情 / 详情图」区块的 `input[type="file"]`，通过 `DOM.setFileInputFiles` 一次性上传 `pdd_listing.json` 的 `detail_images`（最多 20 张，已过滤不存在的文件）。**详情图上传失败只打印 `商品详情图上传失败（不影响草稿保存）: ...`，不中断草稿保存。**
10. **保存/上架与关闭窗口**：点击底部「保存草稿」或「提交并上架」，自动关闭确认弹窗后再关闭当前浏览器标签页（传入 `--keep-tab` 时保留标签页）。

---

## 五、保存草稿箱 vs 正式上架（安全闸门）

```bash
# 1. 默认：保存到草稿箱（安全模式）
python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_listing.json> --mode draft

# 2. 正式上架（必须用户明确确认后才允许加 --confirm-publish）
python skills/pdd-helper/scripts/pdd_cdp_publish.py run <pdd_listing.json> --mode publish --confirm-publish
```

| 目标动作 | 页面操作 | 确认门槛 |
| --- | --- | --- |
| **上架到草稿箱（默认）** | 点击「保存草稿」，确认保存成功并输出草稿页面 URL | 用户选择草稿模式即可执行 |
| **正式上架** | 点击「提交并上架」（`#submit_button`） | **必须先向用户汇报标题、价格、库存、SKU 与图片核对结果，取得明确确认后再加 `--confirm-publish` 执行** |
