#!/bin/sh
# Starts Pramaan at http://localhost:8080 on macOS or Linux. Options: --reset loads documents again, --standin avoids calling the AI.
cd "$(dirname "$0")" || exit 1
files="-f docker-compose.yml"; reset=""
for a in "$@"; do
  [ "$a" = "--standin" ] && files="$files -f docker-compose.test.yml"
  [ "$a" = "--reset" ] && reset="--reset"
done
[ -z "$NEBIUS_API_KEY" ] && echo "NEBIUS_API_KEY is not set. Students will get document links instead of written answers."
docker compose $files up -d --build db redis && docker compose $files run --rm --build api python -m app.seed $reset && docker compose $files up -d --build && echo "Pramaan is running at http://localhost:${PORT:-8080}"
