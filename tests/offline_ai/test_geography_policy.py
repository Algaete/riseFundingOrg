import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import conflict_evaluation as c
import geography_policy as g
import evidence_blocks as blocks


class GeographyPolicyTests(unittest.TestCase):
    def case(self, text="Organizations in Spain may apply for projects in Kenya.\n", applicant="ES", project="KE"):
        return {"id": "global", "documentId": "global", "inputKind": "synthetic", "split": "development", "group": "synthetic",
                "sourceSha256": "a" * 64, "textSha256": c.base.sha(text.encode()),
                "segments": [{"id": "source", "text": text, "textSha256": c.base.sha(text.encode())}],
                "fields": list(g.FIELDS), "requestedScope": "Current funding round.",
                "evidencePolicy": c.support_policy.NAME, "citationPolicy": blocks.NAME,
                "geographyPolicy": g.NAME, "geographyContext": {"applicantCountry": applicant, "projectCountry": project}}

    def refs(self, case):
        return {"version": g.VERSION, "cases": {case['id']: {f: {"status": "unknown", "value": None} for f in case['fields']}}}

    def claim(self, case, field, **change):
        return {"value": True, "scope": "requested", "scopeReason": "Current rule.",
                "citations": blocks.allowed_ids(case), "countryCode": case['geographyContext'][g.CONTEXT_KEYS[field]],
                "geographyDimension": g.DIMENSIONS[field], "ruleBasis": "named_country", "conditions": [], **change}

    def prediction(self, case):
        return {"action": "review", "fields": {f: {"claims": [self.claim(case, f)]} for f in case['fields']}}

    def combine(self, case, prediction):
        resolved = c.resolve_claims(case, prediction)
        return c.aggregate(case, [{"order": order, "status": "completed", "predictionValid": True, "resolvedClaims": resolved}
                                  for order in ('forward', 'reverse')])

    def test_catalog_uses_all_existing_countries_and_territories(self):
        countries, digest = g.catalog()
        self.assertEqual(249, len(countries)); self.assertEqual(64, len(digest))
        for code in ['CL', 'ES', 'KE', 'IN', 'BR', 'JP', 'US', 'NZ', 'AQ', 'TW']:
            with self.subTest(code=code):
                case = self.case(applicant=code, project=code)
                c.plan({'version': g.VERSION, 'cases': [case]}, self.refs(case))

    def test_country_context_is_explicit_validated_and_has_no_chile_default(self):
        case = self.case()
        changes = [{}, {'applicantCountry': 'ES'}, {'applicantCountry': 'ZZ', 'projectCountry': 'KE'},
                   {'applicantCountry': 'es', 'projectCountry': 'KE'}, {'applicantCountry': True, 'projectCountry': 'KE'},
                   {'applicantCountry': 'ES', 'projectCountry': 'KE', 'other': 'CL'}]
        for context in changes:
            with self.subTest(context=context), self.assertRaises(ValueError):
                c.plan({'version': g.VERSION, 'cases': [dict(case, geographyContext=context)]}, self.refs(case))

    def test_single_dimension_requires_only_its_own_target_country(self):
        case = self.case(); case['fields'] = ['projectCountryEligible']; case['geographyContext'] = {'projectCountry': 'KE'}
        c.plan({'version': g.VERSION, 'cases': [case]}, self.refs(case))
        result = self.combine(case, self.prediction(case))
        self.assertEqual({'projectCountry'}, set(result['geographyContext']['countries']))

    def test_two_different_countries_keep_their_distinct_questions(self):
        case = self.case(); result = self.combine(case, self.prediction(case))
        for field in g.FIELDS: self.assertIs(True, result['fields'][field]['value'])
        self.assertEqual('ES', result['geographyContext']['countries']['applicantCountry']['code'])
        self.assertEqual('KE', result['geographyContext']['countries']['projectCountry']['code'])
        self.assertFalse(result['automaticPublishingAllowed']); self.assertTrue(result['humanReviewRequired'])

    def test_applicant_and_project_rules_never_answer_each_others_question(self):
        case = self.case(); pred = self.prediction(case)
        pred['fields']['applicantCountryEligible']['claims'][0]['geographyDimension'] = 'project_location'
        result = self.combine(case, pred)
        self.assertEqual('unknown', result['fields']['applicantCountryEligible']['status'])
        self.assertIs(True, result['fields']['projectCountryEligible']['value'])
        pred = self.prediction(case)
        pred['fields']['projectCountryEligible']['claims'][0]['geographyDimension'] = 'applicant_registration'
        self.assertEqual('unknown', self.combine(case, pred)['fields']['projectCountryEligible']['status'])

    def test_funder_partners_and_incidental_country_mentions_are_not_eligibility(self):
        case = self.case()
        for change in [{'geographyDimension': 'funder_location'}, {'geographyDimension': 'partner_location'}, {'ruleBasis': 'incidental_country'}]:
            pred = self.prediction(case)
            for f in g.FIELDS: pred['fields'][f]['claims'][0].update(change)
            self.assertTrue(all(x['status'] == 'unknown' for x in self.combine(case, pred)['fields'].values()))

    def test_unspecified_dimension_regional_lists_and_external_rules_are_held(self):
        case = self.case('Applicants in Europe may apply; projects follow an external country list.\n')
        for change in [{'geographyDimension': 'unclear'}, *[{'ruleBasis': b} for b in ['regional_rule', 'closed_country_list', 'external_country_rule', 'unclear']]]:
            pred = self.prediction(case)
            for f in g.FIELDS: pred['fields'][f]['claims'][0].update(change)
            self.assertTrue(all(x['status'] == 'hold' and x['value'] is None for x in self.combine(case, pred)['fields'].values()))

    def test_worldwide_rule_is_supported_without_using_a_specific_country(self):
        case = self.case('Organizations from any country may apply for projects worldwide.\n', applicant='JP', project='BR')
        pred = self.prediction(case)
        for f in g.FIELDS: pred['fields'][f]['claims'][0]['ruleBasis'] = 'worldwide'
        self.assertTrue(all(x['value'] is True for x in self.combine(case, pred)['fields'].values()))
        pred['fields']['applicantCountryEligible']['claims'][0]['value'] = False
        with self.assertRaises(ValueError): self.combine(case, pred)

    def test_unstated_country_or_worldwide_coverage_is_rejected(self):
        case = self.case('We offer grants. Our website is available in many languages.\n')
        for basis in ['named_country', 'worldwide']:
            pred = self.prediction(case)
            for f in g.FIELDS: pred['fields'][f]['claims'][0]['ruleBasis'] = basis
            with self.assertRaises(ValueError): self.combine(case, pred)

    def test_explicit_registration_independence_is_worldwide_admission(self):
        for text in ['Applications may be submitted regardless of where the applicant is registered.',
                     'Organizations can be based anywhere in the world.']:
            case = self.case(text); pred = self.prediction(case)
            pred['fields']['applicantCountryEligible']['claims'][0]['ruleBasis'] = 'worldwide'
            pred['fields']['projectCountryEligible']['claims'] = []
            result = self.combine(case, pred)
            self.assertIs(True, result['fields']['applicantCountryEligible']['value'])
            self.assertEqual('unknown', result['fields']['projectCountryEligible']['status'])

    def test_known_exclusion_is_distinct_from_silence(self):
        case = self.case('Organizations registered in Spain cannot apply.\n'); pred = self.prediction(case)
        pred['fields']['applicantCountryEligible']['claims'][0]['value'] = False
        pred['fields']['projectCountryEligible']['claims'] = []
        result = self.combine(case, pred)
        self.assertEqual('known', result['fields']['applicantCountryEligible']['status'])
        self.assertIs(False, result['fields']['applicantCountryEligible']['value'])
        self.assertEqual('unknown', result['fields']['projectCountryEligible']['status'])

    def test_country_mismatch_or_invalid_conditions_cannot_be_accepted(self):
        case = self.case()
        for change in [{'countryCode': 'CL'}, {'geographyDimension': 'citizenship'}, {'ruleBasis': 'guess'},
                       {'conditions': ['x'] * 7}, {'conditions': 'anywhere'}, {'conditions': ['x' * 501]}]:
            pred = self.prediction(case); pred['fields']['applicantCountryEligible']['claims'][0].update(change)
            with self.assertRaises(ValueError): self.combine(case, pred)

    def test_conditions_and_subnational_limits_remain_attached(self):
        case = self.case('Organizations in Spain may apply. Projects in Kenya must serve Kisumu only.\n')
        pred = self.prediction(case); pred['fields']['projectCountryEligible']['claims'][0]['conditions'] = ['Kisumu only.']
        result = self.combine(case, pred)
        self.assertEqual(['Kisumu only.'], result['fields']['projectCountryEligible']['claims'][0]['conditions'])
        self.assertEqual('country-admission-only-not-full-eligibility', result['geographyContext']['scope'])

    def test_contradictory_applicant_rules_and_pass_disagreement_stay_unresolved(self):
        case = self.case('Organizations in Spain may apply. Organizations in Spain are excluded. Projects in Kenya are supported.\n')
        pred = self.prediction(case)
        pred['fields']['applicantCountryEligible']['claims'].append(self.claim(case, 'applicantCountryEligible', value=False))
        result = self.combine(case, pred)
        self.assertEqual('conflict', result['fields']['applicantCountryEligible']['status'])
        self.assertIs(True, result['fields']['projectCountryEligible']['value'])
        resolved = c.resolve_claims(case, self.prediction(case)); missing = copy.deepcopy(resolved); missing['applicantCountryEligible'] = []
        result = c.aggregate(case, [{'order': o, 'status': 'completed', 'predictionValid': True, 'resolvedClaims': r}
                                   for o, r in [('forward', resolved), ('reverse', missing)]])
        self.assertEqual('hold', result['fields']['applicantCountryEligible']['status'])

    def test_parse_response_isolates_an_invalid_country_field(self):
        case = self.case(); pred = self.prediction(case); pred['fields']['applicantCountryEligible']['claims'][0]['countryCode'] = 'CL'
        raw = c.base.encoded({'model': c.MODEL, 'status': 'completed', 'service_tier': 'default', 'error': None,
            'usage': {'input_tokens': 10, 'output_tokens': 10, 'total_tokens': 20},
            'output': [{'type': 'message', 'role': 'assistant', 'status': 'completed', 'content': [{'type': 'output_text', 'text': json.dumps(pred)}]}]})
        result = c.parse_response(case, raw, {'model': c.MODEL, 'reservedInputTokens': 100, 'maxOutputTokens': 100})
        self.assertEqual({'applicantCountryEligible': False, 'projectCountryEligible': True}, result['fieldValidity'])

    def test_policy_version_and_context_are_bound_to_requests_and_plans(self):
        case = self.case(); bundle = {'version': g.VERSION, 'cases': [case]}; refs = self.refs(case)
        original = c.plan(bundle, refs)
        body = c.request_body(case, 'forward')
        self.assertNotIn('eligibleForChile', json.dumps(body)); self.assertNotIn('Chile', json.dumps(body))
        for mutate in [lambda b: b['cases'][0]['geographyContext'].update(applicantCountry='JP'),
                       lambda b: b['cases'][0]['geographyContext'].update(projectCountry='JP')]:
            other = copy.deepcopy(bundle); mutate(other)
            self.assertNotEqual(original['planSha256'], c.plan(other, refs)['planSha256'])
        with patch.object(g, 'PROMPT', g.PROMPT + ' Changed'):
            self.assertNotEqual(original['planSha256'], c.plan(bundle, refs)['planSha256'])
        with patch.object(g, 'catalog', return_value=(g.catalog()[0], '0' * 64)):
            self.assertNotEqual(original['planSha256'], c.plan(bundle, refs)['planSha256'])
        for change in [{'geographyPolicy': None}, {'geographyPolicy': 'guess'}, {'citationPolicy': None}]:
            bad = copy.deepcopy(bundle); bad['cases'][0].update(change)
            with self.assertRaises(ValueError): c.plan(bad, refs)
        with self.assertRaises(ValueError): c.plan(dict(bundle, version=c.VERSION), dict(refs, version=c.VERSION))
