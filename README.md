# Memory Lane Game & Foreground Single-Person Photo Filter

This repository now contains two components:

1. Memory Lane Game (local multiplayer, FastAPI + React) – lightweight Cards Against Humanity style image game.
2. Foreground Single-Person Photo Filter – original image filtering utility (unchanged below).

---

## Memory Lane Game

### Overview
A local multiplayer party game where players receive image "cards" from the `Game-Photos/` folder. Each round the host sets a prompt, all players submit one image, host reviews submissions, and the game redeals one new card to each player (keeping remaining cards unique and undealt previously).

### Backend (FastAPI)
Location: `backend/app/`

Endpoints:
- `POST /join` – register a player (username, icon) and receive initial 6-card hand.
- `GET /state` – full game state (host usage).
- `POST /start-round` – host sets prompt and clears previous submissions.
- `POST /submit-card` – player submits one card for current round.
- `POST /redeal` – host triggers redeal after reviewing submissions (only valid once everyone submitted).

WebSockets:
- `ws://localhost:8000/ws/host` – host receives full state updates.
- `ws://localhost:8000/ws/player/{playerId}` – individual player updates (hand, prompt, submission status counts).

Static Image Serving:
- Images served from `/cards/<filename>` mapped to `Game-Photos/` directory.

Game Rules Enforced:
- Max 6 players.
- Cards (image filenames) unique per player and never reused once submitted; submitted cards move to discard.
- Redeal only when all active players submitted.
- Each redeal restores players to 6 cards (5 kept + 1 new) if available.

### Backend Development & Run

Create virtual environment (recommended):
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt
```

Run the server:
```bash
uvicorn backend.app.main:app --reload --port 8000
```

Verify:
```bash
curl http://localhost:8000/
```

### Frontend (React)
Location: `frontend/` (Vite + React Router)

Pages:
- `/join` – username + icon form (creates player, stores `playerId`).
- `/game` – player hand, prompt, submit one card per round.
- `/host` – manage rounds, see submissions, redeal.

Run development server:
```bash
cd frontend
npm install
npm run dev
```

Environment override (optional): create `.env` with `VITE_API_BASE=http://localhost:8000` for custom backends.

### Ngrok Usage (Frontend Exposure)
Expose the frontend (port 5173 default):
```bash
ngrok http 5173
```
Copy the https tunnel URL and access `/join` or `/host` remotely. Backend CORS is set to `*` for dev convenience. If you also tunnel backend:
```bash
ngrok http 8000
```
Update `.env` `VITE_API_BASE` to the backend tunnel URL and restart `npm run dev`.

### Automating ngrok for Backend (dev convenience)

If you want to start the backend and open an ngrok tunnel automatically, install `pyngrok` into the backend environment and run the helper script included in this repo:

```bash
# from project root
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
python backend/start_with_ngrok.py
```

This prints a public HTTPS URL (like `https://abcd-12-34-56.ngrok.io`).

Set your frontend `VITE_API_BASE` to that URL when building or running the frontend in "production" mode. Example using the CLI (macOS / zsh):

```bash
# For dev (vite) with the ngrok backend tunnel
VITE_API_BASE="https://abcd-12-34-56.ngrok.io" npm run dev

# For production build
VITE_API_BASE="https://abcd-12-34-56.ngrok.io" npm run build
```

If you're deploying the frontend (e.g. to Vercel), configure the environment variable `VITE_API_BASE` in the host's environment to the ngrok URL or your real backend URL.

### How the frontend chooses API base

The frontend uses `import.meta.env.VITE_API_BASE` (see `frontend/.env.example` and `frontend/.env.production.example`).

- Locally: leave it pointing at `http://localhost:8000` (default in `.env.example`).
- For a remote-exposed backend: set `VITE_API_BASE` to the ngrok public URL before running or building the frontend.

Note: if you want to programmatically overwrite `.env.production` during CI or on a server, just write the file or export the environment variable `VITE_API_BASE` in the environment where `npm run build` runs.

Security note: For production tighten CORS origins and avoid `*`.

---

## Foreground Single-Person Photo Filter

## Core Ideas
- **Detection:** YOLOv8 finds all `person` instances.
- **Depth:** DPT (or alternative) estimates relative depth per pixel.
- **Prominence Scoring:** Combines bounding box size fraction, relative closeness (depth), isolation (low overlap with other boxes), and detection confidence.
- **Selection:** Accept if precisely one person surpasses thresholds and all others are either farther (depth margin) or smaller (size ratio).

