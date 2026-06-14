#!/bin/sh

python -c '
import socket
import time
import sys
import os
host = os.environ.get("POSTGRES_HOST", "db")
try:
    port = int(os.environ.get("POSTGRES_PORT", 5432))
except Exception:
    port = 5432
start_time = time.time()
connected = False
while time.time() - start_time < 30:
    try:
        with socket.create_connection((host, port), timeout=1):
            connected = True
            break
    except Exception:
        time.sleep(1)
if connected:
    sys.exit(0)
else:
    sys.exit(1)
'

if [ $? -ne 0 ]; then
  echo "Database connection timed out."
  exit 1
fi

echo "Running migrations..."
alembic upgrade head

echo "Starting application..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
