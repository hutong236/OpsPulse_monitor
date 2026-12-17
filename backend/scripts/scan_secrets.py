"""高置信秘密格式扫描。阳性对照失败或仓库命中都以非零退出。"""

from __future__ import annotations

import re
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "dist",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".vite",
    "htmlcov",
}
MAX_BYTES = 5_000_000

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pem-private-key", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----")),
    ("github-pat", re.compile(r"ghp_[A-Za-z0-9]{36}")),
    ("github-server", re.compile(r"ghs_[A-Za-z0-9]{36}")),
    ("github-oauth", re.compile(r"gho_[A-Za-z0-9]{36}")),
    ("github-user", re.compile(r"ghu_[A-Za-z0-9]{36}")),
    ("github-fine-grained", re.compile(r"github_pat_[A-Za-z0-9_]{22,}")),
    ("gitlab-pat", re.compile(r"glpat-[A-Za-z0-9\-_]{20,}")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}")),
    (
        "slack-webhook",
        re.compile(r"https://hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]+"),
    ),
    ("stripe-live", re.compile(r"\b[rs]k_live_[0-9a-zA-Z]{16,}\b")),
    ("google-api", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("npm-token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("openai-project", re.compile(r"\bsk-proj-[A-Za-z0-9]{20,}\b")),
)


def _samples() -> dict[str, str]:
    return {
        "pem-private-key": "-----BEGIN " + "PRIVATE KEY-----\n",
        "github-pat": "ghp_" + ("A" * 36),
        "github-server": "ghs_" + ("A" * 36),
        "github-oauth": "gho_" + ("A" * 36),
        "github-user": "ghu_" + ("A" * 36),
        "github-fine-grained": "github_pat_" + ("A" * 22),
        "gitlab-pat": "glpat-" + ("A" * 20),
        "aws-access-key": "AKIA" + ("0" * 16),
        "slack-token": "xox" + "b-1234567890-abcdefghij",
        "slack-webhook": "https://hooks.slack.com/services/T00000000/B00000000/" + ("A" * 24),
        "stripe-live": "sk_live_" + ("a" * 24),
        "google-api": "AIza" + ("A" * 35),
        "npm-token": "npm_" + ("A" * 36),
        "openai-project": "sk-proj-" + ("A" * 20),
    }


def _iter_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file():
            yield path


def scan(root: Path) -> list[tuple[str, int, str]]:
    findings: list[tuple[str, int, str]] = []
    for path in _iter_files(root):
        data = path.read_bytes()
        relative = path.relative_to(root).as_posix()
        if b"\0" in data[:8192]:
            continue
        if len(data) > MAX_BYTES:
            findings.append((relative, 0, "file-too-large"))
            continue
        text = data.decode("utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), start=1):
            for rule, pattern in PATTERNS:
                if pattern.search(line):
                    findings.append((relative, line_number, rule))
    return findings


def _rules(findings: list[tuple[str, int, str]]) -> set[str]:
    return {rule for _, _, rule in findings}


def self_test() -> int:
    samples = _samples()
    missing = set(samples) - {rule for rule, _ in PATTERNS}
    extra = {rule for rule, _ in PATTERNS} - set(samples)
    if missing or extra:
        sys.stderr.write(
            f"秘密扫描规则与样本不一致 missing={sorted(missing)} extra={sorted(extra)}\n"
        )
        return 1
    with tempfile.TemporaryDirectory(prefix="opspulse-secret-") as raw:
        root = Path(raw)
        alone = root / "alone"
        alone.mkdir()
        target = alone / "sample.txt"
        for rule, sample in samples.items():
            target.write_text(sample + "\n", encoding="utf-8")
            if rule not in _rules(scan(alone)):
                sys.stderr.write(f"秘密扫描阳性对照未命中 {rule}\n")
                return 1
        clean = root / "clean"
        clean.mkdir()
        (clean / "placeholder.env").write_text(
            "OPSPULSE_DATABASE_URL=postgresql+psycopg://opspulse:opspulse_dev_only@127.0.0.1:5432/opspulse\n"
            "sha256:" + ("a" * 64) + "\n",
            encoding="utf-8",
        )
        if scan(clean):
            sys.stderr.write("秘密扫描把占位口令或哈希当成了秘密\n")
            return 1
    return 0


def _print_findings(findings: list[tuple[str, int, str]]) -> None:
    for path, line, rule in findings:
        sys.stderr.write(f"{path}:{line}:{rule}\n")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = ROOT
    if "--root" in args:
        index = args.index("--root")
        try:
            root = Path(args[index + 1]).resolve()
        except IndexError:
            sys.stderr.write("缺少 --root 参数\n")
            return 2
    if "--self-test" in args or "--self-test-only" in args:
        status = self_test()
        if status != 0:
            return status
        if "--self-test-only" in args:
            print("secret scan self-test ok")
            return 0
    findings = scan(root)
    if findings:
        sys.stderr.write("秘密扫描命中\n")
        _print_findings(findings)
        return 1
    print("secret scan ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
