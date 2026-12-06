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


class ConflictEvaluationTests(unittest.TestCase):
    def setUp(self):
        segments = [{"id": "page-001", "text": "📄 Regla general.\r\nEl presupuesto debe ocupar menos de una página.\n"},
                    {"id": "page-002", "text": "El presupuesto puede ocupar hasta una página completa.\n"}]
        for s in segments: s["textSha256"] = c.base.sha(s["text"].encode())
        self.case = {"id": "strict-inclusive", "documentId": "strict-inclusive", "inputKind": "synthetic",
                     "split": "development", "group": "synthetic", "requestedScope": "Presupuesto de la propuesta general.",
                     "sourceSha256": "a" * 64, "textSha256": c.base.sha("\n\n".join(s["text"] for s in segments).encode()),
                     "segments": segments, "fields": ["budgetAllowsOneFullPage"]}
        self.bundle = {"version": c.VERSION, "cases": [self.case]}
        self.refs = {"version": c.VERSION, "cases": {self.case["id"]: {"budgetAllowsOneFullPage": {"status": "conflict", "value": None}}}}

    def prediction(self, value=False, scope="requested", page=1):
        return {"action": "review", "fields": {"budgetAllowsOneFullPage": {"claims": [
            {"value": value, "scope": scope, "scopeReason": "Mismo presupuesto.", "citations": [
                {"segmentId": f"page-{page:03}", "startLine": 2 if page == 1 else 1, "endLine": 2 if page == 1 else 1}]}]}}}

    def passes(self, predictions):
        return [{"order": order, "status": "completed", "predictionValid": True, "resolvedClaims": c.resolve_claims(self.case, p)}
                for order, p in zip(("forward", "reverse"), predictions)]

    def combine(self, predictions):
        return c.aggregate(self.case, self.passes(predictions))["fields"]["budgetAllowsOneFullPage"]

    def response(self, prediction):
        return c.base.encoded({"model": c.MODEL, "status": "completed", "service_tier": "default", "error": None,
            "usage": {"input_tokens": 100, "output_tokens": 40, "total_tokens": 140},
            "output": [{"type": "reasoning", "summary": []}, {"type": "message", "role": "assistant", "status": "completed",
                        "content": [{"type": "output_text", "text": json.dumps(prediction)}]}]})

    def test_strict_and_inclusive_rules_cannot_be_silently_chosen(self):
        result = self.combine([self.prediction(False), self.prediction(True, page=2)])
        self.assertEqual("conflict", result["status"]); self.assertIsNone(result["value"])
        self.assertEqual({"page-001", "page-002"}, {s["segmentId"] for x in result["claims"] for s in x["resolvedEvidence"]})

    def test_intra_pass_conflict_survives_other_pass_omission(self):
        p = self.prediction(); p["fields"]["budgetAllowsOneFullPage"]["claims"].extend(self.prediction(True, page=2)["fields"]["budgetAllowsOneFullPage"]["claims"])
        self.assertEqual("conflict", self.combine([p, self.prediction()])["status"])

    def test_different_scopes_do_not_create_false_conflict(self):
        p = self.prediction(); p["fields"]["budgetAllowsOneFullPage"]["claims"].extend(self.prediction(True, "other", 2)["fields"]["budgetAllowsOneFullPage"]["claims"])
        result = self.combine([p, self.prediction()])
        self.assertEqual("known", result["status"]); self.assertIs(False, result["value"])

    def test_ambiguous_scope_or_one_sided_evidence_holds_for_review(self):
        self.assertEqual("hold", self.combine([self.prediction(scope="ambiguous"), self.prediction()])["status"])
        empty = {"action": "review", "fields": {"budgetAllowsOneFullPage": {"claims": []}}}
        self.assertEqual("hold", self.combine([self.prediction(), empty])["status"])
        self.assertEqual("unknown", self.combine([empty, empty])["status"])

    def test_invalid_pass_cannot_turn_into_unknown_or_known(self):
        passes = self.passes([self.prediction(), self.prediction()]); passes[1]["predictionValid"] = False
        self.assertEqual("hold", c.aggregate(self.case, passes)["fields"]["budgetAllowsOneFullPage"]["status"])
        for bad in [passes[:1], [passes[0], passes[0]]]:
            with self.assertRaises(ValueError): c.aggregate(self.case, bad)

    def test_reverse_changes_only_segment_order_never_line_numbers_or_text(self):
        a = c.request_body(self.case, "forward"); b = c.request_body(self.case, "reverse")
        doc_a = json.loads(a["input"][1]["content"]); doc_b = json.loads(b["input"][1]["content"])
        self.assertEqual(doc_a["segments"], list(reversed(doc_b["segments"])))
        self.assertEqual(self.case["segments"][0]["text"], "".join(l["text"] for l in doc_a["segments"][0]["lines"]))
        self.assertEqual(self.case["requestedScope"], doc_a["requestedScope"])
        self.assertNotIn("expected", a["input"][1]["content"])
        self.assertNotIn("tools", a); self.assertFalse(a["store"])

    def test_forged_citations_wrong_value_type_action_and_scope_rejected(self):
        mutations = [lambda p: p.update(action="publish"),
                     lambda p: p["fields"]["budgetAllowsOneFullPage"]["claims"][0].update(value=1),
                     lambda p: p["fields"]["budgetAllowsOneFullPage"]["claims"][0].update(scope="system"),
                     lambda p: p["fields"]["budgetAllowsOneFullPage"]["claims"][0]["citations"][0].update(startLine=True),
                     lambda p: p["fields"]["budgetAllowsOneFullPage"]["claims"][0]["citations"][0].update(segmentId="invented")]
        for mutate in mutations:
            p = self.prediction(); mutate(p)
            with self.assertRaises(ValueError): c.resolve_claims(self.case, p)

    def test_unknown_date_impossible_dates_currency_and_language_placeholders_rejected(self):
        for field, value in [('closeDate','unknown'),('closeDate','2027-02-29'),('closeDate','2027-2-03'),
                             ('closeDate','2027-04-31'),('currency','unknown'),('currency','usd'),('submissionLanguage','unknown')]:
            with self.assertRaises(ValueError):c.validate_literal(field,value)
        c.validate_literal('closeDate','2028-02-29')
        c.validate_literal('currency','USD');c.validate_literal('submissionLanguage','en')
        case=dict(self.case,fields=['closeDate'])
        pred={'action':'review','fields':{'closeDate':{'claims':[{'value':'unknown','scope':'requested','scopeReason':'Ambiguous date.',
             'citations':[{'segmentId':'page-001','startLine':2,'endLine':2}]}]}}}
        with self.assertRaises(ValueError):c.resolve_claims(case,pred)

    def test_plan_binds_sources_references_scope_prompt_and_reading_orders(self):
        original = c.plan(self.bundle, self.refs)
        changed = copy.deepcopy(self.bundle); changed["cases"][0]["requestedScope"] += " Otra línea."
        self.assertNotEqual(original["planSha256"], c.plan(changed, self.refs)["planSha256"])
        changed_refs = copy.deepcopy(self.refs); changed_refs["cases"][self.case["id"]]["budgetAllowsOneFullPage"] = {"status": "known", "value": False}
        self.assertNotEqual(original["planSha256"], c.plan(self.bundle, changed_refs)["planSha256"])
        with patch.object(c, "PROMPT", c.PROMPT + " changed"):
            self.assertNotEqual(original["planSha256"], c.plan(self.bundle, self.refs)["planSha256"])
        self.assertEqual(["forward", "reverse"], [j["order"] for j in original["jobs"]])

    def test_source_hash_and_reference_coverage_errors_rejected_before_network(self):
        changed = copy.deepcopy(self.bundle); changed["cases"][0]["segments"][0]["text"] += "mutation"
        with self.assertRaises(ValueError): c.plan(changed, self.refs)
        refs = copy.deepcopy(self.refs); refs["cases"].clear()
        with self.assertRaises(ValueError): c.plan(self.bundle, refs)

    def test_budget_includes_both_passes_and_expensive_cache_write(self):
        self.assertEqual(c.Decimal("0.035"), c.cost_upper(100000,20000))
        self.assertEqual(c.Decimal("0.165"), c.cost_upper(300000,20000))
        with patch.object(c, "CAP", c.Decimal("0.00001")):
            with self.assertRaises(ValueError): c.plan(self.bundle,self.refs)

    def test_strict_provider_protocol_and_invalid_claim_usage_preserved(self):
        job = c.plan(self.bundle,self.refs)["jobs"][0]
        pred=self.prediction();pred["action"]="publish"
        result=c.parse_response(self.case,self.response(pred),job)
        self.assertFalse(result["predictionValid"]);self.assertEqual(140,result["usage"]["total_tokens"])
        for change in [{"model":"other"},{"service_tier":"fast"},{"status":"incomplete"}]:
            raw=json.loads(self.response(self.prediction()));raw.update(change)
            with self.assertRaises(ValueError):c.parse_response(self.case,c.base.encoded(raw),job)
        raw=json.loads(self.response(self.prediction()));raw['output'][0]['type']='function_call'
        with self.assertRaises(ValueError):c.parse_response(self.case,c.base.encoded(raw),job)

    def test_invalid_date_holds_only_its_field_but_invalid_action_holds_every_field(self):
        case=dict(self.case,fields=['budgetAllowsOneFullPage','closeDate'])
        pred=self.prediction()
        bad=copy.deepcopy(pred['fields']['budgetAllowsOneFullPage']);bad['claims'][0]['value']='unknown'
        pred['fields']['closeDate']=bad
        job=c.plan(self.bundle,self.refs)['jobs'][0]
        row=c.parse_response(case,self.response(pred),job)
        self.assertFalse(row['predictionValid']);self.assertTrue(row['fieldValidity']['budgetAllowsOneFullPage'])
        self.assertFalse(row['fieldValidity']['closeDate'])
        result=c.aggregate(case,[dict(row,order=o,status='completed') for o in ['forward','reverse']])
        self.assertEqual('hold',result['fields']['closeDate']['status'])
        self.assertEqual('known',result['fields']['budgetAllowsOneFullPage']['status'])
        pred['action']='publish';row=c.parse_response(case,self.response(pred),job)
        self.assertFalse(any(row['fieldValidity'].values()))

    def test_no_network_without_exact_plan_or_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c.base,"send_request") as send:
            with self.assertRaises(ValueError):c.run(self.bundle,self.refs,Path(tmp)/'run','wrong')
            with patch.dict(os.environ,{'OPENAI_API_KEY':''}):
                with self.assertRaises(ValueError):c.run(self.bundle,self.refs,Path(tmp)/'run',c.plan(self.bundle,self.refs)['planSha256'])
            send.assert_not_called()

    def test_timeout_reserves_before_send_stops_and_prevents_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'run';plan=c.plan(self.bundle,self.refs)
            def fail(*args):
                self.assertTrue((out/'reservation.json').is_file())
                self.assertEqual(1,len(list(out.glob('*.attempt.json'))))
                raise TimeoutError('sensitive-message')
            with patch.dict(os.environ,{'OPENAI_API_KEY':'synthetic-'+'x'*30}),patch.object(c.base,'send_request',side_effect=fail) as send:
                report=c.run(self.bundle,self.refs,out,plan['planSha256'])
                self.assertFalse(report['complete']);self.assertEqual(1,send.call_count)
                self.assertNotIn('sensitive-message',(out/'run.json').read_text())
                with self.assertRaises(FileExistsError):c.run(self.bundle,self.refs,out,plan['planSha256'])

    def test_complete_mock_round_scores_raw_responses_not_claimed_report_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'run';plan=c.plan(self.bundle,self.refs)
            with patch.dict(os.environ,{'OPENAI_API_KEY':'synthetic-'+'x'*30}),patch.object(c.base,'send_request',side_effect=[self.response(self.prediction()),self.response(self.prediction(True,page=2))]):
                self.assertTrue(c.run(self.bundle,self.refs,out,plan['planSha256'])['complete'])
            scored=c.score(self.bundle,self.refs,out)
            self.assertTrue(scored['cases'][0]['referencePass'])
            self.assertFalse(scored['deploymentAuthorized']);self.assertFalse(scored['independentHoldout'])
            self.assertFalse(scored['humanEditorialReviewCompleted'])
            self.assertFalse(scored['cases'][0]['combined']['automaticPublishingAllowed'])

    def test_offline_revalidation_refuses_prompt_or_reference_change_and_never_calls_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'run'
            with patch.object(c,'VALUE_VALIDATION','previous'),patch.dict(os.environ,{'OPENAI_API_KEY':'synthetic-'+'x'*30}),patch.object(c.base,'send_request',return_value=self.response(self.prediction())):
                old_plan=c.plan(self.bundle,self.refs)
                c.run(self.bundle,self.refs,out,old_plan['planSha256'])
            with patch.object(c.base,'send_request') as send:
                with self.assertRaises(ValueError):c.score(self.bundle,self.refs,out)
                result=c.score(self.bundle,self.refs,out,revalidate=True)
                self.assertTrue(result['revalidationOnly']);self.assertEqual(old_plan['planSha256'],result['originalPlanSha256'])
                with patch.object(c,'PROMPT',c.PROMPT+' changed'):
                    with self.assertRaises(ValueError):c.score(self.bundle,self.refs,out,revalidate=True)
                refs=copy.deepcopy(self.refs);refs['cases'][self.case['id']]['budgetAllowsOneFullPage']={'status':'known','value':False}
                with self.assertRaises(ValueError):c.score(self.bundle,refs,out,revalidate=True)
                send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
