#!/usr/bin/env python3
"""Explicit, scoped dev deployment. No SQL changes, shared keys or API key output."""
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SUBSCRIPTION = '3ff82cd2-ffe5-4196-bc0f-547a0cc099cf'
TENANT = 'b3e91f16-1727-41da-a381-0b6b6bf936fa'
GROUP = 'rg-rf-dev-ag26rf01'
REGISTRY = 'crrfdevag26rf01wz3m6hb7mucby'
STORAGE = 'stdatarfdevag26rf01wz3m6'
VAULT = 'kv-rf-dev-ag26rf01'
API = 'ca-rf-dev-ag26rf01-api'
JOB = 'job-rf-dev-ag26rf01-editorial'
IDENTITY = 'id-rf-dev-ag26rf01-editorial'


def command(args, *, json_result=False, timeout=1800):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        # CLI error text can contain request payloads. Never emit it from this helper.
        raise RuntimeError('Command failed: ' + ' '.join(args[:3]) + '; exit=' + str(result.returncode))
    return json.loads(result.stdout) if json_result else result.stdout.strip()


def az(*args):
    return command(['az', *args, '--only-show-errors', '--output', 'json'], json_result=True)


def resource(kind, name, api):
    result = az('resource', 'show', '--resource-group', GROUP, '--resource-type', kind,
                '--name', name, '--api-version', api)
    expected = f'/subscriptions/{SUBSCRIPTION}/resourceGroups/{GROUP}/providers/{kind}/{name}'
    if result['id'].lower() != expected.lower() or result.get('tags', {}).get('application') != 'rise-funding-org' or result['tags'].get('environment') != 'dev':
        raise ValueError('Resource ownership mismatch: ' + kind)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['prepare', 'build', 'deploy', 'enable'])
    parser.add_argument('--release-sha', required=True)
    parser.add_argument('--expires', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--confirmation', required=True, choices=['DEPLOY-EDITORIAL-PILOT'])
    args = parser.parse_args()
    if not re.fullmatch('[0-9a-f]{40}', args.release_sha): raise ValueError('Exact release SHA required')
    if command(['git', 'rev-parse', 'HEAD']) != args.release_sha or command(['git', 'status', '--porcelain']):
        raise ValueError('Clean release checkout required')
    command(['git', 'fetch', 'origin', 'main'])
    if command(['git', 'rev-parse', 'origin/main']) != args.release_sha: raise ValueError('Release must be current main')
    expiry = datetime.fromisoformat(args.expires.replace('Z', '+00:00'))
    if expiry.tzinfo is None or not datetime.now(timezone.utc) < expiry <= datetime.now(timezone.utc) + timedelta(days=31):
        raise ValueError('Explicit UTC expiry within 31 days required')
    account = az('account', 'show')
    if account['id'] != SUBSCRIPTION or account['tenantId'] != TENANT: raise ValueError('Wrong Azure account')
    storage = resource('Microsoft.Storage/storageAccounts', STORAGE, '2023-05-01')
    registry = resource('Microsoft.ContainerRegistry/registries', REGISTRY, '2025-11-01')
    api = resource('Microsoft.App/containerApps', API, '2025-01-01')
    vault = resource('Microsoft.KeyVault/vaults', VAULT, '2023-07-01')
    environment = resource('Microsoft.App/managedEnvironments', 'cae-rf-dev-ag26rf01', '2025-01-01')
    api_identity = resource('Microsoft.ManagedIdentity/userAssignedIdentities', 'id-rf-dev-ag26rf01-api', '2023-01-31')
    if storage['properties']['allowSharedKeyAccess'] is not False or storage['properties']['allowBlobPublicAccess'] is not False:
        raise ValueError('Private OAuth-only storage required')
    if registry['properties']['adminUserEnabled'] is not False or not vault['properties']['enableRbacAuthorization']:
        raise ValueError('Registry or Key Vault protections changed')
    if api['properties']['environmentId'].lower() != environment['id'].lower(): raise ValueError('API environment mismatch')
    parameters = dict(location=environment['location'], dataStorageName=STORAGE, apiIdentityName=api_identity['name'],
        environmentName=environment['name'], containerRegistryName=REGISTRY, keyVaultName=VAULT,
        workerIdentityName=IDENTITY, jobName=JOB, approvalExpiresAtUtc=args.expires)
    args.output.mkdir(parents=True, exist_ok=True)
    parameters_file = args.output / 'deployment-parameters.json'
    def save_parameters():
        parameters_file.write_text(json.dumps({'parameters': {k: {'value': v} for k, v in parameters.items()}}, indent=2))
    def deploy():
        save_parameters()
        common = ['--resource-group', GROUP, '--name', 'editorial-capture-' + args.release_sha[:12],
                  '--template-file', str(ROOT / 'infra/modules/editorial-capture.bicep'), '--parameters', '@' + str(parameters_file.resolve())]
        changes = az('deployment', 'group', 'what-if', *common, '--no-pretty-print')
        allowed = {'microsoft.storage/storageaccounts/blobservices/containers', 'microsoft.storage/storageaccounts/queueservices/queues',
                   'microsoft.managedidentity/userassignedidentities', 'microsoft.authorization/roleassignments', 'microsoft.app/jobs'}
        for change in changes.get('changes', []):
            if change['changeType'] in ('NoChange', 'Ignore'): continue
            if change['changeType'] not in ('Create', 'Modify') or change.get('after', {}).get('type', '').lower() not in allowed:
                raise ValueError('Unexpected infrastructure change')
        (args.output / (args.phase + '-what-if.json')).write_text(json.dumps(changes, indent=2))
        result = az('deployment', 'group', 'create', *common)
        if result['properties']['provisioningState'] != 'Succeeded': raise ValueError('Deployment incomplete')
        (args.output / (args.phase + '-outputs.json')).write_text(json.dumps(result['properties']['outputs'], indent=2))
    if args.phase == 'prepare':
        if args.env_file is None: raise ValueError('Exact local .env path required')
        rows = re.findall(r'^\s*(?:export\s+)?FUNDSFORNGOS_API_KEY_OPENAI\s*=\s*(.+?)\s*$', args.env_file.read_text(), flags=re.M)
        if len(rows) != 1: raise ValueError('Expected one authorized API key variable')
        key = rows[0].strip().strip('"\'')
        if not re.fullmatch(r'sk-[A-Za-z0-9_-]{20,}', key): raise ValueError('Invalid API key format')
        # Only a mode-0600 temporary file is passed to CLI. Neither argv nor outputs include its value.
        with tempfile.TemporaryDirectory(prefix='editorial-secret-') as temporary:
            path = Path(temporary) / 'value'
            path.touch(mode=0o600)
            path.write_text(key)
            secret_id = command(['az', 'keyvault', 'secret', 'set', '--vault-name', VAULT,
                '--name', 'editorial-openai-api-key', '--file', str(path), '--expires', args.expires,
                '--query', 'id', '--output', 'tsv', '--only-show-errors'])
        del key, rows
        if not re.fullmatch(r'https://' + VAULT + r'\.vault\.azure\.net/secrets/editorial-openai-api-key/[0-9a-f]{32}', secret_id):
            raise ValueError('Unexpected secret version URI')
        (args.output / 'secret-reference.json').write_text(json.dumps({'uri': secret_id}))
        deploy()
    elif args.phase == 'build':
        # ACR receives only the explicit worker inputs, never the parent checkout or .env.
        with tempfile.TemporaryDirectory(prefix='editorial-build-') as temporary:
            stage = Path(temporary)
            paths = [*ROOT.glob('tools/offline_ai/*.py'), ROOT / 'tools/offline_ai/ocr/ocr_document.py',
                *ROOT.glob('tools/editorial_worker/*.py'), ROOT / 'tools/editorial_worker/requirements.txt',
                ROOT / 'tools/editorial_worker/requirements.lock', ROOT / 'tools/editorial_worker/Dockerfile',
                ROOT / 'database/Migrations/048_world_country_catalog.sql',
                *ROOT.glob('frontend/funding-platform-web/src/i18n/catalogs/countries-??.ts')]
            for path in paths:
                target = stage / path.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
            build = az('acr', 'build', '--registry', REGISTRY, '--image', 'rise-funding-editorial:' + args.release_sha,
                '--file', 'tools/editorial_worker/Dockerfile', '--platform', 'linux/amd64', '--no-logs', str(stage))
            (args.output / 'image-build.json').write_text(json.dumps(build, indent=2))
        digest = az('acr', 'repository', 'show', '--name', REGISTRY, '--image', 'rise-funding-editorial:' + args.release_sha)['digest']
        if not re.fullmatch('sha256:[0-9a-f]{64}', digest): raise ValueError('Invalid image digest')
        (args.output / 'worker-image.json').write_text(json.dumps({'commit': args.release_sha, 'image': REGISTRY + '.azurecr.io/rise-funding-editorial@' + digest}))
    elif args.phase == 'deploy':
        image = json.loads((args.output / 'worker-image.json').read_text())
        if image['commit'] != args.release_sha or not re.fullmatch(REGISTRY + r'\.azurecr\.io/rise-funding-editorial@sha256:[0-9a-f]{64}', image['image']):
            raise ValueError('Exact built image required')
        secret = json.loads((args.output / 'secret-reference.json').read_text())['uri']
        if not re.fullmatch(r'https://' + VAULT + r'\.vault\.azure\.net/secrets/editorial-openai-api-key/[0-9a-f]{32}', secret):
            raise ValueError('Exact secret version required')
        parameters.update(deployJob=True, image=image['image'], openAiSecretVersionUri=secret)
        deploy()
    else:
        worker = az('resource', 'show', '--resource-group', GROUP, '--resource-type', 'Microsoft.App/jobs', '--name', JOB, '--api-version', '2025-01-01')
        if worker['properties']['provisioningState'] != 'Succeeded': raise ValueError('Worker must be deployed first')
        container = worker['properties']['template']['containers'][0]
        if next(e.get('value') for e in container['env'] if e['name'] == 'EDITORIAL_APPROVAL_EXPIRES') != args.expires:
            raise ValueError('Worker expiry mismatch')
        current = api['properties']['template']['containers'][0]['image']
        release = az('acr', 'repository', 'show', '--name', REGISTRY, '--image', 'rise-funding-api:' + args.release_sha)
        if not current.endswith('@' + release['digest']): raise ValueError('Deploy the exact released API image first')
        settings = {'Enabled': 'true', 'BlobServiceUri': storage['properties']['primaryEndpoints']['blob'],
            'QueueServiceUri': storage['properties']['primaryEndpoints']['queue'], 'ManagedIdentityClientId': api_identity['properties']['clientId'],
            'MaximumRunUsd': '0.10', 'MonthlyBudgetUsd': '1.00', 'DailyCaptureLimit': '20', 'ApprovalExpiresAtUtc': args.expires}
        az('containerapp', 'update', '--resource-group', GROUP, '--name', API, '--set-env-vars',
           *[f'EditorialCapture__{key}={value}' for key, value in settings.items()])
        result = resource('Microsoft.App/containerApps', API, '2025-01-01')
        before = {e['name']: e for e in api['properties']['template']['containers'][0]['env'] if not e['name'].startswith('EditorialCapture__')}
        after = {e['name']: e for e in result['properties']['template']['containers'][0]['env'] if not e['name'].startswith('EditorialCapture__')}
        if before != after or result['properties']['template']['scale'] != api['properties']['template']['scale']:
            raise ValueError('Unrelated API configuration changed')
        (args.output / 'api-activation.json').write_text(json.dumps({'commit': args.release_sha,
            'revision': result['properties']['latestRevisionName'], 'settings': settings}, indent=2))
    print(json.dumps({'phase': args.phase, 'result': 'completed', 'commit': args.release_sha}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Known checks contain no data; never print arbitrary provider or credential exceptions.
        print(json.dumps({'result': 'stopped', 'error': str(error) if type(error) in (ValueError, RuntimeError) else type(error).__name__}))
        raise SystemExit(1)
