"""Kafka host partitioning and consumer-group scheduling."""
from dataclasses import asdict
import json
from time import monotonic

from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from confluent_kafka.error import KafkaException
from confluent_kafka import KafkaError


def create_topic(config, topic, partitions, replicas):
    admin = AdminClient(config)
    result = admin.create_topics([NewTopic(topic, num_partitions=partitions,
                                          replication_factor=replicas)],
                                 request_timeout=20)[topic]
    try:
        result.result()
    except KafkaException as exc:
        if exc.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
            raise
    meta = admin.list_topics(topic, timeout=10).topics[topic]
    if meta.error or len(meta.partitions) != partitions or any(
        len(p.replicas) != replicas for p in meta.partitions.values()
    ):
        raise RuntimeError("topic layout differs from requested settings")


def enqueue(config, topic, items):
    producer = Producer({**config, "enable.idempotence": True, "acks": "all",
                         "queue.buffering.max.kbytes": 16384,
                         "delivery.timeout.ms": 60000})
    failed = []
    count = 0

    def receipt(error, message):
        if error:
            failed.append(str(error))

    for event in items:
        if failed:
            raise RuntimeError(failed[0])
        payload = json.dumps(asdict(event), ensure_ascii=False).encode()
        if len(payload) > 900000:
            raise ValueError("send a URL or smaller event, maximum 900000 bytes")
        while True:
            try:
                producer.produce(topic, key=event.host.encode(), value=payload,
                                 on_delivery=receipt)
                count += 1
                break
            except BufferError:
                producer.poll(0.25)
        producer.poll(0)
    if producer.flush(65) or failed:
        raise RuntimeError("Kafka did not acknowledge the entire input")
    return count


def consume(config, topic, group, handle, *, batch=32, idle=None, maximum=None, stop=None):
    """Commit only offsets covered by successful, synchronous handler returns."""
    if batch < 1 or (maximum is not None and maximum < 1):
        raise ValueError("positive batch and maximum required")
    client = Consumer({**config, "group.id": group, "enable.auto.commit": False,
                       "enable.auto.offset.store": False, "auto.offset.reset": "earliest",
                       "max.poll.interval.ms": 600000, "queued.max.messages.kbytes": 16384})
    since = monotonic()
    counts = {}
    total = 0
    pending = {}
    last_commit = since

    def flush():
        nonlocal last_commit
        if pending:
            committed = client.commit(offsets=list(pending.values()), asynchronous=False)
            if any(p.error for p in committed):
                raise RuntimeError("partial Kafka offset commit")
            pending.clear()
        last_commit = monotonic()

    def revoke(consumer, partitions):
        # Discard unconfirmed offsets on rebalance. The shared ledger absorbs replay.
        pending.clear()

    try:
        client.subscribe([topic], on_revoke=revoke, on_lost=revoke)
        while maximum is None or total < maximum:
            if stop and stop():
                break
            msg = client.poll(0.25)
            if msg is None:
                if pending:
                    flush()
                if idle and monotonic() - since >= idle:
                    break
                continue
            if msg.error():
                raise KafkaException(msg.error())
            partition = msg.partition()
            label = handle(msg.value(), msg.key(), partition, msg.offset())
            counts[label] = counts.get(label, 0) + 1
            pending[partition] = TopicPartition(topic, partition, msg.offset() + 1)
            total += 1
            since = monotonic()
            if total % batch == 0 or since - last_commit > 1:
                flush()
        flush()
        return counts
    finally:
        client.close()
