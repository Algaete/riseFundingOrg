import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import conflict_evaluation as c
import editorial_export as e
import geography_policy as g
import test_geography_policy as geo_tests


class EditorialExportTests(unittest.TestCase):
    def test_export_reparses_raw_responses_and_omits_gold_answers_and_evaluation_scores(self):
        helper = geo_tests.GeographyPolicyTests()
        case = helper.case()
        case["sourceUrl"] = "https://example.invalid/synthetic"
        bundle, refs = {"version": g.VERSION, "cases": [case]}, helper.refs(case)
        prediction = helper.prediction(case)
        raw = c.base.encoded({"model": c.MODEL, "status": "completed", "service_tier": "default", "error": None,
            "usage": {"input_tokens": 100, "output_tokens": 40, "total_tokens": 140},
            "output": [{"type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": json.dumps(prediction)}]}]})
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "round"
            plan = c.plan(bundle, refs)
            with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic-" + "x" * 30}), patch.object(c.base, "send_request", return_value=raw):
                c.run(bundle, refs, out, plan["planSha256"])
            # A corrupted saved convenience result must not influence the export.
            for job in plan["jobs"]: (out / (job["id"] + ".result.json")).write_text('{"fields":{"fake":"gold"}}')
            with patch.object(c.base, "send_request") as send:
                report = e.export(bundle, refs, out, case["id"])
                send.assert_not_called()
            self.assertIs(True, report["fields"]["applicantCountryEligible"]["value"])
            self.assertIsNone(refs["cases"][case["id"]]["applicantCountryEligible"]["value"])
            self.assertEqual(case["segments"], report["segments"])
            self.assertEqual(case["geographyContext"], report["geographyContext"])
            for forbidden in ["referencePass", "fieldMatches", "expected", "costUsd", "automaticPublishing"]:
                self.assertNotIn(forbidden, json.dumps(report))
            changed = copy.deepcopy(bundle); changed["cases"][0]["requestedScope"] = "A different grant"
            with self.assertRaises(ValueError): e.export(changed, refs, out, case["id"])
            (out / (plan["jobs"][0]["id"] + ".response.json")).write_text('{}')
            with self.assertRaises((ValueError, KeyError)): e.export(bundle, refs, out, case["id"])


if __name__ == "__main__":
    unittest.main()
