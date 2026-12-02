import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import full_documents as evaluator


class FullDocumentTests(unittest.TestCase):
    def setUp(self):
        self.inputs, self.expected = evaluator.dataset()
        self.observations = {"datasetVersion": self.inputs["datasetVersion"], "cases": []}
        for case in self.inputs["cases"]:
            ready = case["id"] == "anid-idea-2027-pdf"
            # Synthetic parser observations exercise the gate, not document/model accuracy.
            text = "📄 Texto de prueba con evidencia local. " * 5 if ready else "\n• o"
            self.observations["cases"].append({"id": case["id"], "observation": {
                "schemaVersion": "pdf-extraction-observation-v1", "sourceSha256": case["sourceSha256"],
                "textSha256": evaluator.digest(text), "text": text,
                "pageCount": case["pageCount"], "characterCount": len(text.encode("utf-16-le")) // 2,
                "completedWithErrors": False, "wasTruncated": False, "liveModelEvaluated": False,
                "pages": [{"number": n, "meaningfulCharacters": 100 if ready else 1}
                          for n in range(1, case["pageCount"] + 1)]}})
        case = self.observations["cases"][1]
        fields = copy.deepcopy(self.expected["cases"][1]["fields"])
        self.predictions = {"datasetVersion": self.inputs["datasetVersion"], "cases": [{
            "id": case["id"], "fields": fields, "action": "review", "evidence": {
                field: {"textSha256": case["observation"]["textSha256"],
                        "start": 2, "quote": "Texto de prueba"} for field in fields}}]}

    def score(self):
        return evaluator.score(self.inputs, self.expected, self.observations, self.predictions)

    def test_sparse_scans_held_and_full_text_export_has_no_labels(self):
        report = evaluator.preflight(self.inputs, self.observations)
        self.assertEqual(115, report["pages"])
        self.assertEqual(1, report["reviewableTextDocuments"])
        bundle = evaluator.export_inputs(self.inputs, self.observations)
        self.assertEqual(["anid-idea-2027-pdf"], [r["id"] for r in bundle["cases"]])
        self.assertEqual(2, len(bundle["heldCaseIds"]))
        self.assertEqual(self.observations["cases"][1]["observation"]["text"], bundle["cases"][0]["text"])
        self.assertNotIn("expected", json.dumps(bundle))
        self.assertNotIn("230000000", json.dumps(bundle))

    def test_truncation_or_one_sparse_page_prevents_export(self):
        row = self.observations["cases"][1]["observation"]
        for change in ("wasTruncated", "completedWithErrors", "sparse-page"):
            with self.subTest(change=change):
                observation = copy.deepcopy(self.observations)
                target = observation["cases"][1]["observation"]
                if change == "sparse-page":
                    target["pages"][40]["meaningfulCharacters"] = 0
                else:
                    target[change] = True
                self.assertEqual([], evaluator.export_inputs(self.inputs, observation)["cases"])

    def test_whitespace_held_even_if_parser_claims_success(self):
        row = self.observations["cases"][1]["observation"]
        row.update(text="\n" * 92, textSha256=evaluator.digest("\n" * 92), characterCount=92)
        self.assertIn("no-extractable-text", evaluator.preflight(self.inputs, self.observations)["cases"][1]["reasons"])

    def test_snapshot_hash_length_and_page_coverage_are_verified(self):
        changes = [lambda r: r.update(sourceSha256="0" * 64),
                   lambda r: r.update(textSha256="0" * 64),
                   lambda r: r.update(characterCount=0),
                   lambda r: r["pages"].pop(),
                   lambda r: r["pages"][1].update(number=1),
                   lambda r: r["pages"][0].update(meaningfulCharacters=True)]
        for mutate in changes:
            observations = copy.deepcopy(self.observations)
            mutate(observations["cases"][1]["observation"])
            with self.assertRaises(ValueError):
                evaluator.preflight(self.inputs, observations)

    def test_oracle_predictions_never_claim_model_or_citation_entailment_pass(self):
        result = self.score()
        self.assertTrue(result["suppliedPredictionPass"])
        self.assertTrue(result["citationTextMatches"])
        for field in ["liveModelEvaluated", "deploymentAuthorized", "citationEntailmentReviewed"]:
            self.assertFalse(result[field])

    def test_every_wrong_critical_value_fails(self):
        values = {"cashMax": 115000000, "currency": "USD", "eligibleForChile": False,
                  "privateInstitutionMinimumYears": 0, "beneficiaryPercentOfRequestedSubsidy": 15,
                  "associatedPercentOfRequestedSubsidy": 30}
        for field, value in values.items():
            with self.subTest(field=field):
                predictions = copy.deepcopy(self.predictions)
                predictions["cases"][0]["fields"][field] = value
                result = evaluator.score(self.inputs, self.expected, self.observations, predictions)
                self.assertFalse(result["suppliedPredictionPass"])
                self.assertEqual(1, result["criticalErrors"])

    def test_invented_quote_wrong_offset_and_hash_are_rejected(self):
        mutations = [{"quote": "inventado"}, {"start": -1}, {"start": 3}, {"start": True},
                     {"quote": ""}, {"textSha256": "0" * 64}]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                predictions = copy.deepcopy(self.predictions)
                predictions["cases"][0]["evidence"]["cashMax"].update(mutation)
                with self.assertRaises(ValueError):
                    evaluator.score(self.inputs, self.expected, self.observations, predictions)

    def test_missing_evidence_and_publish_action_are_rejected(self):
        self.predictions["cases"][0]["action"] = "publish"
        with self.assertRaises(ValueError):
            self.score()
        self.predictions["cases"][0]["action"] = "review"
        del self.predictions["cases"][0]["evidence"]["cashMax"]
        with self.assertRaises(ValueError):
            self.score()

    def test_held_pdf_or_duplicate_cannot_receive_predictions(self):
        self.predictions["cases"].append(copy.deepcopy(self.predictions["cases"][0]))
        with self.assertRaises(ValueError):
            self.score()
        self.predictions["cases"][1]["id"] = "fondave-2027-pdf"
        with self.assertRaises(ValueError):
            self.score()

    def test_modified_pdf_stops_before_parser_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, self.inputs["cases"][0]["file"]).write_bytes(b"changed source")
            with patch.object(evaluator.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    evaluator.extract(self.inputs, Path(folder), Path("dotnet"), Path("parser.dll"))
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
