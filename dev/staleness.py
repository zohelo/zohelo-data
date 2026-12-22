"""Temporary probe: real project models built three times on the trial target."""
import os, subprocess, tempfile
from pathlib import Path

from ingestion.common import catalog_budget as cb
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate

ROOT = Path(__file__).resolve().parent.parent
SELECT = ["nbp_fx_rates", "nbp_gold_fixings", "eli_pl_acts", "bis_observations", "cez_prescriptions",
          "+poc_build_lasy_bdl"]

if __name__ == "__main__":
    cat = catalog()
    try:
        for label in ("create", "in place", "in place again"):
            log = Path(tempfile.mkdtemp())
            env = {**os.environ, "PYTHONPATH": str(ROOT), cb.HTTP_LOG_ENV: str(log)}
            out = subprocess.run(["dbt", "run", "--target", "trial", "--project-dir", str(ROOT / "warehouse"),
                                  "--profiles-dir", str(ROOT / "warehouse"), "--threads", "4", "--select", *SELECT],
                                 cwd=ROOT / "warehouse", env=env, text=True, capture_output=True)
            shapes = cb.logged_requests(log)
            state = {}
            for ident in cat.list_tables("zz_dbt_trial"):
                s = cat.load_table(ident).current_snapshot().summary
                state[ident[1]] = f"{s['total-records']}/{s['total-data-files']}/{s['total-delete-files']}"
            annotate("notice" if out.returncode == 0 else "error", label,
                     {"exit": out.returncode, "requests": sum(shapes.values()), "by_kind": shapes, "state": state,
                      "tail": out.stdout[-1200:]})
    finally:
        for ident in cat.list_tables("zz_dbt_trial"):
            cat.purge_table(ident)
