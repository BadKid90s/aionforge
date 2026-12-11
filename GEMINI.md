本扩展的入口 Skill 目录（下文 `<skill目录>`）是 `~/.gemini/extensions/aionforge/skills/aionforge`。出图脚本 `forge.py` 与拼多多上架脚本分别放在各自 Skill 的 `scripts/` 下，上架 Skill 与入口同级。
每次提交代码（`git commit`）前必须运行 `pip install ruff && ruff check skills/aionforge/scripts skills/pdd-helper/scripts` 检查 Python/Ruff 代码规范。

@./skills/aionforge/SKILL.md
@./skills/pdd-helper/SKILL.md