## Colab Quick Start
Open a new Colab notebook and run:
```python
!pip install ultralytics transformers timm torch torchvision --quiet
from google.colab import drive
drive.mount('/content/drive')

# Adjust paths to your Drive directories.
SRC = '/content/drive/MyDrive/input_photos'
DST = '/content/drive/MyDrive/filtered_photos'

# Copy script from your workspace if uploaded, else write it inline.
import pathlib, textwrap
script_path = pathlib.Path('foreground_person_filter.py')
if not script_path.exists():
    # (Optional) paste the entire script content here if not using uploaded file.
    pass

!python foreground_person_filter.py --src "$SRC" --dst "$DST" \
    --yolo yolov8n.pt --depth Intel/dpt-large --min-size-frac 0.08 \
    --min-score 0.5 --depth-margin 0.08 --size-margin-ratio 0.5
```

## Tuning Parameters
| Flag | Purpose | Typical Range |
|------|---------|---------------|
| `--det-conf` | YOLO detection confidence cutoff | 0.25 – 0.5 |
| `--min-size-frac` | Minimum area fraction (foreground candidate) | 0.05 – 0.15 |
| `--min-score` | Composite foreground score threshold | 0.45 – 0.65 |
| `--depth-margin` | Required depth difference for background people | 0.05 – 0.15 |
| `--size-margin-ratio` | Max relative size of background vs foreground | 0.4 – 0.7 |

If you find multiple people close in depth and size, tighten `--min-score` or increase `--depth-margin`.

## Optional: Learning Foreground Scoring
The script includes a `ForegroundClassifier` module showing how you could apply backpropagation to learn weighting of features (`size_frac`, `depth_rel`, `isolation`, `conf`). To use:
1. Collect labeled examples (foreground person id or binary label per box).
2. Build a dataset of feature vectors and targets.
3. Train with a simple loop:
```python
model = ForegroundClassifier().to(device)
opt = torch.optim.Adam(model.parameters(), lr=1e-3)
criterion = torch.nn.BCELoss()
for epoch in range(epochs):
    for feats, label in dataloader:  # feats shape [B,4], label shape [B,1]
        feats, label = feats.to(device), label.to(device)
        pred = model(feats)
        loss = criterion(pred, label)
        opt.zero_grad()
        loss.backward()  # backpropagation
        opt.step()
```
Replace heuristic scoring with classifier predictions once trained.

## Local Installation (Virtual Environment)
Create and activate a virtual environment (macOS / Linux):
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

If you need GPU acceleration with PyTorch (and have a supported CUDA setup), refer to the official PyTorch install selector and install the matching `torch`/`torchvision` wheels before the rest:
```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
pip install -r requirements.txt --no-deps
```
(`--no-deps` prevents overriding the CUDA-enabled wheels.)

Verify installation:
```bash
python -c "import torch, ultralytics, transformers; print(torch.__version__)"
```

Run the script locally:
```bash
python foreground_person_filter.py --src /path/to/input_images --dst /path/to/output_images \
    --yolo yolov8n.pt --depth Intel/dpt-large
```

Optional: freeze exact versions after testing for reproducibility:
```bash
pip freeze > requirements.lock.txt
```

## Notes
- Depth maps are relative; if your model yields inverted depth (farther=smaller), invert logic by replacing `depth_rel` computation accordingly.
- For high-resolution images consider downscaling for speed, but maintain aspect ratio.
- If performance is slow, switch to a smaller depth model (e.g., `Intel/dpt-hybrid`) or a smaller YOLO variant you already use.

## Troubleshooting
- "Import not resolved": Ensure Colab cell installed all dependencies before running script.
- Many false foreground picks: Increase `--min-score` or raise `--min-size-frac`.
- Missing intended foreground: Lower `--min-score` slightly or reduce `--min-size-frac`.

## License & Use
No license header added; integrate into your workflow as needed.

---

## Combined Project Notes
- Image game uses the existing `Game-Photos/` directory (ensure it contains JPG/PNG files).
- Filtering script is independent and can be run alongside the game environment if the virtual environment includes its dependencies.

## Next Steps (Game)
Frontend implementation & WebSocket integration will follow. Watch this README for updates once the React client is added.
