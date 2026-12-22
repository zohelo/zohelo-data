from ingestion.common import lineage

if __name__ == "__main__":
    for source in ("nbp", "eli_pl"):
        print(source, lineage.main(["--source", source]))
