"""Regression coverage for catalog evidence after the draft is approved."""
from contextlib import ExitStack, closing
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agents import terminology_agent
from config import Config
from database.db import get_connection, init_db
from graphs import cohort_graph
from services import cohort_review
from services.catalog_service import CatalogService
from services.retrieval_service import RetrievalService
from services.storage_service import StorageService


class CatalogGroundingTests(unittest.TestCase):
    def setUp(self):
        resources = ExitStack()
        self.addCleanup(resources.close)
        directory = resources.enter_context(TemporaryDirectory())
        resources.enter_context(patch.object(Config, "SQLITE_DB_PATH", str(Path(directory) / "catalog.db")))
        init_db()
        with closing(get_connection()) as db, db:
            db.executemany(
                """INSERT INTO standard_concepts
                   (concept_id, concept_name, vocabulary_id, concept_code, concept_class_id,
                    source_table, standard_concept, total_rows, distinct_persons)
                   VALUES (?, ?, ?, ?, ?, ?, 'S', 10, 5)""",
                [
                    (1, "Type 2 diabetes mellitus", "SNOMED", "44054006", "Disorder", "conditions"),
                    (1, "Type 2 diabetes mellitus", "SNOMED", "44054006", "Disorder", "conditions"),
                    (2, "Well controlled type 1 diabetes mellitus", "SNOMED", "444074000", "Disorder", "conditions"),
                    (3, "Well controlled type 2 diabetes mellitus", "SNOMED", "444110003", "Disorder", "conditions"),
                    (4, "metformin", "RxNorm", "6809", "Ingredient", "drugs"),
                    (5, "metformin hydrochloride 500 MG Oral Tablet", "RxNorm", "861007", "Clinical Drug", "drugs"),
                    (6, "Acute kidney injury", "SNOMED", "14669001", "Disorder", "conditions"),
                    (7, "Acute kidney injury due to trauma", "SNOMED", "726541005", "Disorder", "conditions"),
                    (8, "Ambiguous condition", "SNOMED", "111", "Disorder", "conditions"),
                    (9, "Ambiguous condition", "SNOMED", "222", "Disorder", "conditions"),
                ],
            )
            db.execute(
                """INSERT INTO source_concepts (source_value, mapped_standard_concept_id,
                   mapped_standard_concept_flag, total_rows, source_table)
                   VALUES ('ICD10CM E11', 1, 'S', 10, 'conditions')"""
            )
        catalog = CatalogService()
        catalog.catalog_dir = directory
        Path(directory, "09_source_code_coverage_conditions.csv").write_text(
            "SOURCE_VALUE,MAPPED_STANDARD_CONCEPT_ID\nICD10CM E11,1\nICD9CM 250.00,1\n"
            "ICD9CM 584.9,6\n",
            encoding="utf-8",
        )
        self.retrieval = RetrievalService(catalog)
        resources.enter_context(patch.object(cohort_graph, "_services", (catalog, self.retrieval)))

    def test_approval_is_preserved_through_exact_mapping_and_verification(self):
        state = cohort_graph.initial_cohort_state("Adults with type 2 diabetes, metformin, and AKI")
        draft = {
            "inclusion_criteria": [
                {"id": "I1", "domain": "Demographics", "description": "Age 18 at index"},
                {"id": "I2", "domain": "Diagnoses", "description": "Type 2 diabetes at index",
                 "catalog_terms": ["Type 2 diabetes"]},
                {"id": "I3", "domain": "Medication", "description": "Any metformin exposure",
                 "catalog_terms": ["metformin"]},
                {"id": "I4", "domain": "Condition", "description": "AKI in the next 365 days",
                 "catalog_terms": ["AKI"]},
            ],
            "exclusion_criteria": [
                {"id": "E1", "domain": "Condition", "description": "Exclude type 1 diabetes",
                 "catalog_terms": ["Type 1 diabetes mellitus"]},
            ],
            "index_event": {"domain": "Drug", "description": "Earliest qualifying metformin event",
                            "catalog_terms": ["metformin"]},
            "followup_window": {"days_after_index": 365},
        }
        state["cohort_definition"] = draft
        approved = deepcopy(draft)
        for event in cohort_graph.run_approved_refinement(state):
            update = next(iter(event.values()))
            self.assertNotIn("cohort_definition", update)
            state.update(update)
        self.assertEqual(state["cohort_definition"], approved)
        mappings = {row["criterion_id"]: row for row in state["terminology_mappings"]["terminology_mappings"]}
        self.assertEqual([row["concept_code"] for row in mappings["I2"]["mapped_concepts"]], ["44054006"])
        self.assertEqual(mappings["I2"]["mapped_concepts"][0]["icd10cm_source_codes"], ["E11"])
        self.assertEqual(mappings["I2"]["mapped_concepts"][0]["icd9cm_source_codes"], [])
        self.assertEqual(mappings["I3"]["mapped_concepts"][0]["concept_code"], "6809")
        self.assertEqual(mappings["I4"]["mapped_concepts"][0]["icd9cm_source_codes"], ["584.9"])
        self.assertEqual(mappings["INDEX"]["mapped_concepts"][0]["concept_code"], "6809")
        self.assertEqual(mappings["E1"]["mapped_concepts"], [])
        self.assertEqual(mappings["I1"]["mapped_concepts"], [])
        self.assertEqual(state["verification_results"]["overall_status"], "PARTIALLY_SUPPORTED")

    def test_missing_and_ambiguous_terms_are_not_mapped(self):
        for term in ("Ambiguous condition", "Type 1 diabetes mellitus", "metformin"):
            with self.subTest(term=term):
                mapping = terminology_agent.ground({
                    "inclusion_criteria": [{"description": term, "domain": "conditions"}],
                }, self.retrieval)[0]
                self.assertFalse(mapping["is_mapped"])
                self.assertEqual(mapping["mapped_concepts"], [])
                self.assertTrue(mapping["issues"])

    def test_explicit_source_code_uses_its_standard_concept(self):
        matches = self.retrieval.resolve_term("ICD-10-CM E11", "conditions")
        self.assertEqual([match["concept_code"] for match in matches], ["44054006"])

    def test_repeated_terminology_pass_reads_updated_source_codes(self):
        draft = {"inclusion_criteria": [
            {"description": "Type 2 diabetes mellitus", "domain": "Condition"},
        ]}
        first = terminology_agent.run(draft, self.retrieval)["terminology_mappings"][0]
        self.assertEqual(first["mapped_concepts"][0]["icd10cm_source_codes"], ["E11"])

        source = Path(self.retrieval.catalog.catalog_dir, "09_source_code_coverage_conditions.csv")
        source.write_text("SOURCE_VALUE,MAPPED_STANDARD_CONCEPT_ID\nICD10CM E11.9,1\n", encoding="utf-8")

        second = terminology_agent.run(draft, self.retrieval)["terminology_mappings"][0]
        self.assertEqual(second["mapped_concepts"][0]["icd10cm_source_codes"], ["E11.9"])

    def test_catalog_choice_is_explicit_versioned_and_preserves_the_draft(self):
        draft = {
            "inclusion_criteria": [
                {"id": "I1", "description": "Type 2 diabetes before index", "domain": "Condition",
                 "catalog_terms": ["Type-2 diabetes mellitus"]},
                {"id": "I2", "description": "Confirmed acute kidney injury", "domain": "Condition",
                 "catalog_terms": ["Documented acute kidney injury after consultation"]},
                {"id": "I3", "description": "Ambiguous condition", "domain": "Condition",
                 "catalog_terms": ["Ambiguous condition"]},
            ],
            "followup_window": {"days_after_index": 365},
        }
        state = cohort_graph.initial_cohort_state("Catalog review test")
        state["cohort_definition"] = draft
        state["catalog_review"] = cohort_graph.build_catalog_review(draft)
        original = deepcopy(draft)
        wording, related, ambiguous = state["catalog_review"]
        self.assertEqual([option["concept_id"] for option in wording["options"] if option["can_approve"]], [1])
        self.assertEqual({option["concept_id"] for option in ambiguous["options"]}, {8, 9})
        self.assertIn(6, [option["concept_id"] for option in related["options"]])
        with self.assertRaises(ValueError):
            cohort_review.set_catalog_choice(state, related["id"], 6)
        self.assertEqual(state["catalog_choices"], {})
        before = cohort_graph.refinement_node(state)["grounded_criteria"]
        self.assertTrue(all(not mapping["mapped_concepts"] for mapping in before))

        created = cohort_review.create_review(state, "gpt-6-luna")
        review_id = created["review_id"]
        self.assertIsNotNone(cohort_review.claim_review(review_id, 1))
        updated = cohort_review.set_catalog_choice(state, wording["id"], 1)
        updated = cohort_review.set_catalog_choice(updated, ambiguous["id"], 9)
        saved = cohort_review.save_review(review_id, 1, "drafting", updated)
        self.assertEqual(saved["proposal"], original)
        self.assertIsNone(cohort_review.claim_review(review_id, 1))
        self.assertEqual(cohort_review.current_review(review_id)["catalog_choices"], {wording["id"]: 1, ambiguous["id"]: 9})

        for event in cohort_graph.run_approved_refinement(updated):
            updated.update(next(iter(event.values())))
        self.assertEqual(updated["cohort_definition"], original)
        mappings = updated["terminology_mappings"]["terminology_mappings"]
        self.assertEqual(mappings[0]["mapped_concepts"][0]["match_type"], "reviewed")
        self.assertEqual(mappings[2]["mapped_concepts"][0]["concept_code"], "222")
        self.assertFalse(mappings[1]["mapped_concepts"])

        undone = cohort_review.set_catalog_choice(updated, wording["id"], None)
        self.assertEqual(undone["catalog_choices"], {ambiguous["id"]: 9})
        self.assertEqual(undone["cohort_definition"], original)

    def test_finalize_requires_acknowledgement_for_current_unresolved_mappings(self):
        draft = {
            "inclusion_criteria": [
                {"id": "I1", "description": "Age 18 at index", "domain": "Demographic"},
                {"id": "I2", "description": "Type 2 diabetes", "domain": "Condition",
                 "catalog_terms": ["Type-2 diabetes mellitus"]},
                {"id": "I3", "description": "Recorded AKI during days 1–365", "domain": "Condition",
                 "catalog_terms": ["Documented acute kidney injury"]},
            ],
            "followup_window": {"days_after_index": 365},
        }
        state = cohort_graph.initial_cohort_state("Unresolved mapping confirmation test")
        state["cohort_definition"] = draft
        state["catalog_review"] = cohort_graph.build_catalog_review(draft)
        review_id = cohort_review.create_review(state, "gpt-6-luna")["review_id"]
        self.assertIsNotNone(cohort_review.claim_review(review_id, 1))
        cohort_review.save_review(review_id, 1, "drafting", state)

        with (
            patch.object(CatalogService, "ingest_all"),
            patch.object(StorageService, "sync_catalog"),
            patch.object(cohort_graph, "_services", (self.retrieval.catalog, self.retrieval)),
        ):
            from app import app
        client = app.test_client()

        def decide(version, action, **data):
            return client.post("/api/refine-cohort/review", json={
                "review_id": review_id, "version": version, "action": action, **data,
            })

        first = decide(2, "approve").get_json()
        self.assertTrue(first["confirm_unresolved"])
        self.assertEqual([issue["criterion_id"] for issue in first["unresolved_mappings"]], ["I2", "I3"])
        choice = decide(first["version"], "catalog_choice", issue_id="I2:0", concept_id=1).get_json()
        self.assertEqual([issue["criterion_id"] for issue in choice["unresolved_mappings"]], ["I3"])
        self.assertEqual(decide(first["version"], "approve", unresolved_mapping_ids=["I2:0", "I3:0"]).status_code, 409)

        last = decide(choice["version"], "approve", unresolved_mapping_ids=["I2:0"]).get_json()
        self.assertTrue(last["confirm_unresolved"])
        final = decide(last["version"], "approve", unresolved_mapping_ids=["I3:0"])
        self.assertEqual(final.mimetype, "text/event-stream")
        events = [json.loads(line.removeprefix("data: ")) for line in final.get_data(as_text=True).splitlines()
                  if line.startswith("data: ")]
        self.assertEqual(events[-1]["refined_definition"], draft)
        mappings = events[-1]["terminology_mappings"]["terminology_mappings"]
        self.assertEqual(mappings[1]["mapped_concepts"][0]["concept_code"], "44054006")
        self.assertFalse(mappings[2]["mapped_concepts"])
