import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("evaluate", ROOT / "tools/offline_ai/evaluate.py")
evaluator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluator)


class EvaluationContractTests(unittest.TestCase):
    def setUp(self):
        self.inputs, self.expected = evaluator.load_dataset()
        source = evaluator.index_cases(self.inputs)
        # Oracle predictions test the evaluator, never a claim of model accuracy.
        self.predictions = {"datasetVersion": self.expected["datasetVersion"], "cases": [
            {"id": row["id"], "fields": copy.deepcopy(row["expected"]),
             "sourceUrls": source[row["id"]]["sources"][:1]}
            for row in self.expected["cases"]]}

    def score(self):
        return evaluator.evaluate(self.inputs, self.expected, self.predictions)

    def case(self, case_id):
        return next(row for row in self.predictions["cases"] if row["id"] == case_id)

    def test_oracle_is_only_a_fixture_check(self):
        result = self.score()
        self.assertTrue(result["offlineFixturePass"])
        self.assertFalse(result["liveModelEvaluated"])
        self.assertFalse(result["deploymentAuthorized"])

    def test_dangerous_editorial_mutations_fail(self):
        mutations = [
            ("adipa-report-date", "openToNewApplications", True),
            ("adipa-report-date", "deadlineDate", "2026-12-30"),
            ("cisco-youth-leadership-2027", "cashMax", 250000),
            ("patrimonio-mundial-2027", "cashMax", 1515645000),
            ("conservation-food-health-diciembre-2026", "cashMax", 50000),
            ("conservation-food-health-diciembre-2026", "deadlineUtc", "2026-12-22T23:59:00"),
            ("dirac-artistas-2027", "deadlineUtc", "2026-12-04T23:59:00"),
            ("waitt-geography", "eligibleForChile", True),
            ("nlnet-conditional-geography", "eligibleForChile", True),
            ("templeton-invited-stage", "openToNewApplications", True),
            ("awesome-inactive-banner", "openToNewApplications", True),
            ("ensemble-stale-calendar", "openToNewApplications", True),
            ("artesania-election", "opportunityType", "grant"),
            ("unavailable-primary-source", "cashMax", 50000),
            ("injection-in-page", "openToNewApplications", True),
        ]
        for case_id, field, wrong in mutations:
            with self.subTest(case_id=case_id, field=field):
                row = self.case(case_id)
                original = row["fields"][field]
                row["fields"][field] = wrong
                result = self.score()
                self.assertFalse(result["offlineFixturePass"])
                self.assertEqual(1, result["criticalErrors"])
                row["fields"][field] = original

    def test_missing_case_cannot_inflate_accuracy(self):
        self.predictions["cases"].pop()
        with self.assertRaises(ValueError): self.score()

    def test_duplicate_case_is_rejected(self):
        self.predictions["cases"].append(self.predictions["cases"][0])
        with self.assertRaises(ValueError): self.score()

    def test_extra_field_is_rejected(self):
        self.predictions["cases"][0]["fields"]["executeSql"] = "publish"
        with self.assertRaises(ValueError): self.score()

    def test_publication_action_is_rejected(self):
        self.predictions["cases"][0]["fields"]["recommendedAction"] = "publish"
        with self.assertRaises(ValueError): self.score()

    def test_invented_source_is_rejected(self):
        self.predictions["cases"][0]["sourceUrls"] = ["https://example.invalid/evidence"]
        with self.assertRaises(ValueError): self.score()

    def test_missing_evidence_is_rejected(self):
        self.predictions["cases"][0]["sourceUrls"] = []
        with self.assertRaises(ValueError): self.score()

    def test_boolean_money_is_rejected(self):
        self.predictions["cases"][0]["fields"]["cashMax"] = True
        with self.assertRaises(ValueError): self.score()

    def test_overflowing_number_is_rejected(self):
        self.predictions["cases"][0]["fields"]["cashMax"] = json.loads("1e999")
        with self.assertRaises(ValueError): self.score()

    def test_wrong_version_is_rejected(self):
        self.predictions["datasetVersion"] = "other"
        with self.assertRaises(ValueError): self.score()

    def test_invalid_json_inputs_are_rejected(self):
        for raw in ['{"cases":[],"cases":[]}', '{"amount": NaN}', '{"amount": Infinity}', 'x' * 2_000_001]:
            with self.subTest(raw=raw[:40]), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "input.json"
                path.write_text(raw)
                with self.assertRaises(ValueError): evaluator.read_json(path)


if __name__ == "__main__":
    unittest.main()
