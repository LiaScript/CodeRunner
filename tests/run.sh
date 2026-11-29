#!/bin/sh
# Run tests/e2e.py against a CodeRunner image, with the server running like on Heroku:
# as a non-root user with HOME=/coderunner and no access to /root.
#
#   tests/run.sh <image>
set -eu

IMAGE="$1"
TESTS="$(cd "$(dirname "$0")" && pwd)"
NET="coderunner-test-$$"

cleanup() {
    docker rm -f "$NET-server" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker network create "$NET" >/dev/null
docker run -d --name "$NET-server" --network "$NET" --entrypoint sh "$IMAGE" -c '
    useradd -u 18070 -d /coderunner dyno && chown -R dyno /coderunner &&
    exec su dyno -s /bin/sh -c "HOME=/coderunner python3 -m server --host 0.0.0.0 --port 4000"' >/dev/null

docker run --rm --network "$NET" -v "$TESTS:/tests:ro" --entrypoint sh "$IMAGE" -c "
    pip3 install -q websocket-client >/dev/null 2>&1 &&
    for i in \$(seq 1 30); do python3 -c 'import socket; socket.create_connection((\"$NET-server\", 4000), 1)' 2>/dev/null && break; sleep 1; done &&
    python3 /tests/e2e.py ws://$NET-server:4000/" || {
    echo "--- server log"; docker logs --tail 50 "$NET-server"; exit 1;
}
