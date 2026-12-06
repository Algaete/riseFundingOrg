import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import evidence_evaluation as e


class EvidenceEvaluationTests(unittest.TestCase):
    """Synthetic checks of evidence and spending controls; not model-quality results."""

    def setUp(self):
        source = {"version": e.base.VERSION, "cases": []}
        sources = e.base.full_documents.dataset()[0]["cases"]
        for doc, kinds in [("anid-idea-2027-pdf", ["native"]), ("fondave-2027-pdf", ["raw-ocr", "reviewed-ocr"]),
                           ("amphibian-emergency-pdf", ["raw-ocr", "reviewed-ocr"])]:
            original = next(c for c in sources if c["id"] == doc)
            for kind in kinds:
                text = "📄 Evidencia de prueba.\r\nAporte de asociadas: 12%.\nFin de reglas.\n"
                segments = e.base.native_segments(text) if kind == "native" else [
                    {"id": "page-%03d" % n, "text": text + str(n), "textSha256": e.base.sha((text + str(n)).encode())}
                    for n in range(1, original["pageCount"] + 1)]
                full = ("" if kind == "native" else "\n\n").join(s["text"] for s in segments)
                source["cases"].append({"id": doc + "-" + kind, "documentId": doc, "inputKind": kind,
                    "sourceUrl": original["sourceUrl"], "sourceSha256": original["sourceSha256"],
                    "textSha256": e.base.sha(full.encode()), "segments": segments})
        self.pins = patch.object(e.base, "PINNED_TEXT", {c["id"]: c["textSha256"] for c in source["cases"]})
        self.pins.start(); self.addCleanup(self.pins.stop)
        self.bundle = e.make_bundle(source)
        self.case = self.bundle["cases"][0]
        self.plan = e.plan(self.bundle)

    def prediction(self, case=None):
        return {"action": "review", "fields": {f: {"status": "unknown", "value": None, "citations": []}
                for f in (case or self.case)["fields"]}}

    def response(self, model, prediction=None):
        return {"model": model, "status": "completed", "service_tier": "default", "error": None,
                "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
                "output": [{"type": "message", "role": "assistant", "status": "completed", "content": [
                    {"type": "output_text", "text": json.dumps(prediction or self.prediction())}]}]}

    def test_numbered_lines_preserve_every_character_and_unicode_offsets(self):
        numbered = e.numbered(self.case)
        self.assertEqual(self.case["segments"][0]["text"], "".join(x["text"] for x in numbered["segments"][0]["lines"]))
        pred = self.prediction()
        pred["fields"]["associatedPercentOfRequestedSubsidy"] = {"status": "known", "value": 12,
            "citations": [{"segmentId": "segment-001", "startLine": 2, "endLine": 2}]}
        resolved = e.resolve(self.case, pred)["associatedPercentOfRequestedSubsidy"][0]
        self.assertEqual("Aporte de asociadas: 12%.\n", resolved["quote"])
        self.assertEqual(resolved["quote"], self.case["segments"][0]["text"][resolved["start"]:resolved["end"]])

    def test_out_of_range_boolean_wrong_segment_duplicate_or_overlapping_citations_rejected(self):
        valid = {"segmentId": "segment-001", "startLine": 1, "endLine": 2}
        bad = [dict(valid, startLine=0), dict(valid, startLine=True), dict(valid, endLine=99),
               dict(valid, startLine=3), dict(valid, segmentId="page-001"), dict(valid, quote="invented")]
        for citation in bad:
            pred = self.prediction(); pred["fields"]["cashMax"] = {"status": "known", "value": 1, "citations": [citation]}
            with self.assertRaises(ValueError): e.resolve(self.case, pred)
        for cites in [[valid, valid], [valid, dict(valid, startLine=2, endLine=3)]]:
            pred["fields"]["cashMax"] = {"status": "conflict", "value": None, "citations": cites}
            with self.assertRaises(ValueError): e.resolve(self.case, pred)

    def test_conflict_resolves_distinct_original_spans_and_unknown_cannot_invent(self):
        pred = self.prediction(); pred["fields"]["cashMax"] = {"status": "conflict", "value": None, "citations": [
            {"segmentId": "segment-001", "startLine": 1, "endLine": 1},
            {"segmentId": "segment-001", "startLine": 2, "endLine": 2}]}
        self.assertEqual(2, len(e.resolve(self.case, pred)["cashMax"]))
        for change in [{"status": "unknown"}, {"value": 10}, {"citations": []}]:
            bad = copy.deepcopy(pred); bad["fields"]["cashMax"].update(change)
            with self.assertRaises(ValueError): e.resolve(self.case, bad)

    def test_inputs_and_schema_do_not_include_expected_answers_or_tools(self):
        for model in e.MODELS:
            body = e.request_body(self.case, model)
            self.assertFalse(body["store"]); self.assertNotIn("tools", body)
            self.assertEqual("default", body["service_tier"])
            self.assertNotIn("expected", e.base.encoded(body).decode())
            self.assertNotIn("230000000", e.base.encoded(body).decode())
            self.assertEqual(model == "gpt-6-luna", "reasoning" in body)
            self.assertNotIn("quote", body["text"]["format"]["schema"]["properties"]["fields"]["properties"]["cashMax"]["properties"]["citations"]["items"]["properties"])

    def test_mutation_rehash_reorder_or_fixture_change_rejected(self):
        for mutation in [lambda b: b["cases"].reverse(), lambda b: b["cases"][5]["segments"][0].update(text="changed"),
                         lambda b: b["cases"][0]["fields"].append("closeDate")]:
            b = copy.deepcopy(self.bundle); mutation(b)
            with self.assertRaises(ValueError): e.plan(b)

    def test_reference_change_and_prompt_change_invalidate_plan(self):
        with patch.object(e, "PROMPT", e.PROMPT + " New instruction"):
            self.assertNotEqual(self.plan["planSha256"], e.plan(self.bundle)["planSha256"])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "labels.json"; data = e.base.read_json(e.REFERENCES)
            data["cases"][self.case["id"]]["input"]["cashMax"]["value"] = 1
            p.write_text(json.dumps(data))
            with patch.object(e, "REFERENCES", p):
                self.assertNotEqual(self.plan["planSha256"], e.plan(self.bundle)["planSha256"])

    def test_round_cap_cache_write_and_long_context_premiums(self):
        self.assertEqual(e.Decimal("0.0225"), e.cost_upper("gpt-6-luna", 100000, 20000))
        self.assertEqual(e.Decimal("0.090"), e.cost_upper("gpt-6-luna", 300000, 20000))
        self.assertEqual(18, len(self.plan["jobs"]))
        with patch.object(e, "CAP", e.Decimal("0.00001")):
            with self.assertRaises(ValueError): e.plan(self.bundle)

    def test_reasoning_output_allowed_but_tools_refusals_wrong_model_and_usage_rejected(self):
        job = next(j for j in self.plan["jobs"] if j["model"] == "gpt-6-luna")
        response = self.response(job["model"])
        response["output"].insert(0, {"type": "reasoning", "summary": []})
        self.assertTrue(e.parse_response(self.case, e.base.encoded(response), job)["predictionValid"])
        mutations = [lambda r: r.update(status="incomplete"), lambda r: r.update(model="other"),
                     lambda r: r.update(service_tier="fast"), lambda r: r["output"][0].update(type="function_call"),
                     lambda r: r["output"][1]["content"][0].update(type="refusal"),
                     lambda r: r["usage"].update(input_tokens=True), lambda r: r["usage"].update(total_tokens=4)]
        for mutation in mutations:
            r = copy.deepcopy(response); mutation(r)
            with self.assertRaises(ValueError): e.parse_response(self.case, e.base.encoded(r), job)

    def test_bad_prediction_retains_usage_and_is_not_accepted(self):
        job = self.plan["jobs"][0]
        pred = self.prediction(); pred["fields"]["cashMax"] = {"status": "known", "value": True, "citations": []}
        result = e.parse_response(self.case, e.base.encoded(self.response(job["model"], pred)), job)
        self.assertFalse(result["predictionValid"]); self.assertEqual(120, result["usage"]["total_tokens"])

    def test_no_network_without_key_or_exact_plan(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(e.base, "send_request") as send:
            with self.assertRaises(ValueError): e.run(self.bundle, Path(tmp)/"run", "wrong")
            with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
                with self.assertRaises(ValueError): e.run(self.bundle, Path(tmp)/"run", self.plan["planSha256"])
            send.assert_not_called()

    def test_timeout_reserves_first_stops_without_retry_and_refuses_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/"run"
            def timeout(*args):
                self.assertTrue((target/"reservation.json").is_file())
                self.assertEqual(1, len(list(target.glob('*.attempt.json'))))
                raise TimeoutError('credential-must-not-be-logged')
            with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic-"+"x"*30}), patch.object(e.base, "send_request", side_effect=timeout) as send:
                report = e.run(self.bundle, target, self.plan["planSha256"])
                self.assertFalse(report["complete"]); self.assertEqual(1, send.call_count)
                self.assertNotIn('credential-must', (target/'run.json').read_text())
                with self.assertRaises(FileExistsError): e.run(self.bundle, target, self.plan["planSha256"])

    def test_mock_full_run_and_score_do_not_claim_semantic_or_holdout_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/"run"
            def respond(body, *unused):
                body = json.loads(body); document = json.loads(body['input'][1]['content'])['documentId']
                case = next(c for c in self.bundle['cases'] if c['documentId'] == document)
                return e.base.encoded(self.response(body['model'], self.prediction(case)))
            with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic-"+"x"*30}), patch.object(e.base, "send_request", side_effect=respond):
                self.assertTrue(e.run(self.bundle, target, self.plan['planSha256'])['complete'])
            score = e.score(self.bundle, target)
            self.assertEqual(18, len(score['cases']))
            self.assertFalse(score['citationEntailmentReviewed']); self.assertFalse(score['independentHoldout'])
            self.assertFalse(score['deploymentAuthorized'])
            self.assertFalse(all(c['strictInputPass'] for c in score['cases']))


if __name__ == '__main__':
    unittest.main()
