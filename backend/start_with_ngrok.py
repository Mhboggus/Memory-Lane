"""Start the FastAPI app with an ngrok tunnel and print tunnel URL.

Usage:
  python backend/start_with_ngrok.py

This will:
- open an ngrok tunnel for port 8000
- print the public URL (https)
- start uvicorn in the current process (blocking)

Notes:
- Requires `pyngrok` installed (`pip install pyngrok`).
- If you prefer ngrok CLI, you can run `ngrok http 8000` instead.
"""
from pyngrok import ngrok
import os
import uvicorn
import time

PORT = int(os.environ.get('PORT', 8000))

def start_ngrok_and_server():
    # Open a public HTTPS tunnel to the FastAPI port
    print('Opening ngrok tunnel...')
    tunnel = ngrok.connect(PORT, "http")
    public_url = tunnel.public_url
    print('Ngrok tunnel created:', public_url)
    print('You can set this in the frontend as VITE_API_BASE=' + public_url)
    print('Starting uvicorn...')
    # Recommend setting environment variable so other processes can read it
    os.environ['NGROK_URL'] = public_url
    # Wait a moment for tunnel to be fully ready
    time.sleep(0.5)
    # Start uvicorn programmatically. The app path may need to match your layout.
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=PORT, reload=True)

if __name__ == '__main__':
    start_ngrok_and_server()
