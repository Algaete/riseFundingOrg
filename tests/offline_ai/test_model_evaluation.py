import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import model_evaluation as m


class ModelEvaluationTests(unittest.TestCase):
    """Synthetic responses exercise safeguards; these tests do not measure model accuracy."""

    def setUp(self):
        inputs = m.full_documents.dataset()[0]
        self.bundle = {"version": m.VERSION, "cases": []}
        for document_id, kinds in [("anid-idea-2027-pdf", ["native"]),
                                   ("fondave-2027-pdf", ["raw-ocr", "reviewed-ocr"]),
                                   ("amphibian-emergency-pdf", ["raw-ocr", "reviewed-ocr"])]:
            source = next(c for c in inputs["cases"] if c["id"] == document_id)
            for kind in kinds:
                text = "📄 Evidencia sintética única para probar citas. No es una respuesta de IA."
                segments = m.native_segments(text) if kind == "native" else [
                    {"id": "page-%03d" % n, "text": text + str(n),
                     "textSha256": m.sha((text + str(n)).encode())} for n in range(1, source["pageCount"] + 1)]
                combined = ("" if kind == "native" else "\n\n").join(s["text"] for s in segments)
                self.bundle["cases"].append({"id": document_id + "-" + kind, "documentId": document_id,
                    "inputKind": kind, "sourceUrl": source["sourceUrl"], "sourceSha256": source["sourceSha256"],
                    "textSha256": m.sha(combined.encode()), "segments": segments})
        self.pins = {c["id"]: c["textSha256"] for c in self.bundle["cases"]}
        self.patcher = patch.object(m, "PINNED_TEXT", self.pins)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.case = self.bundle["cases"][0]
        self.plan = m.plan(self.bundle)
        self.labels = m.read_json(m.DATA / "chile-document-model-2026-12-03.expected.json")

    def prediction(self, case=None):
        case = case or self.case
        return {"action": "review", "fields": {name: {"status": "unknown", "value": None, "citations": []}
                                                for name in m.REQUESTED[case["documentId"]]}}

    def response(self, prediction=None):
        return {"status": "completed", "model": m.MODEL, "service_tier": "default",
                "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
                "output": [{"type": "message", "role": "assistant", "status": "completed", "content": [
                    {"type": "output_text", "text": json.dumps(prediction or self.prediction())}]}]}

    def execute(self, directory, transport):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key-" + "x" * 32, "OPENAI_PROJECT_ID": ""}), \
                patch.object(m, "send_request", side_effect=transport):
            return m.run(self.bundle, directory, self.plan["planSha256"])

    def test_native_segmentation_preserves_every_character_and_unicode_offset(self):
        text = ("📄 Texto de una página.\n" * 1300) + "fin"
        segments = m.native_segments(text)
        self.assertEqual(text, "".join(s["text"] for s in segments))
        for s in segments:
            self.assertEqual(s["text"], text[s["start"]:s["start"] + len(s["text"])])

    def test_outbound_schema_has_no_labels_tools_storage_or_priority(self):
        body = m.request_body(self.case)
        self.assertFalse(body["store"])
        self.assertEqual("default", body["service_tier"])
        self.assertNotIn("tools", body)
        self.assertNotIn("230000000", m.encoded(body).decode())
        self.assertEqual(m.MODEL, body["model"])
        def visit(node):
            if isinstance(node, dict):
                if node.get("type") == "object":
                    self.assertFalse(node["additionalProperties"])
                    self.assertEqual(set(node["properties"]), set(node["required"]))
                for child in node.values(): visit(child)
            elif isinstance(node, list):
                for child in node: visit(child)
        visit(body["text"]["format"]["schema"])

    def test_snapshot_mutation_removal_reorder_and_rehashed_replacement_rejected(self):
        mutations = [lambda b: b["cases"].pop(), lambda b: b["cases"].reverse(),
                     lambda b: b["cases"][0].update(sourceUrl="https://example.com"),
                     lambda b: b["cases"][0]["segments"][0].update(text="changed")]
        for mutation in mutations:
            b = copy.deepcopy(self.bundle); mutation(b)
            with self.assertRaises(ValueError): m.plan(b)
        b = copy.deepcopy(self.bundle)
        b["cases"][0]["segments"] = m.native_segments("Reemplazo con hash internamente coherente")
        b["cases"][0]["textSha256"] = b["cases"][0]["segments"][0]["textSha256"]
        with self.assertRaises(ValueError): m.plan(b)

    def test_cost_or_prompt_change_requires_new_fingerprint_and_cap_checked(self):
        with patch.object(m, "PROMPT", m.PROMPT + " Nuevo prompt"):
            self.assertNotEqual(self.plan["planSha256"], m.plan(self.bundle)["planSha256"])
        with patch.object(m, "RUN_CAP_USD", m.Decimal("0.0001")):
            with self.assertRaises(ValueError): m.plan(self.bundle)

    def test_unique_literal_quote_resolves_unicode_start(self):
        pred = self.prediction()
        pred["fields"]["cashMax"] = {"status": "known", "value": 1, "citations": [
            {"segmentId": "segment-001", "quote": "Evidencia sintética única"}]}
        result = m.validate_prediction(self.case, pred)
        self.assertEqual(2, result["cashMax"][0]["start"])

    def test_invented_ambiguous_overlapping_or_wrong_segment_quote_rejected(self):
        for quote, segment in [("inventada", "segment-001"), ("Evidencia sintética única", "page-001")]:
            pred = self.prediction()
            pred["fields"]["cashMax"] = {"status": "known", "value": 1, "citations": [{"segmentId": segment, "quote": quote}]}
            with self.assertRaises(ValueError): m.validate_prediction(self.case, pred)
        case = copy.deepcopy(self.case); case["segments"][0]["text"] = "aaaaaaaaa"
        pred["fields"]["cashMax"]["citations"] = [{"segmentId": "segment-001", "quote": "aaaaaaaa"}]
        with self.assertRaises(ValueError): m.validate_prediction(case, pred)

    def test_unknown_conflict_known_and_boolean_number_contracts(self):
        variants = [{"status": "known", "value": True, "citations": []},
                    {"status": "unknown", "value": 4, "citations": []},
                    {"status": "conflict", "value": None, "citations": []},
                    {"status": "known", "value": 4, "citations": []}]
        for field in variants:
            pred = self.prediction(); pred["fields"]["cashMax"] = field
            with self.assertRaises(ValueError): m.validate_prediction(self.case, pred)
        pred = self.prediction(); pred["action"] = "publish"
        with self.assertRaises(ValueError): m.validate_prediction(self.case, pred)

    def test_provider_incomplete_refusal_model_tier_usage_and_tool_rejected(self):
        mutations = [lambda r: r.update(status="incomplete"), lambda r: r.update(model="gpt-4.1-mini"),
                     lambda r: r.update(service_tier="priority"),
                     lambda r: r["output"][0]["content"][0].update(type="refusal"),
                     lambda r: r["output"][0].update(type="function_call"),
                     lambda r: r["usage"].update(input_tokens=True),
                     lambda r: r["usage"].update(total_tokens=1),
                     lambda r: r["usage"].update(input_tokens=10**8, total_tokens=10**8 + 20)]
        for mutate in mutations:
            response = self.response(); mutate(response)
            with self.assertRaises(ValueError): m.parse_response(self.case, m.encoded(response), self.plan["requests"][0])

    def test_bad_prediction_keeps_provider_usage_but_cannot_pass(self):
        pred = self.prediction(); pred["fields"]["cashMax"] = {"status": "known", "value": 1, "citations": []}
        result = m.parse_response(self.case, m.encoded(self.response(pred)), self.plan["requests"][0])
        self.assertFalse(result["predictionValid"])
        self.assertEqual("0.000072", result["costUsdUpperEstimate"])

    def test_no_call_without_matching_plan_and_credential(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(m, "send_request") as send:
            target = Path(directory) / "attempt"
            with self.assertRaises(ValueError): m.run(self.bundle, target, "wrong")
            with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
                with self.assertRaises(ValueError): m.run(self.bundle, target, self.plan["planSha256"])
            send.assert_not_called()
            self.assertFalse(target.exists())

    def test_timeout_reservation_survives_no_retry_and_directory_cannot_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "attempt"
            def timeout(*args):
                self.assertTrue((target / "reservation.json").is_file())
                self.assertTrue((target / (self.case["id"] + ".attempt.json")).is_file())
                raise TimeoutError("secret-token-must-not-be-logged")
            result = self.execute(target, timeout)
            self.assertFalse(result["complete"])
            self.assertFalse(result["liveModelEvaluated"])
            self.assertEqual(1, result["attemptedRequests"])
            self.assertEqual(self.plan["reservedUsd"], result["reservedUsd"])
            self.assertNotIn("secret-token", (target / "run.json").read_text())
            with self.assertRaises(FileExistsError): self.execute(target, timeout)

    def test_complete_mock_run_scores_all_32_fields_without_claiming_entailment(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "attempt"
            def respond(body, *args):
                outbound = json.loads(body)
                case = json.loads(outbound["input"][1]["content"])
                return m.encoded(self.response(self.prediction(case)))
            run = self.execute(target, respond)
            self.assertTrue(run["complete"])
            result = m.score(self.bundle, target)
            self.assertEqual(32, sum(r["criticalFields"] for r in result["cases"]))
            self.assertEqual(30, result["criticalErrors"])  # Only the two unknown monetary limits match.
            self.assertFalse(result["citationEntailmentReviewed"])
            self.assertFalse(result["independentHoldout"])
            self.assertFalse(result["deploymentAuthorized"])

    def test_redirects_disabled_and_labels_cover_exactly_requested_fields(self):
        self.assertIsNone(m.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://other.example"))
        for document, requested in m.REQUESTED.items():
            self.assertEqual(set(requested), set(self.labels["documents"][document]))

    def test_duplicate_response_keys_and_nonfinite_numbers_rejected(self):
        for raw in [b'{"status":"completed","status":"completed"}', b'{"value":NaN}']:
            with self.assertRaises(ValueError): m.parse_response(self.case, raw, self.plan["requests"][0])


if __name__ == "__main__":
    unittest.main()
