#!/bin/sh
# Run tests/e2e.py against a CodeRunner image, with the server running like on Heroku:
# as a non-root user with HOME=/coderunner and no access to /root.
# A second server with only two slots and a short idle limit is used for the queue tests,
# a third one with little memory for the test of the weights.
#
#   tests/run.sh <image>
set -eu

IMAGE="$1"
TESTS="$(cd "$(dirname "$0")" && pwd)"
NET="coderunner-test-$$"

cleanup() {
    docker rm -f "$NET-server" "$NET-small" "$NET-memory" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker network create "$NET" >/dev/null
server() {  # name, environment
    docker run -d --name "$1" --network "$NET" --entrypoint sh "$IMAGE" -c "
        useradd -u 18070 -d /coderunner dyno && chown -R dyno /coderunner &&
        exec su dyno -s /bin/sh -c 'HOME=/coderunner $2 python3 -m server --host 0.0.0.0 --port 4000'" >/dev/null
}

server "$NET-server" ""
server "$NET-small" "CODERUNNER_MAX_RUNS=2 CODERUNNER_IDLE_LIMIT=3"
server "$NET-memory" "CODERUNNER_MEMORY_MB=300"

docker run --rm --network "$NET" -v "$TESTS:/tests:ro" -e "QUEUE_URL=ws://$NET-small:4000/" -e "MEMORY_URL=ws://$NET-memory:4000/" --entrypoint sh "$IMAGE" -c "
    pip3 install -q websocket-client >/dev/null 2>&1 &&
    PYTHONPATH=/coderunner python3 /tests/test_scheduler.py &&
    PYTHONPATH=/coderunner python3 /tests/test_weights.py &&
    PYTHONPATH=/coderunner python3 /tests/test_jail.py &&
    for i in \$(seq 1 30); do python3 -c 'import socket; [socket.create_connection((name, 4000), 1) for name in (\"$NET-server\", \"$NET-small\", \"$NET-memory\")]' 2>/dev/null && break; sleep 1; done &&
    python3 /tests/e2e.py ws://$NET-server:4000/" || {
    echo "--- server log"; docker logs --tail 50 "$NET-server"; echo "--- small server log"; docker logs --tail 50 "$NET-small"; exit 1;
}
