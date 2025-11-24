from __future__ import annotations
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import os

from .state import manager, IMAGE_FOLDER
import logging

logger = logging.getLogger("memorylane")
logging.basicConfig(level=logging.INFO)
from fastapi.responses import FileResponse, JSONResponse
from .websockets import connections

app = FastAPI()

# Allow local dev origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For local dev & ngrok tunneling; tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Images served via explicit route below (see @app.get("/cards/{filename}"))
# to ensure CORS headers are always present for cross-origin frontend
        

@app.get("/api/cards/list")
def list_cards():
    """Return a list of available card filenames for debugging."""
    try:
        files = [p.name for p in IMAGE_FOLDER.iterdir() if p.is_file() and p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.gif'}]
        logger.info("/cards/list requested; found %d files", len(files))
        return {"count": len(files), "files": sorted(files)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/cards/raw/{filename}")
def raw_card(filename: str):
    """Serve a single card file via FileResponse to help debug access from clients."""
    safe_path = IMAGE_FOLDER / filename
    if not safe_path.exists() or not safe_path.is_file():
        logger.warning("/cards/raw/%s requested but not found", filename)
        raise HTTPException(status_code=404, detail="Not found")
    try:
        size = safe_path.stat().st_size
    except Exception:
        size = None
    logger.info("/cards/raw/%s served (size=%s bytes)", filename, size)
    # Use FileResponse to stream the file back
    return FileResponse(path=str(safe_path), media_type=None, filename=filename)

class JoinRequest(BaseModel):
    username: str
    icon: str

class JoinResponse(BaseModel):
    playerId: str
    hand: list[str]

class PromptRequest(BaseModel):
    prompt: str

class SubmitRequest(BaseModel):
    playerId: str
    cardId: str
class WinnerRequest(BaseModel):
    cardId: str

@app.post("/join", response_model=JoinResponse)
def join(data: JoinRequest):
    if len(manager.state.players) >= 6:
        raise HTTPException(status_code=400, detail="Game full (max 6 players)")
    player = manager.join_player(data.username, data.icon)
    return JoinResponse(playerId=player.id, hand=player.currentHand)

@app.get("/state")
def host_state():
    return manager.get_host_state()

@app.post("/start-game")
def start_game():
    """Start game with a random prompt - auto-triggers round start"""
    manager.start_round()  # Uses random prompt internally
    return {"ok": True, "prompt": manager.state.currentPrompt}

@app.post("/start-round")
def start_round(data: PromptRequest):
    manager.start_round(data.prompt)
    return {"ok": True}

@app.post("/submit-card")
def submit_card(data: SubmitRequest):
    success = manager.submit_card(data.playerId, data.cardId)
    if not success:
        raise HTTPException(status_code=400, detail="Submit failed")
    # If all submitted notify host via websockets
    return {"ok": True, "allSubmitted": manager.all_submitted()}

@app.post("/redeal")
def redeal():
    success = manager.redeal_after_round()
    if not success:
        raise HTTPException(status_code=400, detail="Redeal conditions not met")
    return {"ok": True}

@app.post("/select-winner")
def select_winner(data: WinnerRequest):
    success = manager.select_winner_and_advance(data.cardId)
    if not success:
        raise HTTPException(status_code=400, detail="Winner selection failed")
    return {"ok": True, "winner": manager.state.roundWinnerPlayerId}

@app.get("/cards/{filename}")
async def serve_card(filename: str, request: Request):
    """Explicit image serving endpoint with strong logging & CORS.

    Replaces the previous StaticFiles mount so we can guarantee headers and
    diagnose failures (especially on mobile / tunnel mismatches). Supports HEAD via FastAPI automatic handling.
    """
    safe_path = IMAGE_FOLDER / filename
    if not safe_path.exists() or not safe_path.is_file():
        logger.warning("/cards/%s not found", filename)
        raise HTTPException(status_code=404, detail="Not found")
    try:
        size = safe_path.stat().st_size
    except Exception:
        size = None
    client = request.client.host if getattr(request, 'client', None) else 'unknown'
    referer = request.headers.get('referer', '')
    ua = request.headers.get('user-agent', '')
    logger.info("IMG serve /cards/%s size=%s client=%s referer=%s ua=%s", filename, size, client, referer, ua)
    resp = FileResponse(path=str(safe_path), media_type=None, filename=filename)
    # CORS: allow cross-origin image loads with crossOrigin=anonymous
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Methods'] = 'GET, HEAD, OPTIONS'
    resp.headers['Access-Control-Allow-Headers'] = '*'
    return resp

@app.head("/cards/{filename}")
async def head_card(filename: str, request: Request):
    """Explicit HEAD support for image to avoid 405 when clients probe metadata.
    Returns headers only (no body)."""
    safe_path = IMAGE_FOLDER / filename
    if not safe_path.exists() or not safe_path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    try:
        size = safe_path.stat().st_size
    except Exception:
        size = None
    client = request.client.host if getattr(request, 'client', None) else 'unknown'
    referer = request.headers.get('referer', '')
    ua = request.headers.get('user-agent', '')
    logger.info("IMG HEAD /cards/%s size=%s client=%s referer=%s ua=%s", filename, size, client, referer, ua)
    # Build a FileResponse then strip body by setting content length only
    resp = FileResponse(path=str(safe_path), media_type=None, filename=filename)
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Methods'] = 'GET, HEAD, OPTIONS'
    resp.headers['Access-Control-Allow-Headers'] = '*'
    # Starlette will automatically send headers; body omitted for HEAD.
    return resp

@app.options("/cards/{filename}")
async def options_card(filename: str):
    """CORS preflight for image requests (some clients may issue OPTIONS)."""
    return JSONResponse(
        content={},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
            "Access-Control-Allow-Headers": "*",
        }
    )

@app.websocket("/ws/host")
async def ws_host(websocket: WebSocket):
    host_id = await connections.connect_host(websocket)
    try:
        while True:
            try:
                # host may send ping messages or trigger updates
                _ = await websocket.receive_text()
                await connections.send_host_state()
            except RuntimeError:
                break
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.exception("WebSocket host loop error: %s", e)
                break
    except Exception as e:
        logger.exception("WebSocket host handler unexpected exception: %s", e)
    finally:
        try:
            await connections.disconnect_host(host_id)
        except Exception:
            logger.exception("Error disconnecting host %s", host_id)

@app.websocket("/ws/player/{player_id}")
async def ws_player(websocket: WebSocket, player_id: str):
    await connections.connect_player(player_id, websocket)
    try:
        while True:
            try:
                _ = await websocket.receive_text()  # client heartbeat or requests
                await connections.send_player_state(player_id)
            except RuntimeError:
                break
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.exception("WebSocket player loop error for %s: %s", player_id, e)
                break
    except Exception as e:
        logger.exception("WebSocket player handler unexpected exception for %s: %s", player_id, e)
    finally:
        try:
            await connections.disconnect_player(player_id)
        except Exception:
            logger.exception("Error disconnecting player %s", player_id)

# Hooks to broadcast after mutations
@app.middleware("http")
async def broadcast_after_request(request, call_next):
    # Log requests to static image mount for debugging (include some headers)
    if request.url.path.startswith("/cards"):
        client = request.client.host if getattr(request, 'client', None) else 'unknown'
        host_hdr = request.headers.get('host', '')
        referer = request.headers.get('referer', '')
        ua = request.headers.get('user-agent', '')
        logger.info("HTTP %s %s from %s (Host=%s Referer=%s UA=%s)", request.method, request.url.path, client, host_hdr, referer, ua)
    response = await call_next(request)
    # Ensure static /cards responses include permissive CORS headers so images
    # can be loaded cross-origin by the frontend (useful when frontend and
    # backend are exposed on different ngrok hosts).
    if request.url.path.startswith("/cards"):
        try:
            response.headers['Access-Control-Allow-Origin'] = '*'
            response.headers['Access-Control-Allow-Methods'] = 'GET, HEAD, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = '*'
        except Exception:
            pass
    # After state-changing endpoints, broadcast updates
    if request.url.path in {"/join", "/start-game", "/start-round", "/submit-card", "/redeal"}:
        await connections.broadcast_players()
    if request.url.path == "/select-winner":
        await connections.broadcast_players()
    return response

# Dev root
@app.get("/")
def root():
    return {"message": "Memory Lane Game backend running"}

@app.get("/config.json")
def get_config():
    """Runtime config endpoint for frontend to discover backend URL dynamically.
    
    Returns the current backend base URL (from env or inferred from request).
    Enables frontend to avoid hardcoded/stale tunnel URLs.
    """
    # Try to read from env var first, otherwise infer from request
    api_base = os.getenv('API_BASE_URL', None)
    if not api_base:
        # Fallback: construct from request (useful when behind ngrok)
        # Note: In production, set API_BASE_URL env explicitly
        api_base = 'http://localhost:8000'  # Safe default
    
    response = JSONResponse(content={"apiBase": api_base})
    # Add CORS headers so frontend can fetch this cross-origin
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = '*'
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return response

# Uvicorn entry
# Run with: uvicorn backend.app.main:app --reload
