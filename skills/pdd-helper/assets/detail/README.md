# 内置通用详情图

`pdd_prepare.py prepare` 会按款式自动把这些目录中的图片追加到 `03_detail/`，统一缩放为 750px 宽（超过 1500px 自动纵向切分）。

- `common/`：全款式共用的通用详情图（如面料实拍、工艺细节、洗护说明、品质保障），按文件名字母序（建议 `01_*.png`、`02_*.png`）自动读取。
- `short/`：可选，仅短袖款式追加的通用详情图（如短袖尺码表）。
- `long/`：可选，仅长袖款式追加的通用详情图（如长袖尺码表）。

若上述目录暂未放图，`pdd_prepare.py` 会自动使用生成的 `main/` 主图填充详情图，不会报错；若 `main/` 也没有图，详情图将为空。

详情图策略由 `prepare --detail-mode {both,common,main}` 控制，默认读取 `references/default-config.json` 的 `detail_mode`（默认 `both`）：

- `both`：工作区 `detail/` + `main/` 主图 + 通用详情图（按解析路径去重）。
- `common`：工作区 `detail/` + 通用详情图；两者都为空时回退使用 `main/` 主图。
- `main`：工作区 `detail/` + `main/` 主图。
