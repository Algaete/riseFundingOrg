#!/usr/bin/env python3
"""Connect public HTML capture, a frozen AI budget and the existing editorial report."""
import argparse
from datetime import datetime, timezone
import http.client
import json
from pathlib import Path

import editorial_extraction as extraction
import source_capture as capture

VERSION = 'editorial-source-workflow-2026-12-11-v1'
base = extraction.base


def implementation():
    return dict(capture.fingerprint(), **{'editorial_source.py': base.sha(Path(__file__).read_bytes())})


def sealed(data):
    return dict(data, workflowSha256=base.sha(base.encoded(data)))


def read(path, maximum=4_000_000):
    if path.stat().st_size > maximum:
        raise ValueError('workflow-file-too-large')
    return base.read_json(path)


def verify(directory):
    workflow = read(directory / 'workflow.json')
    material = {k: v for k, v in workflow.items() if k != 'workflowSha256'}
    if (sealed(material) != workflow or workflow['version'] != VERSION
            or workflow['implementationSha256'] != implementation()
            or workflow['status'] not in ('ready', 'unchanged')):
        raise ValueError('workflow-changed')
    metadata, text = capture.verify(directory / 'capture')
    if base.sha(base.encoded(metadata)) != workflow['captureSha256']:
        raise ValueError('workflow-capture-changed')
    package, plan = read(directory / 'input.json'), read(directory / 'plan.json')
    case = extraction.validate(package)
    regenerated = extraction.prepare(text, case['id'], metadata['sourceUrl'], case['requestedScope'],
                                     case['fields'], case.get('geographyContext'))
    if package != regenerated or plan['planSha256'] != workflow['planSha256']:
        raise ValueError('workflow-source-or-plan-changed')
    extraction.verify_plan(package, plan)
    return workflow, package, plan


def delivered(directory):
    workflow, package, plan = verify(directory)
    if workflow['status'] != 'ready':
        raise ValueError('previous-workflow-has-no-own-run')
    receipt = read(directory / 'delivery.json')
    report = read(directory / 'report.json')
    if (receipt != {'workflowSha256': workflow['workflowSha256'], 'reportSha256': base.sha(base.encoded(report))}
            or report != extraction.export(directory / 'round')):
        raise ValueError('delivered-report-changed')
    return workflow, package, plan, report


def prepare(url, case_id, scope, fields, geography, output, maximum='0.10', previous=None):
    capture.validate_url(url)
    # Validate scope/countries/budget before making any network request.
    preview = extraction.prepare(b'Source acquisition has not yet run.', case_id, url, scope, fields, geography)
    extraction.plan(preview, maximum)
    earlier = None
    if previous is not None:
        earlier = delivered(previous)
        if earlier[1]['case']['sourceUrl'] != url:
            raise ValueError('previous-source-url-differs')
    output.mkdir(parents=True, exist_ok=False)
    metadata = capture.capture(url, output / 'capture', base.now())
    package = extraction.prepare((output / 'capture/source.txt').read_bytes(), case_id, url, scope, fields, geography)
    plan = extraction.plan(package, maximum)
    # Equality includes source, scope, countries, prompts, budget, model and code.
    unchanged = earlier is not None and earlier[1] == package and earlier[2] == plan
    workflow = sealed({'version': VERSION, 'status': 'unchanged' if unchanged else 'ready',
                       'captureSha256': base.sha(base.encoded(metadata)), 'planSha256': plan['planSha256'],
                       'implementationSha256': implementation(), 'previous': None if earlier is None else {
                           'directory': str(previous.resolve()), 'workflowSha256': earlier[0]['workflowSha256'],
                           'reportSha256': base.sha(base.encoded(earlier[3])),
                           'sameText': earlier[1]['case']['textSha256'] == package['case']['textSha256']},
                       'automaticPublishingAllowed': False, 'automaticRetries': 0})
    capture.save(output / 'input.json', package)
    capture.save(output / 'plan.json', plan)
    capture.save(output / 'workflow.json', workflow)
    return workflow


