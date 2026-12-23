"""Temporary probe: why one OWID chart is not in Bronze."""
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate

if __name__ == "__main__":
    cat = catalog()
    for name in [t for t in cat.list_tables("bronze") if t[1].startswith("owid")]:
        table = cat.load_table(name)
        cols = [f.name for f in table.schema().fields]
        data = table.scan().to_arrow() if "rejected" in name[1] else None
        files = [p.split("/")[-2:] for p in table.inspect.files().column("file_path").to_pylist()]
        annotate("notice", name[1], {"files": [f"{a}/{b[:12]}" for a, b in files],
                 "rejected": data.to_pylist()[-4:] if data is not None else None})
