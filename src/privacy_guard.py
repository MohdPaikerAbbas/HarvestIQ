"""Privacy-safe logging filter and automated PII audit search (HarvestIQ Phase 1).

Run from repository root:
    python -m src.privacy_guard --repo-root . [--clean-dir data/processed] [--logs-dir logs]
"""

from __future__ import annotations

import argparse
import logging
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable

import pandas as pd

from src.anonymize_farmers import is_pii_column_name

PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{9}(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

TEXT_EXTENSIONS = {".log", ".txt", ".csv", ".md", ".py", ".sql", ".json", ".toml", ".yml", ".yaml"}
TABULAR_EXTENSIONS = {".csv", ".parquet"}


def redact_pii(text: str, extra_terms: Iterable[str] = ()) -> str:
    """Redact phone numbers, emails, and any provided sensitive names."""
    sanitized = PHONE_RE.sub("[REDACTED_PHONE]", text)
    sanitized = EMAIL_RE.sub("[REDACTED_EMAIL]", sanitized)
    for term in extra_terms:
        cleaned = str(term).strip()
        if len(cleaned) >= 3:
            pattern = re.compile(rf"\b{re.escape(cleaned)}\b", re.IGNORECASE)
            sanitized = pattern.sub("[REDACTED_NAME]", sanitized)
    return sanitized


class PIIRedactingFilter(logging.Filter):
    """Logging filter that strips phones, emails, and known names from every record."""

    def __init__(self, extra_terms: Iterable[str] = ()) -> None:
        super().__init__()
        self.extra_terms = tuple(str(t).strip() for t in extra_terms if str(t).strip())

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        record.msg = redact_pii(msg, self.extra_terms)
        record.args = None
        return True


def get_privacy_safe_logger(
    name: str,
    log_file: Path | None = None,
    extra_terms: Iterable[str] = (),
    level: int = logging.INFO,
) -> logging.Logger:
    """Create/return a logger with PIIRedactingFilter attached to all handlers."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    # Reset existing handlers to avoid duplicate lines or unfiltered handlers
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    pii_filter = PIIRedactingFilter(extra_terms=extra_terms)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(pii_filter)
    logger.addHandler(stream_handler)

    if log_file is not None:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.addFilter(pii_filter)
        logger.addHandler(file_handler)

    return logger


def close_logger_handlers(logger: logging.Logger) -> None:
    """Flush, detach, and close all handlers (prevents Windows file locks)."""
    for handler in list(logger.handlers):
        try:
            handler.flush()
        finally:
            logger.removeHandler(handler)
            handler.close()


def audit_dataframe_for_pii(
    df: pd.DataFrame,
    known_names: Iterable[str] = (),
    label: str = "dataframe",
) -> list[str]:
    """Return privacy violation descriptions without echoing raw PII."""
    violations: list[str] = []
    for col in df.columns:
        if is_pii_column_name(str(col)):
            violations.append(f"[{label}] Forbidden PII column name detected: '{col}'")

    name_patterns = [
        re.compile(rf"\b{re.escape(str(n).strip())}\b", re.IGNORECASE)
        for n in known_names
        if len(str(n).strip()) >= 3
    ]

    for col in df.select_dtypes(include=["object", "string"]).columns:
        series = df[col].dropna().astype(str)
        if series.empty:
            continue
        if series.str.contains(PHONE_RE, regex=True).any():
            violations.append(f"[{label}] Potential phone number detected in column '{col}'")
        if series.str.contains(EMAIL_RE, regex=True).any():
            violations.append(f"[{label}] Potential email detected in column '{col}'")
        for pat in name_patterns:
            if series.str.contains(pat, regex=True).any():
                violations.append(f"[{label}] Known farmer name detected in column '{col}'")
                break
    return violations


def audit_paths_for_pii(
    paths: Iterable[Path],
    known_names: Iterable[str] = (),
    exclude_dirs: set[str] | None = None,
) -> list[str]:
    """Scan files/directories for phone numbers, emails, PII columns, or known names."""
    excluded = {d.lower() for d in (exclude_dirs or set())}
    name_patterns = [
        re.compile(rf"\b{re.escape(str(n).strip())}\b", re.IGNORECASE)
        for n in known_names
        if len(str(n).strip()) >= 3
    ]

    files_to_scan: list[Path] = []
    for p in paths:
        path = Path(p)
        if not path.exists():
            continue
        if path.is_file():
            files_to_scan.append(path)
        else:
            for item in path.rglob("*"):
                if item.is_file():
                    files_to_scan.append(item)

    violations: list[str] = []
    for fpath in files_to_scan:
        if any(part.lower() in excluded for part in fpath.parts):
            continue
        suffix = fpath.suffix.lower()

        if suffix in TABULAR_EXTENSIONS:
            try:
                df = pd.read_parquet(fpath) if suffix == ".parquet" else pd.read_csv(fpath)
                violations.extend(audit_dataframe_for_pii(df, known_names=known_names, label=str(fpath)))
            except Exception as exc:
                violations.append(f"[{fpath}] Could not inspect tabular file: {type(exc).__name__}")
            continue

        if suffix in TEXT_EXTENSIONS:
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for line_no, line in enumerate(content.splitlines(), start=1):
                if PHONE_RE.search(line):
                    violations.append(f"[{fpath}:{line_no}] Potential phone number detected")
                if EMAIL_RE.search(line):
                    violations.append(f"[{fpath}:{line_no}] Potential email detected")
                for pat in name_patterns:
                    if pat.search(line):
                        violations.append(f"[{fpath}:{line_no}] Known farmer name detected")
                        break
    return violations


def _git_tracked_files(repo_root: Path) -> list[Path]:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_root), "ls-files"],
            text=True,
            encoding="utf-8",
        )
        return [repo_root / line.strip() for line in out.splitlines() if line.strip()]
    except Exception:
        return [repo_root]


def _load_known_names(restricted_map_path: Path | None) -> list[str]:
    if restricted_map_path is None or not restricted_map_path.exists():
        return []
    df = pd.read_csv(restricted_map_path)
    if "party_name_normalized" not in df.columns:
        return []
    # Skip single-word generic test placeholders (e.g., 'test', 'demo') so code
    # identifiers/docstrings don't trigger false positives during repo scans.
    generic_placeholders = {"test", "demo", "sample", "dummy", "check", "unknown", "none", "null"}
    names = df["party_name_normalized"].dropna().astype(str).str.strip().unique().tolist()
    return [
        n
        for n in names
        if len(n) >= 3 and n.lower() not in generic_placeholders
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HarvestIQ automated PII audit search.")
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--clean-dir", type=Path, default=None)
    parser.add_argument("--logs-dir", type=Path, default=None)
    parser.add_argument("--restricted-map", type=Path, default=None)
    parser.add_argument(
        "--exclude",
        nargs="*",
        default=["tests", ".git", ".venv", "__pycache__"],
        help="Directory names to skip (default: tests .git .venv __pycache__)",
    )
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve()
    known_names = _load_known_names(args.restricted_map)
    targets: list[Path] = _git_tracked_files(repo_root)
    if args.clean_dir is not None and args.clean_dir.exists():
        targets.append(args.clean_dir)
    if args.logs_dir is not None and args.logs_dir.exists():
        targets.append(args.logs_dir)

    exclude_set = set(args.exclude or [])
    violations = audit_paths_for_pii(targets, known_names=known_names, exclude_dirs=exclude_set)

    print(f"PII Audit scanned {len(targets)} target path(s) (excluded dirs: {sorted(exclude_set)}).")
    if known_names:
        print(f"Checked against {len(known_names)} known farmer name(s) from restricted map.")
    if violations:
        print(f"PII AUDIT: FAIL ({len(violations)} finding(s))")
        for v in violations:
            print(f"  - {v}")
        return 1

    print("PII AUDIT: PASS (no farmer names, phones, emails, or PII columns found)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
