"""Network-level tests for the authenticated FaceContract relay."""
import asyncio
import json
import unittest

import facecontract_v141 as fc
from gorgon_frame_relay import GorgonFrameRelay

try:
    import websockets
except ImportError:
    websockets = None

@unittest.skipIf(websockets is None, "install websockets>=10,<15")
class TestGorgonFrameRelay(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.relay = GorgonFrameRelay("test-token", port=0)
        self.server = await self.relay.start()
        self.port = self.server.sockets[0].getsockname()[1]
        self.base = f"ws://127.0.0.1:{self.port}"

    async def asyncTearDown(self):
        await self.relay.close()

    def frame(self, seq=0):
        return fc.encode(seq=seq, t_ns=seq * 133333333, dur_us=133333, fps=30,
                         chunk_size=4, payload=[0.1] * 128, flags=fc.FLAG_SPEAKING)

    async def test_byte_exact_fanout_and_control(self):
        async with websockets.connect(self.base + "/avatar?token=test-token") as a, \
                   websockets.connect(self.base + "/avatar?token=test-token") as b, \
                   websockets.connect(self.base + "/ingest?token=test-token") as pub:
            await asyncio.sleep(0.05)
            frame = self.frame()
            await pub.send(frame)
            self.assertEqual(await asyncio.wait_for(a.recv(), 1), frame)
            self.assertEqual(await asyncio.wait_for(b.recv(), 1), frame)
            control = json.dumps({"type": "trigger_reaction", "reaction": "curious"})
            await pub.send(control)
            self.assertEqual(await asyncio.wait_for(a.recv(), 1), control)
            self.assertEqual(await asyncio.wait_for(b.recv(), 1), control)

    async def test_invalid_frame_rejected(self):
        async with websockets.connect(self.base + "/avatar?token=test-token") as a, \
                   websockets.connect(self.base + "/ingest?token=test-token") as pub:
            await pub.send(b"not-a-facecontract-frame")
            with self.assertRaises(Exception):
                await asyncio.wait_for(pub.recv(), 0.5)
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(a.recv(), 0.1)

    async def test_unauthorized_client_closed(self):
        with self.assertRaises(Exception):
            async with websockets.connect(self.base + "/avatar?token=wrong") as ws:
                await asyncio.wait_for(ws.recv(), 0.2)

if __name__ == "__main__":
    unittest.main()
