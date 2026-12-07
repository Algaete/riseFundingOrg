import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools/offline_ai'))
import editorial_extraction as e
import geography_evidence as gate


class GeographicEvidenceTests(unittest.TestCase):
    def case(self, text, field='applicantCountryEligible', country='ES'):
        key = e.claims.geography_policy.CONTEXT_KEYS[field]
        return e.prepare(text.encode(), 'dimension-test', 'https://example.invalid/grant',
                         'Current grant. Country admission only.', [field], {key: country})['case']

    def resolve(self, case, basis='named_country', value=True, citations=None, **changes):
        field = case['fields'][0]
        claim = {'value': value, 'scope': 'requested', 'scopeReason': 'Model proposal, not an editorial decision.',
                 'countryCode': case['geographyContext'][e.claims.geography_policy.CONTEXT_KEYS[field]],
                 'geographyDimension': e.claims.geography_policy.DIMENSIONS[field], 'ruleBasis': basis,
                 'conditions': [], 'citations': citations or e.claims.evidence_blocks.allowed_ids(case), **changes}
        return e.claims.resolve_claims(case, {'action': 'review', 'fields': {field: {'claims': [claim]}}})[field][0]

    def test_explicit_bindings_in_both_languages_and_both_polarities(self):
        rows = [
            ('Organizations registered in Spain may apply.', 'applicantCountryEligible', 'ES', 'named_country', True),
            ('Entities incorporated in Spain are not eligible.', 'applicantCountryEligible', 'ES', 'named_country', False),
            ('Organizaciones registradas en España pueden postular.', 'applicantCountryEligible', 'ES', 'named_country', True),
            ('Entidades constituidas en España no son elegibles.', 'applicantCountryEligible', 'ES', 'named_country', False),
            ('Organizations registered in any country may apply.', 'applicantCountryEligible', 'JP', 'worldwide', True),
            ('Applications may be submitted regardless of where the applicant is registered.', 'applicantCountryEligible', 'AR', 'worldwide', True),
            ('Organizaciones pueden estar registradas en cualquier país.', 'applicantCountryEligible', 'BR', 'worldwide', True),
            ('Projects implemented in Kenya are eligible.', 'projectCountryEligible', 'KE', 'named_country', True),
            ('Projects in India are excluded.', 'projectCountryEligible', 'IN', 'named_country', False),
            ('Proyectos ejecutados en Chile son elegibles.', 'projectCountryEligible', 'CL', 'named_country', True),
            ('Proyectos en Japón no son elegibles.', 'projectCountryEligible', 'JP', 'named_country', False),
            ('We support global initiatives, with a focus on critically endangered species.', 'projectCountryEligible', 'ID', 'worldwide', True),
            ('We fund projects worldwide.', 'projectCountryEligible', 'AU', 'worldwide', True),
            ('Financiamos proyectos en todo el mundo.', 'projectCountryEligible', 'NZ', 'worldwide', True),
            ('Se apoyan iniciativas globales.', 'projectCountryEligible', 'ZA', 'worldwide', True),
        ]
        for text, field, country, basis, value in rows:
            with self.subTest(text=text):
                self.assertEqual('requested', self.resolve(self.case(text, field, country), basis, value)['scope'])

    def test_model_label_cannot_transfer_project_coverage_to_registration(self):
        for text in ['We support global initiatives.', 'We fund projects worldwide.',
                     'Financiamos proyectos en todo el mundo.',
                     'Projects in Spain are eligible.', 'Proyectos en España son elegibles.',
                     'Our focus is global. Organizations may apply.',
                     'Our mission is worldwide. Organizations registered in Spain exist.',
                     'The fund is based in Spain. Projects in Kenya are eligible.',
                     'Partners registered in Spain may apply.',
                     'Organizations based in Spain may apply.',
                     'Spanish citizens may apply.', 'Applications from Spain are welcomed.']:
            with self.subTest(text=text):
                case = self.case(text)
                for basis in ['named_country', 'worldwide']:
                    result = self.resolve(case, basis)
                    self.assertEqual('ambiguous', result['scope'])
                    self.assertEqual('requested', result['declaredScope'])
                    self.assertTrue(result['resolvedEvidence'])

    def test_country_is_bound_to_its_own_dimension_not_anywhere_in_the_citation(self):
        text = 'Organizations registered in Spain may apply. Projects implemented in Kenya are eligible.'
        for field, country, expected in [('applicantCountryEligible', 'ES', 'requested'),
                                          ('projectCountryEligible', 'KE', 'requested'),
                                          ('applicantCountryEligible', 'KE', 'ambiguous'),
                                          ('projectCountryEligible', 'ES', 'ambiguous')]:
            with self.subTest(field=field, country=country):
                self.assertEqual(expected, self.resolve(self.case(text, field, country))['scope'])

    def test_global_registration_does_not_establish_project_coverage(self):
        for text in ['Organizations registered in any country may apply.',
                     'Organizations registered in Spain may apply.',
                     'Entities worldwide. Our projects are inspirational.']:
            with self.subTest(text=text):
                self.assertEqual('ambiguous', self.resolve(self.case(text, 'projectCountryEligible', 'ES'), 'worldwide')['scope'])

    def test_qualifiers_past_examples_questions_and_negation_do_not_become_inclusion(self):
        texts = ['We do not support global projects.', 'We support global projects only in Spain.',
                 'We support global projects in Spain.', 'We support global projects, but not in India.',
                 'We support global projects if applicants register in Spain.',
                 'We support global projects, with partners registered in Spain.',
                 'We support global projects, except in India.', 'We support global projects?',
                 'For example, we support global projects.', 'Historically, we support global projects.',
                 'It is false that we support global projects.', 'Our partner says we support global projects.',
                 'We support projects worldwide. Projects in India are excluded.',
                 'We support projects worldwide. Except India.',
                 'Se apoyan proyectos globales solo en Chile.', 'No financiamos proyectos en todo el mundo.']
        for text in texts:
            with self.subTest(text=text):
                self.assertEqual('ambiguous', self.resolve(self.case(text, 'projectCountryEligible', 'IN'), 'worldwide')['scope'])

    def test_named_country_negation_contradiction_and_prefixes(self):
        for text, value in [('Organizations registered in Spain cannot apply.', True),
                            ('Organizations registered in Spain may apply.', False),
                            ('Organizations registered in Spain may apply only with a partner.', True),
                            ('Organizations registered in Spain may apply. Organizations registered in Spain cannot apply.', True)]:
            with self.subTest(text=text, value=value):
                self.assertEqual('ambiguous', self.resolve(self.case(text), value=value)['scope'])
        self.assertEqual('ambiguous', self.resolve(self.case('Organizations registered in Indiana may apply.', country='IN'))['scope'])

    def test_honest_other_dimension_is_not_promoted_by_matching_words(self):
        case = self.case('Projects in Spain are eligible.')
        result = self.resolve(case, geographyDimension='project_location')
        self.assertEqual('other', result['scope'])
        self.assertTrue(result['resolvedEvidence'])

    def test_adjacent_citations_can_complete_a_sentence_but_missing_context_cannot(self):
        # Place a block break inside the rule. Its unquoted ending is not a new boundary.
        text = 'Background. ' + (' ' * 760) + 'Organizations registered in Spain may apply with a local partner.'
        case = self.case(text)
        blocks = e.claims.evidence_blocks.catalogue(case)
        self.assertGreater(len(blocks), 1)
        self.assertEqual('requested', self.resolve(case)['scope'])
        self.assertEqual('ambiguous', self.resolve(case, citations=[blocks[0]['id']])['scope'])

    def test_missing_nonadjacent_evidence_is_never_stitched_into_a_rule(self):
        text = 'Organizations registered in ' + ('background ' * 160) + 'Spain may apply.'
        case = self.case(text); blocks = e.claims.evidence_blocks.catalogue(case)
        self.assertGreater(len(blocks), 2)
        self.assertEqual('ambiguous', self.resolve(case, citations=[blocks[0]['id'], blocks[-1]['id']])['scope'])

    def test_new_policy_is_required_for_editorial_work_and_bound_to_the_request(self):
        package = e.prepare(b'Organizations registered in Spain may apply.', 'binding',
                            'https://example.invalid/grant', 'Current grant.', ['applicantCountryEligible'], {'applicantCountry': 'ES'})
        plan = e.plan(package)
        self.assertEqual(gate.NAME, package['case']['geographyEvidencePolicy'])
        self.assertIn(gate.PROMPT, e.claims.request_body(package['case'], 'forward')['input'][0]['content'])
        for change in [None, 'unknown']:
            bad = copy.deepcopy(package); bad['case']['geographyEvidencePolicy'] = change
            with self.assertRaises(ValueError): e.plan(bad)
        self.assertEqual(plan['jobs'][0]['requestSha256'], plan['jobs'][1]['requestSha256'])
        self.assertIn('not-independent', plan['readingMethod'])
        for dependency in ['evaluate.py', 'full_documents.py', 'ocr_review.py', 'ocr/ocr_document.py', 'geography_evidence.py']:
            self.assertIn(dependency, plan['implementationSha256'])

    def test_held_claims_retain_original_citations_and_never_export_true_as_field_value(self):
        case = self.case('We fund projects worldwide.'); resolved = self.resolve(case, 'worldwide')
        passes = [{'order': order, 'status': 'completed', 'predictionValid': True,
                   'resolvedClaims': {'applicantCountryEligible': [resolved]}} for order in ['forward', 'reverse']]
        combined = e.claims.aggregate(case, passes)
        report = e.editorial_export.report_from_claims(case, combined, 'a' * 64)
        field = report['fields']['applicantCountryEligible']
        self.assertEqual('hold', field['status']); self.assertIsNone(field['value'])
        self.assertEqual(2, len(field['claims']))
        self.assertTrue(all(c['scope'] == 'ambiguous' and c['citations'] for c in field['claims']))

    def test_changed_transitive_runtime_dependency_invalidates_paid_plan_before_sending(self):
        package = {'version': e.VERSION, 'case': self.case('Organizations registered in Spain may apply.')}
        prepared = e.plan(package)
        read = Path.read_bytes
        for dependency in ['evaluate.py', 'full_documents.py', 'ocr_review.py', 'ocr_document.py']:
            def changed(path):
                raw = read(path)
                return raw + b'\n# changed runtime\n' if path.name == dependency else raw
            with self.subTest(dependency=dependency), patch.object(Path, 'read_bytes', changed), patch.object(e.base, 'send_request') as send:
                with self.assertRaises(ValueError):
                    e.run(package, prepared, Path('must-not-create'), prepared['planSha256'])
                send.assert_not_called()

    def test_legacy_protocol_has_no_new_prompt_or_evidence_binding(self):
        case = self.case('We fund projects worldwide.')
        del case['geographyEvidencePolicy']
        request = e.claims.request_body(case, 'forward')
        self.assertNotIn(gate.NAME, json.dumps(request))
        # The old permissive result remains reproducible, not silently re-scored.
        self.assertEqual('requested', self.resolve(case, 'worldwide')['scope'])


if __name__ == '__main__':
    unittest.main()
