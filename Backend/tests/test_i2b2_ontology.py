"""Tests for i2b2 import and vocabulary-code matching."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from services.i2b2_ontology import I2B2Ontology, import_ontology


class I2B2OntologyTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        self.path = directory / "ontology.sqlite3"
        self.diabetes_path = r"\\ONTOLOGY_DIAGNOSIS_DATA\\Diagnoses\\SNOMED:44054006" + "\\"
        self.metformin_path = r"\\ONTOLOGY_MEDICATIONS_DATA\\ACT\\Medications\\6809" + "\\"
        rows = [
            (2, self.diabetes_path, "Diabetes mellitus type 2"),
            (2, self.diabetes_path, "Synonym of the same path"),
            (2, r"\\ONTOLOGY_DIAGNOSIS_DATA\\Diagnoses\\Type 2 diabetes", "Diabetes mellitus type 2 (SNOMED:44054006)"),
            (2, r"\\ONTOLOGY_DIAGNOSIS_DATA\\Diagnoses\\ICD10-CM:E11.9", "Type 2 diabetes mellitus"),
            (2, r"\\ONTOLOGY_DIAGNOSIS_DATA\\Diagnoses\\ICD-10-CA:E11.9", "Canadian code"),
            (3, self.metformin_path, "Metformin"),
            (4, self.metformin_path + "1243826\\", "Metformin / sitagliptin"),
            (4, r"\\ONTOLOGY_MEDICATIONS_DATA\\uabmedscatalog\\M\\6809", "Metformin regular release"),
            (2, r"\\ONTOLOGY_OTHER_CLINICAL_DATA_DOMAINS\\Vitals\\LOINC:20564-1", "Oxygen – saturation"),
        ]
        with (directory / "i2b2_export.csv").open("w", newline="", encoding="cp1252") as output:
            writer = csv.writer(output)
            writer.writerow(["C_HLEVEL", "C_FULLNAME", "C_NAME"])
            writer.writerows(rows)
        counts = import_ontology(directory, self.path)
        self.assertEqual(counts, {"conditions": 3, "drugs": 2, "measurements": 1})
        self.ontology = I2B2Ontology(self.path)

    def test_direct_paths_have_priority_over_icd_source_paths(self):
        result = self.ontology.match("conditions", "SNOMED CT", "44054006", {"ICD10CM": ["E11.9"]})
        self.assertEqual(result["status"], "direct")
        self.assertEqual(len(result["matches"]), 2)
        self.assertEqual(result["matches"][0]["path"], self.diabetes_path)
        self.assertEqual({match["vocabulary"] for match in result["matches"]}, {"SNOMED"})

    def test_metformin_uses_the_rxnorm_node_instead_of_another_branch_or_descendant(self):
        result = self.ontology.match("drugs", "RxNorm", "6809")
        self.assertEqual(result["status"], "direct")
        self.assertEqual([match["path"] for match in result["matches"]], [self.metformin_path])
        self.assertEqual(self.ontology.match("conditions", "RxNorm", "6809")["status"], "not_found")

    def test_recorded_icd_source_code_is_a_labeled_fallback(self):
        result = self.ontology.match("conditions", "SNOMED", "123", {"ICD10CM": ["E11.9"]})
        self.assertEqual(result["status"], "source_code")
        self.assertEqual([match["vocabulary"] for match in result["matches"]], ["ICD10CM"])

    def test_import_preserves_label_encoding_and_missing_index_is_reported(self):
        result = self.ontology.match("measurements", "LOINC", "20564-1")
        self.assertEqual(result["matches"][0]["name"], "Oxygen – saturation")
        missing = I2B2Ontology(self.path.with_name("missing.sqlite3"))
        self.assertEqual(missing.match("conditions", "SNOMED", "44054006"), {
            "status": "unavailable",
            "matches": [],
        })
