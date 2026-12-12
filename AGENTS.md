# AionForge 开发规范

- 本仓库通过 `npx skills add BadKid90s/aionforge` 分发 `skills/` 下的全部 Skill（`aionforge` 与 `pdd-helper`）。
- 所有脚本保持单文件 PEP 723（`# /// script`），不引入 `pyproject.toml`，不在 Skill 之间互相 `import`。
- 每次提交代码（`git commit`）前必须运行：
  - `uvx ruff check skills/aionforge/scripts skills/pdd-helper/scripts tests`
  - `uv run --with pytest --with httpx --with pillow --with websockets pytest tests -v`
