"""WebSocket stream route — placeholder for Phase 1.

Phase 0: echoes back a not-implemented message so the endpoint exists and can be
wired into the frontend. Phase 1 will connect to FunASR and stream bilingual output.
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws/stream")
async def stream(ws: WebSocket) -> None:
    await ws.accept()
    try:
        # Phase 0: acknowledge + wait. Phase 1 wires FunASR here.
        await ws.send_json(
            {"type": "status", "message": "Stream connected. ASR wiring arrives in Phase 1."}
        )
        while True:
            await ws.receive_bytes()  # discard incoming audio for now
    except WebSocketDisconnect:
        return
