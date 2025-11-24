"""Start the frontend dev server and write a default runtime config.

This script intentionally runs in "frontend-only" mode. Start the backend
and ngrok separately (for example via `./startlocal.sh`) if you need a
public HTTPS URL or a reserved domain.

Behavior:
- Writes `frontend/.env.local` placeholders used by Vite during development.
- Writes `frontend/public/config.json` with a default `apiBase` of
  `http://localhost:8000` if one does not already exist.
- Starts the frontend dev server with `npm run dev` in the `frontend/`
  directory and forwards its stdout/stderr.
"""

import os
import sys
import time
import signal
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(ROOT, 'frontend')
PUBLIC_DIR = os.path.join(FRONTEND_DIR, 'public')


def write_env_local(hosts_value: str = ''):
    env_file = os.path.join(FRONTEND_DIR, '.env.local')
    try:
        with open(env_file, 'w') as f:
            f.write('VITE_API_BASE=\n')
            f.write('VITE_WS_BASE=\n')
            f.write(f'FRONTEND_HOSTS={hosts_value}\n')
        print(f'Wrote {env_file}')
    except Exception as e:
        print('Failed to write .env.local:', e)


def write_default_config(api_base: str = 'http://localhost:8000'):
    os.makedirs(PUBLIC_DIR, exist_ok=True)
    config_path = os.path.join(PUBLIC_DIR, 'config.json')
    if os.path.exists(config_path):
        print(f'Runtime config {config_path} already exists; leaving intact')
        return
    try:
        with open(config_path, 'w') as cf:
            cf.write('{' + '\n')
            cf.write(f'  "apiBase": "{api_base}"' + '\n')
            cf.write('}' + '\n')
        print(f'Wrote default runtime config to {config_path} (apiBase={api_base})')
    except Exception as e:
        print('Failed to write runtime config:', e)


frontend_proc = None


def start_frontend():
    global frontend_proc
    if not os.path.isdir(FRONTEND_DIR):
        print('Frontend directory not found:', FRONTEND_DIR)
        sys.exit(2)
    cmd = ['npm', 'run', 'dev']
    print('Starting frontend:', ' '.join(cmd))
    frontend_proc = subprocess.Popen(cmd, cwd=FRONTEND_DIR)


def shutdown(signum=None, frame=None):
    print('Shutting down...')
    global frontend_proc
    try:
        if frontend_proc and frontend_proc.poll() is None:
            frontend_proc.terminate()
            time.sleep(0.5)
            if frontend_proc.poll() is None:
                frontend_proc.kill()
    except Exception:
        pass
    sys.exit(0)


def main():
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Allow an env override for allowed hosts (optional)
    hosts = os.environ.get('FRONTEND_HOSTS', '')
    write_env_local(hosts)
    write_default_config()
    start_frontend()

    print('\nFrontend started. To expose a public URL, run `./startlocal.sh` which will start a reserved ngrok domain and point it at your backend.')

    try:
        while True:
            time.sleep(1)
            if frontend_proc and frontend_proc.poll() is not None:
                print('Frontend process exited')
                break
    except KeyboardInterrupt:
        shutdown()


if __name__ == '__main__':
    main()
