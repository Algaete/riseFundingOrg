"""Managed identity only; exactly one queue message per short-lived replica."""
import json
import os
import re


class AzureStore:
    def __init__(self, container):
        self.container = container

    def read(self, path, maximum):
        from azure.core import MatchConditions
        from azure.core.exceptions import ResourceNotFoundError
        blob = self.container.get_blob_client(path)
        try:
            properties = blob.get_blob_properties()
            if properties.size > maximum:
                raise ValueError('blob-size-limit')
            raw = blob.download_blob(etag=properties.etag, match_condition=MatchConditions.IfNotModified).readall()
            if len(raw) > maximum:
                raise ValueError('blob-size-limit')
            return raw, properties.etag
        except ResourceNotFoundError:
            return None

    def write(self, path, raw, etag):
        from azure.core import MatchConditions
        from azure.core.exceptions import HttpResponseError
        from azure.storage.blob import ContentSettings
        try:
            kwargs = {'overwrite': etag is not None, 'content_settings': ContentSettings(content_type='application/octet-stream', cache_control='no-store')}
            if etag is not None:
                kwargs.update(etag=etag, match_condition=MatchConditions.IfNotModified)
            self.container.get_blob_client(path).upload_blob(raw, **kwargs)
            return True
        except HttpResponseError as error:
            if error.status_code in (409, 412):
                return False
            raise


def main():
    from azure.identity import ManagedIdentityCredential
    from azure.storage.blob import ContainerClient
    from azure.storage.queue import QueueClient
    import cloud_artifacts as artifacts
    from cloud_worker import Worker
    client = artifacts.identifier(os.environ['AZURE_CLIENT_ID'])
    blob_url, queue_url = os.environ['EDITORIAL_BLOB_URI'], os.environ['EDITORIAL_QUEUE_URI']
    for url, service in [(blob_url, 'blob'), (queue_url, 'queue')]:
        if not re.fullmatch(r'https://[a-z0-9]{3,24}\.' + service + r'\.core\.windows\.net/?', url):
            raise ValueError('invalid-storage-endpoint')
    credential = ManagedIdentityCredential(client_id=client)
    options = {'retry_total': 2, 'connection_timeout': 10, 'read_timeout': 20, 'logging_enable': False}
    with credential, ContainerClient(blob_url, 'editorial-captures', credential=credential, **options) as container, QueueClient(queue_url, 'editorial-captures', credential=credential, **options) as queue:
        message = next(iter(queue.receive_messages(messages_per_page=1, visibility_timeout=900)), None)
        if message is None:
            return
        Worker(AzureStore(container), os.environ['EDITORIAL_APPROVAL_EXPIRES']).process(message.content)
        queue.delete_message(message)
        print(json.dumps({'status': 'delivery-finished'}), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print(json.dumps({'status': 'delivery-stopped-no-provider-retry'}), flush=True)
        raise SystemExit(1)
