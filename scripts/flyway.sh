#!/usr/bin/env bash
# Runs Flyway (official Docker image) with connection details from FLYWAY_URL / FLYWAY_USER / FLYWAY_PASSWORD.
#   bash scripts/flyway.sh info
#   bash scripts/flyway.sh migrate
#   MIGRATIONS_DIR=/some/dir bash scripts/flyway.sh migrate
#   FLYWAY_DOCKER_NETWORK=host bash scripts/flyway.sh validate   (use on Linux CI to reach localhost)
set -euo pipefail

dir="${MIGRATIONS_DIR:-$(pwd)/db/migrations}"
args=(run --rm -e FLYWAY_URL -e FLYWAY_USER -e FLYWAY_PASSWORD -v "${dir}:/flyway/sql:ro")
if [ -n "${FLYWAY_DOCKER_NETWORK:-}" ]; then
  args+=(--network "${FLYWAY_DOCKER_NETWORK}")
fi

# cleanDisabled=true: the destructive `flyway clean` command can never run from this pipeline.
exec docker "${args[@]}" flyway/flyway:10 -connectRetries=10 -cleanDisabled=true "$@"
