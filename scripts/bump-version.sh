#!/usr/bin/env bash
#
# 统一修改所有清单里的版本号。
#
#   scripts/bump-version.sh           列出各文件当前版本，不一致时退出码 1
#   scripts/bump-version.sh 0.2.0     全部改成 0.2.0
#
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# 带 version 字段的 JSON 清单（版本号的唯一来源）
JSON_FILES=(
  .claude-plugin/plugin.json
  .codex-plugin/plugin.json
  .cursor-plugin/plugin.json
  plugin.json
  gemini-extension.json
)

read_versions() {
  for f in "${JSON_FILES[@]}"; do
    printf '%s\t%s\n' "$(sed -nE 's/^  "version": "([^"]+)".*/\1/p' "$ROOT/$f" | head -1)" "$f"
  done
}

if [[ $# -eq 0 ]]; then
  read_versions
  count=$(read_versions | cut -f1 | sort -u | wc -l | tr -d ' ')
  if [[ "$count" != 1 ]]; then
    echo "版本号不一致" >&2
    exit 1
  fi
  exit 0
fi

NEW="$1"
if [[ ! "$NEW" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "版本号格式应为 X.Y.Z：$NEW" >&2
  exit 1
fi

for f in "${JSON_FILES[@]}"; do
  sed -i.bak -E "s/^(  \"version\": \")[^\"]+(\")/\1$NEW\2/" "$ROOT/$f"
done
find "$ROOT" -name '*.bak' -not -path '*/.git/*' -delete

read_versions
