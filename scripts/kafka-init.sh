#!/bin/bash
set -eu
BOOTSTRAP="${KAFKA_BROKER:-kafka:9092}"
TOPIC="${KAFKA_TOPIC:-devops-logs}"

if [[ -x /opt/kafka/bin/kafka-topics.sh ]]; then
  KAFKA_TOPICS=/opt/kafka/bin/kafka-topics.sh
elif [[ -x /opt/bitnami/kafka/bin/kafka-topics.sh ]]; then
  KAFKA_TOPICS=/opt/bitnami/kafka/bin/kafka-topics.sh
else
  echo "kafka-topics.sh not found" >&2
  exit 1
fi

echo "[kafka-init] waiting for broker ${BOOTSTRAP}"
for i in $(seq 1 90); do
  if "$KAFKA_TOPICS" --bootstrap-server "$BOOTSTRAP" --list >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

"$KAFKA_TOPICS" --bootstrap-server "$BOOTSTRAP" --create --if-not-exists \
  --topic "$TOPIC" \
  --partitions 3 \
  --replication-factor 1 \
  --config retention.ms=10800000 \
  --config retention.bytes=-1 \
  --config segment.ms=3600000 \
  --config segment.bytes=67108864

echo "[kafka-init] topic describe:"
"$KAFKA_TOPICS" --bootstrap-server "$BOOTSTRAP" --describe --topic "$TOPIC"
echo "[kafka-init] retention.ms=10800000 (3 hours) applied"
