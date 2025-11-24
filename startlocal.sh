#!/usr/bin/env bash
set -euo pipefail

DOMAIN="likely-legible-ladybug.ngrok-free.app"
PORT=8000

export API_BASE_URL="https://${DOMAIN}"
echo "[startlocal] Using reserved ngrok domain: https://${DOMAIN}";
echo "[startlocal] Exported API_BASE_URL=${API_BASE_URL}";

echo "[startlocal] Starting FastAPI backend on :${PORT}...";
uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT} --reload &
BACKEND_PID=$!

# Wait for the backend port to be ready (avoid race where ngrok tries IPv6 ::1)
echo "[startlocal] Waiting for backend to accept connections on 127.0.0.1:${PORT}..."
READY=0
for i in $(seq 1 20); do
	if nc -z 127.0.0.1 ${PORT} >/dev/null 2>&1; then
		READY=1
		break
	fi
	sleep 0.5
done
if [ "$READY" -ne 1 ]; then
	echo "[startlocal] Warning: backend did not open port ${PORT} in time; proceeding to start ngrok anyway"
fi

echo "[startlocal] Starting ngrok tunnel bound to reserved domain (requires reservation)...";
# Explicitly target 127.0.0.1 to avoid ngrok dialing IPv6 ::1 which may not be bound
# Use --hostname for reserved domains (ngrok v3+). Falls back to plain http if reservation is not available.
ngrok http --hostname=${DOMAIN} 127.0.0.1:${PORT} &
NGROK_PID=$!

# Generate frontend runtime config + env pointing to reserved domain
echo "[startlocal] Writing frontend/.env.local and frontend/public/config.json";
mkdir -p frontend/public
cat > frontend/.env.local <<EOF
VITE_API_BASE=https://${DOMAIN}
FRONTEND_HOSTS=${DOMAIN}
EOF
cat > frontend/public/config.json <<EOF
{
	"apiBase": "https://${DOMAIN}"
}
EOF

echo "[startlocal] Backend & tunnel ready: https://${DOMAIN}";
echo "Press Ctrl-C to stop."

cleanup() {
	echo "[startlocal] Shutting down...";
	[[ -n "${NGROK_PID:-}" && $(ps -p ${NGROK_PID} -o pid=) ]] && kill ${NGROK_PID} || true
	[[ -n "${BACKEND_PID:-}" && $(ps -p ${BACKEND_PID} -o pid=) ]] && kill ${BACKEND_PID} || true
	wait || true
	echo "[startlocal] Done.";
}
trap cleanup INT TERM

wait
