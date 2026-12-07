"""Dev probe (read-only, reliability lane): ops.orphan_files without --delete, so the folders behind the refused
weekly clean-ups (orphan share 0.955 under __r2_data_catalog/) are reported. Deletes nothing. Deleted before merge.

python -m dev.orphan_report
"""

from ops.orphan_files import run

if __name__ == "__main__":
    raise SystemExit(run(["--min-age-hours", "48"]))
