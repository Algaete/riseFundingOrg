import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import conflict_evaluation as c
import evidence_blocks as blocks


class EvidenceBlockTests(unittest.TestCase):
    def case(self, texts=None, fields=None):
        texts = texts or ["El financiamiento único por proyecto es de CLP 2.000.000.\n", "Aceptamos proyectos de Chile.\n"]
        segments = [{"id": f"page-{i+1:03}", "text": t, "textSha256": c.base.sha(t.encode())} for i,t in enumerate(texts)]
        return {"id":"blocks", "documentId":"blocks", "inputKind":"synthetic", "split":"development", "group":"synthetic",
                "sourceSha256":"a"*64, "textSha256":c.base.sha("\n\n".join(texts).encode()), "segments":segments,
                "fields":fields or ["cashMax", "currency", "eligibleForChile", "closeDate"],
                "requestedScope":"Una subvención actual para ONG.", "evidencePolicy":c.support_policy.NAME, "citationPolicy":blocks.NAME}

    def prediction(self, case, field="currency", value="CLP", role="support_currency", citations=None):
        claim = {"value":value, "scope":"requested", "scopeReason":"Apoyo del programa actual.",
                 "citations":citations or [blocks.allowed_ids(case)[0]], "evidenceRole":role}
        return {"action":"review", "fields":{field:{"claims":[claim]}}}

    def test_chunks_preserve_every_original_character_unicode_and_long_html_lines(self):
        texts=["📄 Inicio\r\n" + "ámbito y condiciones. " * 400 + "\n\nFin.", "x"*2100, "NO"]
        case=self.case(texts)
        cat=blocks.catalogue(case)
        for segment in case["segments"]:
            selected=[b for b in cat if b['segmentId']==segment['id']]
            self.assertEqual(segment['text'],''.join(b['quote'] for b in selected))
            self.assertEqual(0,selected[0]['start']);self.assertEqual(len(segment['text']),selected[-1]['end'])
            for b in selected:
                self.assertEqual(segment['text'][b['start']:b['end']],b['quote'])
                self.assertLessEqual(len(b['quote']),blocks.MAX_CHARS)
        self.assertEqual(len(cat),len(set(b['id'] for b in cat)))

    def test_ids_change_with_text_and_cannot_be_used_for_another_source(self):
        case=self.case();before=blocks.allowed_ids(case)
        changed=self.case([case['segments'][0]['text']+' Changed.',case['segments'][1]['text']])
        self.assertNotEqual(before[0],blocks.allowed_ids(changed)[0])
        with self.assertRaises(ValueError):blocks.resolve(changed,[before[0]])
        bad=copy.deepcopy(case);bad['segments'][0]['text']+=' mutation'
        with self.assertRaises(ValueError):blocks.catalogue(bad)

    def test_reversing_reads_preserves_catalogue_and_allowed_ids(self):
        case=self.case()
        forward=c.request_body(case,'forward');reverse=c.request_body(case,'reverse')
        a=json.loads(forward['input'][1]['content']);b=json.loads(reverse['input'][1]['content'])
        self.assertEqual(a['segments'],list(reversed(b['segments'])))
        self.assertEqual(forward['text'],reverse['text'])
        self.assertNotIn('startLine',json.dumps(forward))
        self.assertNotIn('expected',json.dumps(forward))
        schema=forward['text']['format']['schema']
        self.assertEqual(blocks.allowed_ids(case),schema['$defs']['evidenceId']['enum'])
        for field in case['fields']:
            item=schema['properties']['fields']['properties'][field]['properties']['claims']['items']
            self.assertEqual({'$ref':'#/$defs/evidenceId'},item['properties']['citations']['items'])

    def test_forged_duplicate_coordinates_and_excess_citations_are_rejected(self):
        case=self.case();ids=blocks.allowed_ids(case)
        for bad in [['invented'],[ids[0],ids[0]],[],[True],[{'startLine':2,'endLine':1}],[ids[0]]*9]:
            with self.assertRaises(ValueError):blocks.resolve(case,bad)
        self.assertEqual(case['segments'][0]['text'],blocks.resolve(case,[ids[0]])[0]['quote'])

    def test_overlarge_catalogue_rejected_locally_before_network(self):
        case=self.case(['x'*(blocks.MAX_CHARS*(blocks.MAX_BLOCKS+1))])
        with self.assertRaises(ValueError):blocks.catalogue(case)

    def test_currency_requires_lexical_evidence_and_keeps_type_validation(self):
        case=self.case(fields=['currency']);pred=self.prediction(case)
        self.assertEqual('CLP',c.resolve_claims(case,pred)['currency'][0]['value'])
        case=self.case(['El aporte es de $2.000.000 pesos por proyecto en Chile.'],['currency'])
        with self.assertRaises(ValueError):c.resolve_claims(case,self.prediction(case))
        for code,quote in [('USD','US$1500'),('USD','$1500 U.S.'),('USD','U.S. dollars'),('CLP','pesos chilenos'),('EUR','100€'),('GBP','£2,000')]:
            self.assertTrue(c.support_policy.contains_currency(code,[quote]),(code,quote))
        for code,quote in [('USD','$1500'),('CLP','pesos'),('USD','USDC'),('USD','https://example.org/USD/grant'),('CAD','Canadian project with $1500')]:
            self.assertFalse(c.support_policy.contains_currency(code,[quote]),(code,quote))
        case=self.case(fields=['cashMax'])
        for value in [True,-1,10**13,'2000000']:
            with self.assertRaises(ValueError):c.resolve_claims(case,self.prediction(case,'cashMax',value,'cash_hard_cap'))

    def test_known_currency_error_holds_only_that_field_without_weakening_protocol(self):
        case=self.case(['Maximum cash grant is $25000 per project.\n'],['cashMax','currency'])
        pred=self.prediction(case,'cashMax',25000,'cash_hard_cap')
        pred['fields'].update(self.prediction(case,'currency','USD')['fields'])
        raw=c.base.encoded({'model':c.MODEL,'status':'completed','service_tier':'default','error':None,
           'usage':{'input_tokens':10,'output_tokens':10,'total_tokens':20},'output':[{'type':'message','role':'assistant','status':'completed','content':[{'type':'output_text','text':json.dumps(pred)}]}]})
        job={'model':c.MODEL,'reservedInputTokens':100,'maxOutputTokens':100}
        result=c.parse_response(case,raw,job)
        combined=c.aggregate(case,[dict(result,order=o,status='completed') for o in ['forward','reverse']])
        self.assertEqual('known',combined['fields']['cashMax']['status'])
        self.assertEqual('hold',combined['fields']['currency']['status'])
        self.assertFalse(combined['automaticPublishingAllowed'])

    def test_conflicting_values_in_different_blocks_are_preserved(self):
        case=self.case(['Cash cap is USD 25000.\n','Cash cap is USD 30000.\n'],['cashMax'])
        ids=blocks.allowed_ids(case)
        pred=self.prediction(case,'cashMax',25000,'cash_hard_cap',[ids[0]])
        pred['fields']['cashMax']['claims']+=self.prediction(case,'cashMax',30000,'cash_hard_cap',[ids[1]])['fields']['cashMax']['claims']
        claims=c.resolve_claims(case,pred)
        combined=c.aggregate(case,[{'order':o,'status':'completed','predictionValid':True,'resolvedClaims':claims} for o in ['forward','reverse']])
        self.assertEqual('conflict',combined['fields']['cashMax']['status'])

    def test_policy_and_block_size_are_bound_into_plan(self):
        case=self.case(fields=['cashMax']);bundle={'version':c.VERSION,'cases':[case]}
        refs={'version':c.VERSION,'cases':{'blocks':{'cashMax':{'status':'known','value':2000000}}}}
        original=c.plan(bundle,refs)
        with patch.object(blocks,'PROMPT',blocks.PROMPT+' changed'):
            self.assertNotEqual(original['planSha256'],c.plan(bundle,refs)['planSha256'])
        case['citationPolicy']='unrecognized'
        with self.assertRaises(ValueError):c.plan(bundle,refs)
        case['citationPolicy']=blocks.NAME;case.pop('evidencePolicy')
        with self.assertRaises(ValueError):c.plan(bundle,refs)


if __name__=='__main__':unittest.main()
