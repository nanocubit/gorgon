# Gorgon transport architecture: LiveKit → UE5

## Data path

```text
LiveKit Agent (TTS output PCM)
  └─ GorgonLiveKitBridge
       └─ FaceContract v1.4.1 binary frames
            └─ WebSocketFramePublisher (/ingest)
                 └─ GorgonFrameRelay
                      └─ /avatar WebSocket clients (UE5 plugin)
```

The LiveKit worker publishes frames to the relay when both `GORGON_FACE_WS_URL`
and `GORGON_FACE_WS_TOKEN` are set. Example: `wss://relay.example.com/ingest`
behind TLS termination. The relay token is a shared secret; do not expose it
in browser or Unreal client builds. Non-loopback binds require a token of at
least 24 characters.

`/ingest` accepts one publisher. It validates every binary FaceContract frame
with the repository decoder before fan-out. `/avatar` accepts multiple UE5
clients. Each client has a two-frame latest-wins queue so a slow renderer skips
stale animation frames rather than accumulating latency. Control messages use
a separate bounded FIFO and are never evicted by frame pressure; a client that
cannot drain control messages is disconnected. Client-originated commands are
not forwarded upstream in this version.

Face frames are lossy/latest-state data; control messages remain reliable and
ordered over the WebSocket connection. Use `wss://` in production. The LiveKit
DataChannel fallback remains available when no relay is configured; FaceContract
frames use `reliable=False` there.

## Run the relay

Install `websockets>=10,<15`, then run from the repository root:

```python
import asyncio, os
from gorgon_frame_relay import GorgonFrameRelay

async def main():
    relay = GorgonFrameRelay(os.environ["GORGON_FACE_WS_TOKEN"],
                             host="0.0.0.0", port=8765)
    await relay.start()
    await asyncio.Future()

asyncio.run(main())
```

TLS must be terminated by a trusted reverse proxy in front of the relay.
