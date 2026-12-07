import copy
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import conflict_evaluation as c
import deadline_policy as deadlines
import evidence_blocks as blocks


class DeadlinePolicyTests(unittest.TestCase):
    def case(self, text="Applications close January 12, 2027.\n", fields=None):
        return {"id":"calendar", "documentId":"calendar", "inputKind":"synthetic", "split":"development", "group":"synthetic",
                "sourceSha256":"a"*64, "textSha256":c.base.sha(text.encode()), "segments":[{"id":"source","text":text,"textSha256":c.base.sha(text.encode())}],
                "fields":fields or ['closeDate'], "requestedScope":"Current application deadline.", "evidencePolicy":c.support_policy.NAME,
                "citationPolicy":blocks.NAME, "deadlinePolicy":deadlines.NAME}

    def prediction(self, case, value="2027-01-12", citations=None):
        return {"action":"review","fields":{"closeDate":{"claims":[{"value":value,"scope":"requested","scopeReason":"Application deadline.","citations":citations or blocks.allowed_ids(case)}]}}}

    def test_provider_pattern_rejects_placeholders_and_non_iso_but_calendar_still_validated(self):
        value_schema=c.schema(self.case())['properties']['fields']['properties']['closeDate']['properties']['claims']['items']['properties']['value']
        self.assertEqual('date',value_schema['format'])
        for text in ['unknown','January 12','2027-1-12','0000-01-01','2027-00-12','2027-13-12','2027-01-32']:
            self.assertIsNone(re.fullmatch(value_schema['pattern'],text),text)
        self.assertIsNotNone(re.fullmatch(value_schema['pattern'],'2027-02-31'))
        with self.assertRaises(ValueError):c.validate_literal('closeDate','2027-02-31')

    def test_complete_spanish_and_english_dates_with_month_names_and_line_breaks(self):
        examples={'2027-01-12':['January 12, 2027','12 de enero de 2027','12 January 2027','12th of January 2027','Concept DeadlineJanuary 12, 2027'],
                  '2026-12-15':['15 de diciembre de 2026','15\nde diciembre\ndel 2026','Cierre Postulaciones15 de diciembre de 2026','Dec. 15th, 2026','15th December, 2026'],
                  '2027-09-01':['1 de septiembre de 2027','1 de setiembre de 2027','September 1st, 2027','Sept. 1, 2027']}
        for expected,texts in examples.items():
            for text in texts:self.assertEqual({expected},deadlines.dates_in_text(text),text)

    def test_numeric_dates_are_not_silently_interpreted_using_a_locale(self):
        for text in ['04/05/2027','05-06-2027','11.12.2027','14/13/2027','12/01/27']:
            self.assertEqual(set(),deadlines.dates_in_text(text),text)
        for text in ['2027-05-14','2027/05/14','14/05/2027','05/14/2027']:
            self.assertEqual({'2027-05-14'},deadlines.dates_in_text(text),text)
        self.assertEqual({'2027-05-05'},deadlines.dates_in_text('05/05/2027'))

    def test_recurring_missing_years_and_unrelated_years_do_not_make_dates(self):
        for text in ['Applications close March 1, July 1 and October 1 each year.',
                     '2027 call. Applications close March 1.',
                     'Applications close March 1. Copyright 2027.',
                     'March 2027','2027','January 12','https://example.org/2027/01/12']:
            self.assertEqual(set(),deadlines.dates_in_text(text),text)

    def test_impossible_dates_and_leap_years(self):
        for text in ['February 29, 2027','31 de abril de 2027','2027-02-29','2027-04-31']:
            self.assertEqual(set(),deadlines.dates_in_text(text),text)
        self.assertEqual({'2028-02-29'},deadlines.dates_in_text('29 de febrero de 2028'))

    def test_adjacent_fragments_reassemble_without_mutating_evidence(self):
        spans=[{'segmentId':'page-1','textSha256':'a','start':0,'end':11,'quote':'January 12,'},
               {'segmentId':'page-1','textSha256':'a','start':11,'end':16,'quote':' 2027'}]
        original=copy.deepcopy(spans)
        self.assertTrue(deadlines.supported('2027-01-12',list(reversed(spans))))
        self.assertEqual(original,spans)
        for mutation in [{'segmentId':'page-2'},{'textSha256':'b'},{'start':12,'end':17}]:
            changed=copy.deepcopy(spans);changed[1].update(mutation)
            self.assertFalse(deadlines.supported('2027-01-12',changed))

    def test_real_blocks_may_split_a_date_but_do_not_allow_skipping_context(self):
        case=self.case(' '*790+'January 12, 2027.\n')
        spans=blocks.resolve(case,blocks.allowed_ids(case))
        self.assertTrue(deadlines.supported('2027-01-12',spans))
        self.assertFalse(deadlines.supported('2028-01-12',spans))

    def test_requested_date_without_literal_year_is_rejected_and_empty_inventory_stays_unknown(self):
        case=self.case('Closing each January 12. Publication year: 2027.\n')
        with self.assertRaises(ValueError):c.resolve_claims(case,self.prediction(case))
        empty={'action':'review','fields':{'closeDate':{'claims':[]}}}
        claims=c.resolve_claims(case,empty)
        result=c.aggregate(case,[{'order':o,'status':'completed','predictionValid':True,'resolvedClaims':claims} for o in ['forward','reverse']])
        self.assertEqual('unknown',result['fields']['closeDate']['status'])
        self.assertFalse(result['automaticPublishingAllowed'])

    def test_two_supported_closings_remain_a_conflict(self):
        case=self.case('Deadline January 12, 2027.\nDeadline January 14, 2027.\n')
        pred=self.prediction(case);pred['fields']['closeDate']['claims']+=self.prediction(case,'2027-01-14')['fields']['closeDate']['claims']
        claims=c.resolve_claims(case,pred)
        result=c.aggregate(case,[{'order':o,'status':'completed','predictionValid':True,'resolvedClaims':claims} for o in ['forward','reverse']])
        self.assertEqual('conflict',result['fields']['closeDate']['status'])

    def test_invalid_date_does_not_erase_other_fields(self):
        case=self.case('Cash maximum USD 25000. Deadline every January 12.\n',['cashMax','closeDate'])
        pred=self.prediction(case)
        pred['fields']['cashMax']={'claims':[{'value':25000,'scope':'requested','scopeReason':'Cash award.','evidenceRole':'cash_hard_cap','citations':blocks.allowed_ids(case)}]}
        raw=c.base.encoded({'model':c.MODEL,'status':'completed','service_tier':'default','error':None,
                           'usage':{'input_tokens':10,'output_tokens':10,'total_tokens':20},
                           'output':[{'type':'message','role':'assistant','status':'completed','content':[{'type':'output_text','text':json.dumps(pred)}]}]})
        row=c.parse_response(case,raw,{'model':c.MODEL,'reservedInputTokens':100,'maxOutputTokens':100})
        self.assertEqual({'cashMax':True,'closeDate':False},row['fieldValidity'])

    def test_new_policy_is_opt_in_and_bound_to_plan(self):
        case=self.case();bundle={'version':c.VERSION,'cases':[case]}
        refs={'version':c.VERSION,'cases':{'calendar':{'closeDate':{'status':'known','value':'2027-01-12'}}}}
        original=c.plan(bundle,refs)
        with patch.object(deadlines,'PROMPT',deadlines.PROMPT+' changed'):
            self.assertNotEqual(original['planSha256'],c.plan(bundle,refs)['planSha256'])
        with patch.object(deadlines,'ISO_PATTERN',r'^anything$'):
            self.assertNotEqual(original['planSha256'],c.plan(bundle,refs)['planSha256'])
        legacy=copy.deepcopy(case);legacy.pop('deadlinePolicy')
        self.assertNotIn('pattern',c.schema(legacy)['properties']['fields']['properties']['closeDate']['properties']['claims']['items']['properties']['value'])
        for change in [{'deadlinePolicy':'wrong'},{'citationPolicy':None}]:
            bad=copy.deepcopy(bundle);bad['cases'][0].update(change)
            with self.assertRaises(ValueError):c.plan(bad,refs)


if __name__=='__main__':unittest.main()
