# 拼多多上架通用浏览器操作流程（CDP 不可用时）

本文件记录一次**实际跑通**的拼多多「保存草稿」操作，描述与具体浏览器或自动化框架无关：
手动点击、Playwright / Puppeteer、CDP 等任何能操作页面的方式都能按同样步骤完成。
首选仍是 `pdd_cdp_publish.py` 的 CDP 长连接流程（见 [pdd-mms-flow.md](pdd-mms-flow.md)）；
当 Chrome 调试端口拉起后立即退出、`check-cdp` 连不上，或 `run` 报 `ConnectionClosedError` 时，
改用本流程接管浏览器，不要卡住上架任务。

一次成功案例：长袖白色款 `output/new-year-red/`，5 张轮播主图 + 白底图 + 2:3 长图 + 11 张详情图，
保存到草稿箱，页面提示「保存成功!」。

## 前提

- 打开 `https://mms.pinduoduo.com/goods/category?msfrom=mms_sidenav`，确认已登录（页面显示店铺名）。
  未登录时让用户在同一个浏览器窗口完成登录，再继续，不要换窗口/换会话。
- 所有取值来自 `<工作区>/pdd_ready/pdd_listing.json` 与 `pdd_attributes.json`，不要手编标题、价格或属性。
- 下文说的「设置文件」指把本地绝对路径写进页面上的 `input[type=file]`；自动化时可用任何
  能设置文件输入的方式，手动时点对应的「本地上传」按钮选文件即可。
- 页面会重渲染，选择器每次都要重新查询；不要缓存元素引用。

## 操作顺序

### 1. 发布页：主图 + 标题 + 类目

- 在「商品主图」区一次性上传 `01_main/` 的全部图片（本例 5 张），上传后显示 `已上传5/10张`。
- 填入 `listing.title`。
- **类目必须核对**：页面会按标题推荐类目，实测把「长袖 + 圣诞印花」推荐成了
  `女装/女士精品 > 卫衣/绒衫 > 卫衣/绒衫`。手动点选 `女装/女士精品 > T恤 > T恤`
  （自动化时点击 innerText 精确等于该字符串的 `.cateItemCard_chooseCategory`，
  再确认该卡片带 `checked` 类）。
- 点「下一步, 完善商品信息」，URL 变成 `/goods/goods_add/index?...&goods_id=...`。

### 2. 辅助图：白底图 + 长图

进入完整编辑页后先上传辅助图，别急着填属性：

- 找祖先文字包含「白底图」的 `input[type=file]`，写入 `white_bg_image`（`02_white_bg/`）。
- 找祖先文字包含「长图」的 `input[type=file]`，写入 `long_image`（`05_auxiliary/`）。
- **不要按输入框索引定位**：页面重渲染后顺序会变。上传成功后该项显示「预览 / 更换」。

### 3. 商品属性

- 属性控件是下拉框，点击后选项渲染在虚拟列表里；自动化时匹配叶子元素的 text 精确等于目标值。
- 逐项填入 `pdd_attributes.json` 的 16 项属性。
- **坑 1**：页面顶部有汇总区也写着「成分含量 95%及以上」，按文本搜索属性名会先命中它，
  导致找不到真正的表单控件。要排除汇总区（自动化时排除 `.local-property-tip` 内的节点）。
- **坑 2**：`重要上市时节` 等年份选项是虚拟列表，直接设外层 `scrollTop` 无效；
  要滚动 `scrollHeight > clientHeight` 的内层容器，边滚边找目标项。
- **坑 3**：`重要流行元素` 是多选，勾完一项后要关闭下拉面板再继续。
- 完成后左侧「商品填写建议」应显示 `错误 (0)`、`商品属性 ✓`，填写率约 89%。

### 4. 颜色分类 + SKU 预览图

- 在「颜色分类」区填主色为 `meta.json` 的 `hero_color`（本例「白色」）。
- 同区上传 `04_sku/` 对应颜色的预览图；上传后出现「删除」即成功。
- 页面提示「建议修改为标准颜色」属建议，不是错误，不阻断保存。

### 5. 尺码模板 + 价格库存

- 尺码模板选 `listing.size_template`（本例「长袖T恤」）；选完会自动勾出 S/M/L/XL/2XL/3XL，
  不必逐个勾。
- 价格表格里每行 4 个输入框，依次是：库存、拼单价、单买价、规格编码。
  按 `listing.sizes` 的行数循环填入 `listing.stock` / `group_price` / `single_price`。
- **坑 4**：自动化时直接对输入框做 fill 可能因 React 重渲染报 `element is not connected`。
  改成每次重新查询 DOM，用原生 setter 写值并派发事件：

```js
const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
setter.call(input, value);
input.dispatchEvent(new Event("input", { bubbles: true }));
input.dispatchEvent(new Event("change", { bubbles: true }));
input.blur();
```

- 表格底部会汇总总库存 / 拼单价 / 单买价，核对与 `pdd_listing.json` 一致。

### 6. 详情图 + 运费模板

- 在「商品详情」区一次性上传 `detail_images`（本例 11 张），上传后显示 `已上传11/50张`。
- 运费模板：在「服务与承诺」点「展开修改」，改选「其他模板」，再选 `listing.shipping_template`
  对应的模板名（本例「T恤包邮」）。展开区会列出包邮与买家付运费区域，核对无误。

### 7. 保存草稿并验收

- 保存前确认左侧 `错误 (0)`。
- 点「保存草稿」，等待数秒；出现 `保存成功! 提交商品信息且发布成功后方可生效` 即成功，点「确定」关闭提示。
- **不要点「提交并上架」**：正式上架必须先在第五步向用户核对并取得明确确认。
- 自动化收尾时保留页面给用户核对，不要为了“恢复卡住的页面”新建另一个会话/窗口。

## 与 prepare 阶段相关的坑

- `pdd_prepare.py prepare` **不会清理** `pdd_ready/`。主图从 1 张补到 5 张后重跑，
  `01_main/` 会残留旧文件变成 6 个、出现两个 `01_`。重跑前先删掉 `pdd_ready/`。
- 轮播首图由文件名排序决定。想让半身正面当首图，把它命名为 `long-白-hero-1.png`，
  其余依次 `-2..-5`，导出后就是 `01..05`。
