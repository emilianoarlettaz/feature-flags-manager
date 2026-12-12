#!/bin/sh
set -e

alembic upgrade head

if [ "$SEED_SAMPLE_DATA" = "true" ]; then
  python -m app.seed
fi

# The app writes its own JSON access log (with request ids), so uvicorn's is disabled.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log --proxy-headers
