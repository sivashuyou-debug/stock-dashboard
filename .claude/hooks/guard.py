"""実行前の見張り（PreToolUse）。だめなものは止めて理由を Claude に伝える（終了コード2）。
1. git commit / push のとき、通知用キー・パスワード類・非公開ファイルが入っていないか調べる
   （株取引サポートアプリ・競馬web は一般公開のため）
2. オーギヤのお店のサイト（規約でスクレイピング禁止）を開こうとしたら止める
同じファイルを株取引サポートアプリ/.claude/hooks にも置いている（クラウド用）。
"""
import json
import pathlib
import re
import shlex
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

HOME_COPY = pathlib.Path.home() / ".claude" / "hooks" / pathlib.Path(__file__).name
if pathlib.Path(__file__).resolve() != HOME_COPY.resolve() and HOME_COPY.exists():
    sys.exit(0)

try:
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
except Exception:
    sys.exit(0)

tool = data.get("tool_name") or ""
tin = data.get("tool_input") or {}
cwd = data.get("cwd") or "."


def block(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


# ---- 2. お店のサイト ----
BANNED_SITE = "teramoba2.com"
blob = json.dumps(tin, ensure_ascii=False)
if BANNED_SITE in blob:
    is_web_tool = tool in ("WebFetch",) or "navigate" in tool or "preview_start" in tool or "tabs_create" in tool
    cmd = str(tin.get("command") or "")
    is_web_cmd = bool(re.search(r"curl|wget|Invoke-WebRequest|Invoke-RestMethod|\biwr\b|\birm\b|Start-Process|requests\.|urllib|playwright|selenium", cmd, re.I))
    if is_web_tool or is_web_cmd:
        block("止めました：オーギヤのお店のサイトは規約でスクレイピング禁止です。データはユーザーのコピー（貼り付け用.txt）から取ってください。")

# ---- 1. 秘密の混入チェック ----
if tool not in ("Bash", "PowerShell"):
    sys.exit(0)
cmd = str(tin.get("command") or "")
m = re.search(r"\bgit\b(?P<pre>(?:\s+-C\s+(?:\"[^\"]+\"|'[^']+'|\S+))?)\s+(?P<sub>commit|push)\b", cmd)
if not m:
    sys.exit(0)

repo = cwd
cm = re.search(r"-C\s+(\"[^\"]+\"|'[^']+'|\S+)", m.group("pre") or "")
if cm:
    try:
        repo = shlex.split(cm.group(1))[0]
    except ValueError:
        repo = cm.group(1).strip("\"'")
    if not pathlib.Path(repo).is_absolute():
        repo = str(pathlib.Path(cwd) / repo)


def git(*args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


if m.group("sub") == "commit":
    # -a / --all なら、まだ追加していない変更も含めて調べる
    diff_args = ["HEAD"] if re.search(r"\s(-a\b|--all\b|-[a-zA-Z]*a[a-zA-Z]*\s)", cmd + " ") else ["--cached"]
    names = git("diff", *diff_args, "--name-only")
    diff = git("diff", *diff_args, "-U0")
else:
    names = git("diff", "--name-only", "@{u}..HEAD")
    diff = git("diff", "-U0", "@{u}..HEAD")
if not diff and not names:
    sys.exit(0)

problems = []
BANNED_FILES = ("通知の設定.txt", ".env", "stocks.db", ".credentials.json", "settings.local.json")
for n in names.splitlines():
    if pathlib.PurePosixPath(n).name in BANNED_FILES or n.startswith("商談データ"):
        problems.append(f"公開してはいけないファイル: {n}")

added = "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
PATTERNS = {
    "GitHubのキー": r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}",
    "AIサービスのキー": r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}",
    "AWSのキー": r"AKIA[0-9A-Z]{16}",
    "秘密鍵": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "メールアドレス": r"[A-Za-z0-9._%+-]+@gmail\.com",
}
for label, pat in PATTERNS.items():
    if re.search(pat, added):
        problems.append(f"{label}らしき文字")

# ntfy の通知トピック名（通知の設定.txt に書いてある本物の値）が混ざっていないか
for cand in (pathlib.Path(repo) / "通知の設定.txt",
             pathlib.Path.home() / "AIの作業場" / "株取引サポートアプリ" / "通知の設定.txt"):
    try:
        for line in cand.read_text(encoding="utf-8-sig").splitlines():
            if "トピック" in line and ":" in line:
                topic = line.split(":", 1)[1].strip()
                if len(topic) >= 6 and topic in added:
                    problems.append("通知のトピック名（通知の設定.txt の値）")
    except OSError:
        pass

if problems:
    block("止めました：記録/送信しようとしている変更に、公開してはいけないものが入っています → "
          + "、".join(dict.fromkeys(problems))
          + "。取り除いてから、やり直してください（値そのものは表示していません）。")
sys.exit(0)
