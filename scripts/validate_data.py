"""Validate data/schemes.json against LokSathi's data rules.

Usage:
    python scripts/validate_data.py                 # dev mode (unverified = warning)
    python scripts/validate_data.py --mode production
    python scripts/validate_data.py --demo          # allow 'example-' placeholders (dev only)
    python scripts/validate_data.py --strict        # treat warnings as failures too

Exit code 0 = every record passed, 1 = at least one record failed.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.loader import DEFAULT_DOMAINS_PATH, DEFAULT_SCHEMES_PATH, get_mode, load_schemes  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", default=str(DEFAULT_SCHEMES_PATH))
    parser.add_argument("--domains", default=str(DEFAULT_DOMAINS_PATH))
    parser.add_argument("--mode", choices=["dev", "production"], default=None,
                        help="defaults to the LOKSATHI_ENV environment variable, else dev")
    parser.add_argument("--demo", action="store_true", help="allow example- placeholder records (dev only)")
    parser.add_argument("--strict", action="store_true", help="fail on warnings as well as errors")
    args = parser.parse_args(argv)

    mode = args.mode or get_mode()
    report = load_schemes(args.file, args.domains, mode=mode, demo=args.demo)

    print(f"Mode: {mode}{' (demo)' if report.demo else ''}")
    for issue in report.issues:
        print(issue)
    print(f"\n{len(report.valid)} record(s) usable, {len(report.rejected_ids)} rejected, "
          f"{len(report.errors)} error(s), {len(report.warnings)} warning(s).")

    failed = bool(report.errors) or (args.strict and bool(report.warnings))
    print("RESULT: FAIL" if failed else "RESULT: PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
