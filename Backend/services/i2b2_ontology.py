"""Import i2b2 hierarchy paths and match them by vocabulary and code."""
import csv
import logging
import os
from contextlib import closing
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile

from config import Config


logger = logging.getLogger(__name__)
VOCABULARIES = {
    "SNOMED": "SNOMED",
    "SNOMEDCT": "SNOMED",
    "RXNORM": "RxNorm",
    "LOINC": "LOINC",
    "CPT": "CPT4",
    "CPT4": "CPT4",
    "HCPCS": "HCPCS",
    "ICD10PCS": "ICD10PCS",
    "ICD10CM": "ICD10CM",
    "ICD9CM": "ICD9CM",
    "ICD10": "ICD10",
    "ICD9": "ICD9",
}
VOCABULARY_DOMAINS = {
    "ONTOLOGY_DIAGNOSIS_DATA": ("conditions", {"SNOMED", "ICD10", "ICD9", "ICD10CM", "ICD9CM"}),
    "ONTOLOGY_MEDICATIONS_DATA": ("drugs", {"RxNorm"}),
    "ONTOLOGY_PROCEDURES_DATA": ("procedures", {"SNOMED", "CPT4", "HCPCS", "ICD10PCS"}),
}
CODE = r"[A-Za-z0-9][A-Za-z0-9.\-]*"
TAG = rf"([A-Za-z][A-Za-z0-9 -]*):\s*({CODE})"
PATH_TAG = re.compile(TAG)
LABEL_TAG = re.compile(rf"\({TAG}\)$")
CPT_LABEL = re.compile(rf"^CPT:({CODE})(?:\s|$)", re.IGNORECASE)
LEGACY_BYTES = re.compile(r"[\udc80-\udcff]+")


def _vocabulary(value):
    return VOCABULARIES.get(value.upper().replace("-", "").replace(" ", ""))


def _decode(value):
    # The export is mostly UTF-8 with occasional Windows-1252 bytes.
    return LEGACY_BYTES.sub(
        lambda match: match.group().encode("utf-8", "surrogateescape").decode("cp1252", "replace"),
        value,
    )


def _identifier(parts, name):
    leaf = parts[-1]
    tag = PATH_TAG.fullmatch(leaf)
    if tag:
        vocabulary, code = tag.groups()
        return _vocabulary(vocabulary), code.upper()

    # Bare numeric IDs are RxNorm codes in this named branch only.
    if parts[:3] == ["ONTOLOGY_MEDICATIONS_DATA", "ACT", "Medications"] and leaf.isascii() and leaf.isdecimal():
        return "RxNorm", leaf

    if parts[:2] == ["ONTOLOGY_PROCEDURES_DATA", "CPT4"]:
        label = CPT_LABEL.match(name)
        if label and label[1].upper() == leaf.upper():
            return "CPT4", leaf.upper()

    tag = LABEL_TAG.search(name)
    if tag:
        vocabulary, code = tag.groups()
        return _vocabulary(vocabulary), code.upper()
    return None, None


def _coded_rows(export_file):
    with export_file.open(encoding="utf-8-sig", errors="surrogateescape", newline="") as source:
        reader = csv.DictReader(source)
        if not {"C_FULLNAME", "C_NAME"}.issubset(reader.fieldnames or []):
            raise ValueError(f"{export_file.name} is missing C_FULLNAME or C_NAME")
        for row in reader:
            path = row["C_FULLNAME"]
            name = row["C_NAME"]
            if not path or not name:
                continue
            parts = [part for part in path.split("\\") if part]
            if not parts:
                continue
            vocabulary, code = _identifier(parts, name.strip())
            domain, vocabularies = VOCABULARY_DOMAINS.get(parts[0], ("measurements", {"LOINC"}))
            if vocabulary in vocabularies:
                yield domain, vocabulary, code, _decode(path), _decode(name.strip()), export_file.name


def import_ontology(export_dir, output_path):
    """Build and atomically publish a local index from the supplied CSV export."""
    export_dir = Path(export_dir)
    export_files = sorted(export_dir.glob("*.csv"))
    if not export_files:
        raise ValueError(f"No ontology CSV files found in {export_dir}")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with NamedTemporaryFile(dir=output_path.parent, suffix=".sqlite3", delete=False) as temporary:
        staging_path = Path(temporary.name)
    try:
        with closing(sqlite3.connect(staging_path)) as db, db:
            db.execute("""
                CREATE TABLE i2b2_concepts (
                    domain TEXT, vocabulary TEXT, code TEXT, path TEXT, name TEXT,
                    source_file TEXT, PRIMARY KEY (domain, vocabulary, code, path)
                ) WITHOUT ROWID
            """)
            for export_file in export_files:
                db.executemany(
                    "INSERT OR IGNORE INTO i2b2_concepts VALUES (?, ?, ?, ?, ?, ?)",
                    _coded_rows(export_file),
                )
            counts = dict(db.execute("SELECT domain, COUNT(*) FROM i2b2_concepts GROUP BY domain"))
            if not counts:
                raise ValueError("No vocabulary-coded nodes found in the ontology export")
        os.replace(staging_path, output_path)
        return counts
    finally:
        staging_path.unlink(missing_ok=True)


class I2B2Ontology:
    def __init__(self, path=None):
        self.path = Path(path if path is not None else Config.I2B2_DB_PATH).resolve()

    def match(self, domain, vocabulary, code, icd_codes=None):
        """Prefer the OMOP vocabulary code, then exact recorded ICD source codes."""
        if not self.path.is_file():
            return {"status": "unavailable", "matches": []}
        standard_vocabulary = _vocabulary(vocabulary or "")
        try:
            with closing(sqlite3.connect(f"{self.path.as_uri()}?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                if standard_vocabulary and code:
                    matches = self._lookup(db, domain, standard_vocabulary, str(code).strip().upper())
                    if matches:
                        return {"status": "direct", "matches": matches}
                matches = [
                    match
                    for source_vocabulary, codes in (icd_codes or {}).items()
                    for source_code in codes
                    for match in self._lookup(db, domain, source_vocabulary, source_code.upper())
                ]
                return {"status": "source_code" if matches else "not_found", "matches": matches}
        except sqlite3.Error:
            logger.exception("Unable to read the i2b2 ontology index")
            return {"status": "unavailable", "matches": []}

    @staticmethod
    def _lookup(db, domain, vocabulary, code):
        return [
            dict(row) for row in db.execute(
                """SELECT vocabulary, code, name, path, source_file
                   FROM i2b2_concepts
                   WHERE domain = ? AND vocabulary = ? AND code = ?
                   ORDER BY path""",
                (domain, vocabulary, code),
            )
        ]
