"""Authenticated WebSocket relay for FaceContract frames from LiveKit to UE5."""
from __future__ import annotations
import asyncio
import json
import logging
from urllib.parse import parse_qs, urlparse
from typing import Optional

import facecontract_v141 as fc

log = logging.getLogger("gorgon.relay")

class GorgonFrameRelay:
    def __init__(self, token: str, host: str = "127.0.0.1", port: int = 8765,
                 frame_queue_depth: int = 2, control_queue_depth: int = 32):
        if not token:
            raise ValueError("relay token must not be empty")
        if host not in ("127.0.0.1", "::1", "localhost") and len(token) < 24:
            raise ValueError("non-loopback relay requires a token of at least 24 characters")
        self.token, self.host, self.port = token, host, port
        self.frame_queue_depth = frame_queue_depth
        self.control_queue_depth = control_queue_depth
        self.publisher = None
        self.clients = set()
        self._client_map = {}
        self.server = None

    def _authorized(self, websocket) -> bool:
        path = getattr(websocket, "path", None) or getattr(websocket, "request", None)
        if not isinstance(path, str):
            path = getattr(path, "path", "/")
        query = parse_qs(urlparse(path).query)
        supplied = query.get("token", [""])[0]
        return supplied == self.token

    async def handler(self, websocket, path=None):
        request_path = path or getattr(websocket, "path", None)
        if request_path is None:
            request_path = getattr(getattr(websocket, "request", None), "path", "/")
        role = urlparse(request_path).path
        if not self._authorized(websocket):
            await websocket.close(code=4401, reason="unauthorized")
            return
        if role == "/ingest":
            if self.publisher is not None:
                await websocket.close(code=4409, reason="publisher already connected")
                return
            self.publisher = websocket
            try:
                async for message in websocket:
                    if isinstance(message, bytes):
                        try:
                            self._validate_frame(message)
                        except Exception:
                            await websocket.close(code=4400, reason="invalid FaceContract frame")
                            break
                        self._broadcast_frame(message)
                    else:
                        self._broadcast_control(message)
            finally:
                if self.publisher is websocket:
                    self.publisher = None
            return
        if role != "/avatar":
            await websocket.close(code=4404, reason="unknown endpoint")
            return
        client = {"ws": websocket, "frames": asyncio.Queue(self.frame_queue_depth),
                  "controls": asyncio.Queue(self.control_queue_depth)}
        self.clients.add(id(client))
        self._client_map[id(client)] = client
        sender = asyncio.create_task(self._send_loop(client))
        try:
            async for message in websocket:
                # Client-originated commands are intentionally not forwarded upstream yet.
                if isinstance(message, str):
                    try:
                        doc = json.loads(message)
                    except Exception:
                        continue
                    if doc.get("type") == "ping":
                        await websocket.send(json.dumps({"type": "pong"}))
        finally:
            sender.cancel()
            try:
                await sender
            except asyncio.CancelledError:
                pass
            self.clients.discard(id(client))
            self._client_map.pop(id(client), None)


    @staticmethod
    def _validate_frame(frame: bytes):
        decoded = fc.decode(frame)
        if decoded["bs_count"] not in fc.SUPPORTED_BS_COUNTS:
            raise ValueError("unsupported FaceContract profile")
        return decoded

    def _broadcast_frame(self, frame: bytes):
        for client in tuple(self._client_map.values()):
            q = client["frames"]
            if q.full():
                try:
                    q.get_nowait()  # latest-wins: discard stale frame only
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(frame)

    def _broadcast_control(self, message: str):
        for client in tuple(self._client_map.values()):
            q = client["controls"]
            if q.full():
                log.warning("control queue full; disconnecting slow avatar client")
                asyncio.create_task(client["ws"].close(code=1013, reason="control backpressure"))
                continue
            q.put_nowait(message)

    async def _send_loop(self, client):
        ws, frames, controls = client["ws"], client["frames"], client["controls"]
        while True:
            if not controls.empty():
                await ws.send(controls.get_nowait())
                continue
            if not frames.empty():
                await ws.send(frames.get_nowait())
                continue
            ct = asyncio.create_task(controls.get())
            ft = asyncio.create_task(frames.get())
            done, pending = await asyncio.wait((ct, ft), return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            # Preserve control priority if both queues became ready together.
            for task in (ct, ft):
                if task in done:
                    await ws.send(task.result())

    async def start(self):
        import websockets
        self.server = await websockets.serve(self.handler, self.host, self.port, max_size=2**20)
        return self.server

    async def close(self):
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
            self.server = None

class WebSocketFramePublisher:
    """Async context-managed publisher used by the LiveKit worker."""
    def __init__(self, url: str, token: str):
        self.url = url
        self.token = token
        self.ws = None

    async def connect(self):
        import websockets
        self.ws = await websockets.connect(self.url + ("&" if "?" in self.url else "?") +
                                           "token=" + self.token)
        return self

    async def publish(self, frame: bytes):
        if self.ws is None:
            raise RuntimeError("publisher is not connected")
        await self.ws.send(frame)

    async def publish_control(self, message: str):
        if self.ws is None:
            raise RuntimeError("publisher is not connected")
        await self.ws.send(message)

    async def close(self):
        if self.ws is not None:
            await self.ws.close()
            self.ws = None
