"""生成 evidence/ 下的证据文件（UTF-8、LF），不经过 PowerShell 重定向。

    python tools/make_evidence.py

产出：
  evidence/tests.txt            python -m pytest 完整输出（含末行汇总）
  evidence/srt-validation.txt   tools/validate_srt.py 对交付样例的校验
  evidence/export-samples.txt   tools/verify_samples.py 对三份样例的自检
  evidence/pg-smoke.txt         仅当 IP_EXPORT_DB_URL 指向 PostgreSQL 时生成
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = REPO_ROOT / "evidence"


def run(args: list[str], env: dict | None = None) -> tuple[int, str]:
    completed = subprocess.run(
        args,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, **(env or {})},
    )
    output = (completed.stdout or "") + (completed.stderr or "")
    return completed.returncode, output


def header(title: str, command: str) -> str:
    return (
        f"# {title}\n"
        f"# 生成时间: {datetime.now().astimezone().isoformat(timespec='seconds')}\n"
        f"# 解释器: {sys.version.split()[0]} ({platform.platform()})\n"
        f"# 命令: {command}\n"
        f"# 仓库: {REPO_ROOT}\n\n"
    )


def write(name: str, content: str) -> None:
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / name).write_text(content, encoding="utf-8", newline="\n")
    print(f"已写入 evidence/{name}（{len(content)} 字）")


def main() -> int:
    failures = 0

    code, output = run([sys.executable, "-m", "pytest"])
    write("tests.txt", header("pytest 全量", "python -m pytest") + output)
    if code != 0:
        failures += 1
        print("pytest 未全绿")

    code, output = run(
        [
            sys.executable,
            "tools/validate_srt.py",
            "samples/ip-7f3c9a21-20261206.srt.zip",
            "samples/srt",
        ]
    )
    write("srt-validation.txt", header("SRT 时间码校验", "python tools/validate_srt.py ...") + output)
    if code != 0:
        failures += 1
        print("SRT 校验失败")

    code, output = run([sys.executable, "tools/verify_samples.py"])
    write(
        "export-samples.txt",
        header("样例文件自检（md / docx / srt）", "python tools/verify_samples.py") + output,
    )
    if code != 0:
        failures += 1
        print("样例自检失败")

    if os.environ.get("IP_EXPORT_DB_URL", "").startswith("postgresql"):
        code, output = run([sys.executable, "tools/pg_smoke.py"])
        write("pg-smoke.txt", header("PostgreSQL 16 冒烟", "python tools/pg_smoke.py") + output)
        if code != 0:
            failures += 1
            print("PG 冒烟失败")
    else:
        print("跳过 PG 冒烟（IP_EXPORT_DB_URL 未指向 PostgreSQL）")

    print(f"\n{'✅ 证据齐全' if failures == 0 else f'❌ {failures} 份证据对应检查失败'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
