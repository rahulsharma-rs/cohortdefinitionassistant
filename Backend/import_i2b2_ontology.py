"""Build the CORA i2b2 index from an ontology CSV export directory."""
import argparse

from config import Config
from services.i2b2_ontology import import_ontology


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export_dir", help="Directory containing the ontology CSV exports")
    parser.add_argument("--output", default=Config.I2B2_DB_PATH, help="Path of the i2b2 SQLite index")
    args = parser.parse_args()
    counts = import_ontology(args.export_dir, args.output)
    for domain, count in sorted(counts.items()):
        print(f"{domain}: {count:,} coded paths")
    print(f"Index: {args.output}")
