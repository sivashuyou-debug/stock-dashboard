"""保存したファイルの書き間違いチェック（PostToolUse: Edit|Write）。
JSON は読めるか、Python は文法が正しいかを確かめ、だめなら Claude に知らせる（終了コード2）。
同じファイルを株取引サポートアプリ/.claude/hooks にも置いている（クラウド用）。
"""
import json
import os
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

HOME_COPY = pathlib.Path.home() / ".claude" / "hooks" / pathlib.Path(__file__).name
# プロジェクト側のコピーは、個人設定の同じチェックが動く環境（このPC）では何もしない（二重実行を防ぐ）
if pathlib.Path(__file__).resolve() != HOME_COPY.resolve() and HOME_COPY.exists():
    sys.exit(0)

try:
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
except Exception:
    sys.exit(0)

path = (data.get("tool_input") or {}).get("file_path") or ""
if not path or not os.path.isfile(path):
    sys.exit(0)

low = path.lower()
try:
    if low.endswith(".json"):
        with open(path, encoding="utf-8-sig") as f:
            json.load(f)
    elif low.endswith(".py"):
        with open(path, "rb") as f:
            compile(f.read(), path, "exec")  # 文法だけ確かめる（ファイルは作らない）
except Exception as e:  # noqa: BLE001
    print(f"保存した {os.path.basename(path)} に書き間違いがあります。直してください:\n{e}", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
