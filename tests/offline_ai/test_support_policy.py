import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import conflict_evaluation as c
import support_policy as policy


class SupportPolicyTests(unittest.TestCase):
    def case(self, field, text, scoped=True):
        segment = {"id": "source", "text": text, "textSha256": c.base.sha(text.encode())}
        return {"id": "support", "documentId": "support", "inputKind": "synthetic", "split": "development",
                "group": "synthetic", "sourceSha256": "a" * 64, "textSha256": segment["textSha256"],
                "requestedScope": "Current NGO grant.", "segments": [segment], "fields": [field],
                **({"evidencePolicy": policy.NAME} if scoped else {})}

    def claim(self, value, role=None, lines=(1, 1), **extra):
        return {"value": value, "scope": "requested", "scopeReason": "Current program.",
                "citations": [{"segmentId": "source", "startLine": lines[0], "endLine": lines[1]}],
                **({"evidenceRole": role} if role else {}), **extra}

    def resolve(self, case, claims):
        field = case["fields"][0]
        return c.resolve_claims(case, {"action": "review", "fields": {field: {"claims": claims}}})

    def combine(self, case, claims):
        resolved = self.resolve(case, claims)
        return c.aggregate(case, [{"order": order, "status": "completed", "predictionValid": True,
                                   "resolvedClaims": resolved} for order in ("forward", "reverse")])["fields"][case["fields"][0]]

    def test_equipment_guidance_and_organization_budgets_never_become_cash_caps(self):
        case = self.case("cashMax", "Equipment valued at US$1,500. Cash considered exceptionally.\n")
        for role in ("equipment_value", "cash_guidance", "organization_budget", "aggregate_budget", "historical_award", "other"):
            result = self.combine(case, [self.claim(1500, role)])
            self.assertEqual("unknown", result["status"])
            self.assertEqual("requested", result["claims"][0]["declaredScope"])
            self.assertEqual("other", result["claims"][0]["scope"])

    def test_real_cash_cap_remains_known_but_fabricated_number_is_rejected(self):
        case = self.case("cashMax", "Maximum cash grant: US$25,000 per project.\n")
        self.assertEqual(25000, self.combine(case, [self.claim(25000, "cash_hard_cap")])["value"])
        with self.assertRaises(ValueError): self.resolve(case, [self.claim(1500, "cash_hard_cap")])
        case = self.case("cashMax", "Cash requests are considered exceptionally.\n")
        with self.assertRaises(ValueError): self.resolve(case, [self.claim(1500, "cash_hard_cap")])

    def test_literal_check_handles_grouping_without_partial_decimal_or_identifier_matches(self):
        for text in ("US$25,000", "$25.000", "CLP 25 000", "25\u00a0000 euros", "25000"):
            self.assertTrue(policy.contains_amount(25000, [text]), text)
        self.assertTrue(policy.contains_amount(1000000, ["$1.000.000.- (un millón de pesos). "]))
        self.assertTrue(policy.contains_amount(25000, ["Maximum 25000."]))
        for value, text in ((1500, "1.500,50"), (1, "1.500,50"), (500, "1500"), (500, "1500.00"),
                            (25000, "25000abc"), (25000, "abc25000"), (1500, "1,50,0"), (25, "25.000abc")):
            self.assertFalse(policy.contains_amount(value, [text]), text)

    def test_currency_of_equipment_is_usable_without_cash_cap(self):
        case = self.case("currency", "We provide equipment valued in US dollars.\n")
        self.assertEqual("USD", self.combine(case, [self.claim("USD", "support_currency")])["value"])
        self.assertEqual("unknown", self.combine(case, [self.claim("USD", "unrelated_currency")])["status"])

    def test_inventory_over_eight_keeps_every_exclusion_and_late_conflicting_claim(self):
        case = self.case("cashMax", "Equipment value 500. Cash cap 1000. Conflicting cash cap 2000.\n")
        excluded = [self.claim(500, "equipment_value") for _ in range(30)]
        result = self.combine(case, excluded + [self.claim(1000, "cash_hard_cap"), self.claim(2000, "cash_hard_cap")])
        self.assertEqual("conflict", result["status"])
        self.assertEqual(64, len(result["claims"]))
        self.assertEqual("unknown", self.combine(case, excluded)["status"])
        with self.assertRaises(ValueError): self.resolve(case, excluded + [self.claim(500, "equipment_value")] * 3)

    def test_legacy_inventory_limit_remains_eight(self):
        case = self.case("cashMax", "Maximum monetary support is 500 per project.\n", scoped=False)
        self.resolve(case, [self.claim(500)] * 8)
        with self.assertRaises(ValueError): self.resolve(case, [self.claim(500)] * 9)

    def test_external_country_rules_hold_while_thematic_conditions_are_preserved(self):
        case = self.case("eligibleForChile", "Worldwide subject to the external sanctioned-country list.\n")
        claim = self.claim(True, "external_country_rule", conditions=["Check external country list."])
        self.assertEqual("hold", self.combine(case, [claim])["status"])
        case = self.case("eligibleForChile", "Worldwide funding for conservation projects only.\n")
        claim = self.claim(True, "explicit_inclusion", conditions=["Conservation projects only."])
        result = self.combine(case, [claim])
        self.assertIs(True, result["value"])
        self.assertEqual(claim["conditions"], result["claims"][0]["conditions"])

    def test_incidental_country_is_excluded_and_opposing_geographic_rules_conflict(self):
        case = self.case("eligibleForChile", "All countries are eligible. Chile is explicitly excluded.\n")
        incidental = self.claim(True, "incidental_country", conditions=[])
        self.assertEqual("unknown", self.combine(case, [incidental])["status"])
        claims = [self.claim(True, "explicit_inclusion", conditions=[]), self.claim(False, "explicit_exclusion", conditions=[])]
        self.assertEqual("conflict", self.combine(case, claims)["status"])
        with self.assertRaises(ValueError): self.resolve(case, [self.claim(True, "explicit_exclusion", conditions=[])])

    def test_categories_conditions_and_schema_cannot_be_omitted_or_forged(self):
        case = self.case("eligibleForChile", "All countries are eligible for funding.\n")
        good = self.claim(True, "explicit_inclusion", conditions=[])
        for mutate in (lambda x: x.pop("conditions"), lambda x: x.update(conditions="all"),
                       lambda x: x.update(conditions=["x"] * 7), lambda x: x.update(evidenceRole="publish")):
            claim = copy.deepcopy(good); mutate(claim)
            with self.assertRaises((ValueError, TypeError)): self.resolve(case, [claim])
        expected = c.schema(case)["properties"]["fields"]["properties"]["eligibleForChile"]["properties"]["claims"]["items"]
        self.assertIn("evidenceRole", expected["required"]); self.assertIn("conditions", expected["required"])

    def test_overlaps_union_exact_lines_preserving_original_citations_and_contradictions(self):
        case = self.case("cashMax", "Maximum is 25000.\nMaximum is 30000.\nOther context here.\n", scoped=False)
        first = self.claim(25000, lines=(1, 2))
        first["citations"].append({"segmentId": "source", "startLine": 2, "endLine": 3})
        result = self.combine(case, [first, self.claim(30000, lines=(2, 2))])
        self.assertEqual("conflict", result["status"])
        self.assertEqual(2, len(result["claims"][0]["citations"]))
        spans = result["claims"][0]["resolvedEvidence"]
        self.assertEqual(1, len(spans)); self.assertEqual(case["segments"][0]["text"], spans[0]["quote"])
        self.assertEqual(first["citations"][0]["endLine"], 2)

    def test_invalid_original_range_or_oversized_union_still_rejected(self):
        case = self.case("cashMax", "Maximum is 25000.\nx\n", scoped=False)
        claim = self.claim(25000, lines=(1, 2)); claim["citations"].append({"segmentId": "source", "startLine": 2, "endLine": 2})
        with self.assertRaises(ValueError): self.resolve(case, [claim])
        case = self.case("cashMax", "a" * 600 + "\n" + "b" * 300 + "\n" + "c" * 600 + "\n", scoped=False)
        claim = self.claim(25000, lines=(1, 2)); claim["citations"].append({"segmentId": "source", "startLine": 2, "endLine": 3})
        with self.assertRaises(ValueError): self.resolve(case, [claim])

    def test_profile_prompt_and_categories_are_bound_into_request_hashes(self):
        case = self.case("cashMax", "Maximum cash grant: USD 25000 per project.\n")
        bundle = {"version": c.VERSION, "cases": [case]}
        refs = {"version": c.VERSION, "cases": {"support": {"cashMax": {"status": "known", "value": 25000}}}}
        original = c.plan(bundle, refs)
        with patch.object(policy, "PROMPT", policy.PROMPT + " changed"):
            self.assertNotEqual(original["planSha256"], c.plan(bundle, refs)["planSha256"])
        legacy = copy.deepcopy(bundle); legacy["cases"][0].pop("evidencePolicy")
        self.assertNotEqual(original["planSha256"], c.plan(legacy, refs)["planSha256"])
        self.assertNotIn("expected", json.dumps(c.request_body(case, "forward")))
        case["evidencePolicy"] = "unrecognized"
        with self.assertRaises(ValueError): c.plan(bundle, refs)


if __name__ == "__main__":
    unittest.main()