def run(directory, approved_sha):
    workflow, package, plan = verify(directory)
    if approved_sha != workflow['workflowSha256']:
        raise ValueError('approval-must-match-source-workflow')
    if workflow['status'] == 'unchanged':
        prior = workflow['previous']
        earlier = delivered(Path(prior['directory']))
        if (earlier[0]['workflowSha256'] != prior['workflowSha256'] or earlier[1] != package or earlier[2] != plan
                or base.sha(base.encoded(earlier[3])) != prior['reportSha256']):
            raise ValueError('previous-report-changed')
        return {'status': 'unchanged', 'providerCalls': 0, 'previousReport': str(Path(prior['directory']) / 'report.json')}
    metadata = read(directory / 'capture/capture.json')
    captured = datetime.fromisoformat(metadata['capturedAtUtc'].replace('Z', '+00:00'))
    if captured.tzinfo is None or not -300 <= (datetime.now(timezone.utc) - captured).total_seconds() <= 86400:
        raise ValueError('capture-expired-prepare-a-new-capture')
    if (directory / 'report.json').exists() or (directory / 'delivery.json').exists():
        raise ValueError('report-already-delivered')
    result = extraction.run(package, plan, directory / 'round', plan['planSha256'])
    if not result['complete']:
        return {'status': 'failed-or-uncertain', 'automaticRetries': 0, 'reservedUsd': plan['reservedUsd']}
    report = extraction.export(directory / 'round')
    capture.save(directory / 'report.json', report)
    capture.save(directory / 'delivery.json', {'workflowSha256': workflow['workflowSha256'],
                                             'reportSha256': base.sha(base.encoded(report))})
    return {'status': 'delivered-for-editorial-review', 'providerCalls': 2,
            'report': str(directory / 'report.json'), 'automaticPublishingAllowed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('capture')
    prep.add_argument('--source-url', required=True)
    prep.add_argument('--id', required=True)
    prep.add_argument('--scope', required=True)
    prep.add_argument('--field', action='append', required=True, choices=sorted(extraction.editorial_export.FIELDS))
    prep.add_argument('--applicant-country')
    prep.add_argument('--project-country')
    prep.add_argument('--max-usd', default='0.10')
    prep.add_argument('--previous', type=Path, help='A completed workflow for this same URL; never an unfinished attempt.')
    prep.add_argument('--output', required=True, type=Path)
    check = commands.add_parser('verify'); check.add_argument('--workflow', required=True, type=Path)
    execute = commands.add_parser('run'); execute.add_argument('--workflow', required=True, type=Path)
    execute.add_argument('--approved-workflow-sha256', required=True)
    args = parser.parse_args()
    if args.command == 'capture':
        geography = {k: v for k, v in [('applicantCountry', args.applicant_country), ('projectCountry', args.project_country)] if v is not None}
        workflow = prepare(args.source_url, args.id, args.scope, args.field, geography, args.output, args.max_usd, args.previous)
        result = {k: workflow[k] for k in ('status', 'workflowSha256', 'planSha256')}
        result['providerCalls'] = 0
    elif args.command == 'verify':
        workflow, _, plan = verify(args.workflow)
        result = {'status': workflow['status'], 'verified': True, 'reservedUsd': plan['reservedUsd'], 'providerCalls': 0}
        if (args.workflow / 'delivery.json').exists():
            delivered(args.workflow); result['reportReplayedExactly'] = True
    else:
        result = run(args.workflow, args.approved_workflow_sha256)
    print(json.dumps(result))
    return 1 if result.get('status') == 'failed-or-uncertain' else 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError, http.client.HTTPException):
        print(json.dumps({'status': 'stopped', 'reason': 'Source, capture, workflow or provider could not be verified. No automatic retry.'}))
        raise SystemExit(2)
