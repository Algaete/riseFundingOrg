"""Explicit loopback-only Azurite contract check; never reads cloud credentials."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import uuid

from azure.storage.blob import ContainerClient
from azure.storage.queue import QueueClient
from azure_transport import AzureStore
import cloud_artifacts as artifacts


def main():
    # Synthetic emulator key, deliberately unrelated to any real Azure account.
    connection = ('DefaultEndpointsProtocol=http;AccountName=editorialtest;'
        'AccountKey=c3ludGhldGljLWxvY2FsLXRlc3Qta2V5LW9ubHktMTIzNDU2Nzg5MA==;'
        'BlobEndpoint=http://127.0.0.1:11000/editorialtest;'
        'QueueEndpoint=http://127.0.0.1:11001/editorialtest;')
    name = 'editorial-' + uuid.uuid4().hex
    with ContainerClient.from_connection_string(connection, name, retry_total=0) as container, QueueClient.from_connection_string(connection, name, retry_total=0) as queue:
        container.create_container()
        queue.create_queue()
        try:
            store = AzureStore(container)
            assert store.write('state.json', b'initial', None)
            assert not store.write('state.json', b'overwrite', None)
            raw, etag = store.read('state.json', 20)
            assert raw == b'initial'
            def contender(i): return store.write('state.json', str(i).encode(), etag)
            with ThreadPoolExecutor(max_workers=10) as pool:
                assert sum(pool.map(contender, range(20))) == 1
            assert not store.write('state.json', b'lost update', etag)
            try:
                store.read('state.json', 0)
                raise AssertionError('Oversized reads must fail')
            except ValueError:
                pass
            artifacts.immutable(store, 'attempt.json', b'attempt-before-http')
            artifacts.immutable(store, 'attempt.json', b'attempt-before-http')
            try:
                artifacts.immutable(store, 'attempt.json', b'altered')
                raise AssertionError('Immutable evidence changed')
            except ValueError:
                pass
            payload = json.dumps({'version': 1, 'opportunityId': str(uuid.uuid4()), 'jobId': str(uuid.uuid4()), 'phase': 'capture'})
            queue.send_message(payload, time_to_live=60)
            message = next(iter(queue.receive_messages(messages_per_page=1, visibility_timeout=30)))
            assert message.content == payload  # .NET sends raw JSON, without base64 encoding.
            assert list(queue.receive_messages(messages_per_page=1)) == []
            queue.delete_message(message)
            assert list(queue.peek_messages()) == []
            for _ in range(10): artifacts.reserve_month(store, str(uuid.uuid4()), datetime.now(timezone.utc))
            try:
                artifacts.reserve_month(store, str(uuid.uuid4()), datetime.now(timezone.utc))
                raise AssertionError('Monthly cap exceeded')
            except ValueError as error:
                assert str(error) == 'monthly-budget-limit'
            print(json.dumps({'result': 'passed', 'concurrentStateClaims': 1, 'paidReservationsLimit': 10,
                              'queueEncoding': 'raw-json', 'cloudAccess': False, 'providerCalls': 0}))
        finally:
            queue.delete_queue()
            container.delete_container()


if __name__ == '__main__':
    main()
