# Gorgon — face-animation chunk streaming

Streaming pipeline for lip-sync / facial-animation chunks from a TTS+face model
to a browser avatar over WebSocket, built around a strict binary wire contract
(**facecontract v1.4.1**, magic `GRG1`).

```
face model ──chunks──▶ UtteranceStateMachine ──▶ SessionStateMachine ──▶ Gorgon (glue)
   VAD events ──────────────▶  (IDLE / BUFFERING /     (owns seq, t_ns,      (peek → encode →
                               SPEAKING / HANGOVER)     queue, backpressure)  commit → wire frame)
```

Everything in this repository is **locked and verified by real runs** (all
runs executed locally): the self-test prints identical CRCs across runs
(determinism gate), 70 Python unit tests pass (43 wire/glue/edge + 9 channel
guards + 18 bridge wire-side tests), an independent JS decoder re-verified all 22 frames (16 session +
6-chunk speech_to_idle stream), a behavior test validates the OEF tuning,
the §7.2 crossfade gate and the abort-on-resume edge — and a **mutation
matrix** (`MUTATION_MATRIX.md`) proves the suite actually kills semantic
drift: 38/39 mutants killed (97.4%), the one survivor documented as accepted.
CI is **not** wired yet (403 on workflow creation), so the "Golden CRC pin"
step is currently enforced by `test_retargeting_smoke.py` T3 in the local
suite, not by Actions.

## Repository layout

| File | What it is |
|---|---|
| `PROTOCOL.md` | Wire protocol specification (v1.4.1): frame layout, flags, timing, CRC invariants, session rules, client tuning, versioning policy |
| `facecontract_v141.py` | Wire format: atomic `encode()` / validating `decode()`, 5 canonical vectors, 16-frame session scenario, `.fc14` vector generator (`--vectors`) |
| `facecontract_v141.mjs` | Independent ESM JS decoder (`decodeFrame`, `unpackStream`, CRC-32 written from scratch) + `CrossfadeFilter` (§7.2 reference implementation) |
| `gorgon_state.py` | `UtteranceStateMachine` (IDLE_STREAMING → BUFFERING → SPEECH_STREAMING → SPEECH_HANGOVER) and `SessionStateMachine` (owns seq / t_ns / queue, `peek()`/`commit()`) |
| `gorgon_glue.py` | `Gorgon` glue: payload selection (model queue → hold-last tail → idle), encode, per-WebSocket session, stale-guard, metrics |
| `gorgon_ws_bridge.py` | Plain WebSocket bridge feeding the GorgonMetaHuman UE5 plugin: one `Gorgon` per connection, fps-paced binary frames, `trigger_reaction` JSON (text), client JSON control; console `speech/stop/trigger/metrics/quit`; `--self-test` offline conformance |
| `livekit_bridge.py` | LiveKit Agents ⇄ Gorgon bridge: VAD/STT/LLM/TTS wiring (v0.x `VoiceAssistant`, Cartesia ru TTS tee), RMS audio→blendshape placeholder, lazy speech→idle crossfade, Data Channel publishing (`avatar.fc14.v1`/`.triggers.v1`/`.state.v1`, reliable); wire-side classes run without the LiveKit SDK |
| `test_livekit_bridge.py` | 18 wire-side tests for both bridges (no livekit SDK): converter chunk-period alignment (6400 B @ 24kHz/cs4/fps30), lazy crossfade arming vs the glue's stale-tail clear, I1–I6 + residue on every published frame, bs32/72 levels |
| `test_facecontract_wire.py` | Wire-level defence-in-depth: `payload_len` before CRC, residue invariants, one-hot flags at encode AND decode (reflag helper), big-endian CRC diagnostic |
| `test_gorgon_glue.py` | 12 glue/scenario tests with wire-level invariant checks (`decode()` on emitted frames) |
| `test_gorgon_edge.py` | Edge cases E1–E5: hangover deadline, late model chunks, reconnect epoch, 1-hour timing drift, HANGOVER queue semantics |
| `verify.js` | Independent conformance runner (Node): decode + re-encode roundtrip on all 16 session frames + EXPECTED pin on the 6-chunk `speech_to_idle` stream, invariants I1/I2/I3/I9, corruption probe |
| `verify_behavior.mjs` | Client-side behavior test: OEF profiles over `idle_breathing_blink.fc14` (blink peak ≥ 0.85, jawOpen window, 300 ms decay, no NaN) + crossfade gate over `speech_to_idle.fc14` (Test 7: raw snap 0.23 → blended delta < 0.15) + abort-on-resume (Test 8: `isSpeaking=true` mid-blend returns the raw frame) |
| `channels.json` | Channel dictionary (v1.4.2 artifact, metadata only — zero wire bytes): all 72 channels, frozen indices, per-Premium-channel `coverage` classification (genuine_gap / composition_alternative / redundant_with_arkit), candidate `metahuman_target` DNA raw-control names (Ada.dna cross-check, decision (b) — 71/72 mapped, 87/258 raw controls claimed, 12 channels verified-external via ARKitRemap V3, the rest unverified until UE editor round-trip) |
| `RETARGETING.md` | Client-side rig mapping guide (advisory): name-identity ranges, Premium implementation priority, tongueOut actionable guidance (MetaHuman/NVIDIA numbers cited, not counted) |
| `test_retargeting_smoke.py` | Channel-order guards: hard-coded Core-32 pin, channels.json ↔ code NAMES consistency, byte-exact regeneration of all six §8 streams, coverage/semantic tests, T9 v2 map-sensitivity (generators must consume `NAME_TO_INDEX`; v2 displaces EVERY generator-addressed name onto a far index after the mutation matrix measured that the v1 swap was blind to an eyeBlink* raw-index regression) |
| `mutation_matrix.py` | Mutation-testing harness (P1): 39 semantic mutants across 5 categories (wire format / channel names / generator signals / state machine / stored fixtures), each applied to a temp copy and run against all 6 executors (4 Python suites + 2 Node verifiers); killers predicted a-priori and compared against actuals |
| `MUTATION_MATRIX.md` | The generated matrix + mutation score (38/39 = 97.4%), survivor dispositions, prediction-mismatch analysis and run history; raw data in `mutation_matrix.json` |
| `facecontract_vectors.json` | Cross-language fixture (16 frames, hex + expected fields), regenerated by the self-test |
| `test_vectors/` | Raw §8 conformance streams, stored base64 (`*.fc14.b64`); restore with `python test_vectors/decode_b64.py` or regenerate byte-exact: `python facecontract_v141.py --vectors`; plus `ue5_golden_vectors.json` — UE5 decoder automation fixture (see `Plugins/GorgonMetaHuman/INTEGRATION_UE5_DEBUG.md`) |

## Quick start

```bash
# 1. Determinism gate: 5 canonical vectors, CRCs must be identical every run
python facecontract_v141.py

# 2. Get the raw .fc14 conformance vectors — either restore the stored
#    base64 copies or regenerate them deterministically (byte-identical)
python test_vectors/decode_b64.py
python facecontract_v141.py --vectors   # equivalent alternative

# 3. Python test suite (43 wire/glue/edge tests + 9 channel guards + 18 bridge tests)
python -m unittest test_facecontract_wire test_gorgon_glue test_gorgon_edge test_retargeting_smoke test_livekit_bridge -v

# 3b. WS bridge (UE5 transport) offline conformance
python gorgon_ws_bridge.py --self-test

# 4. Independent JS conformance (no deps, CRC-32 implemented from scratch)
node verify.js

# 5. Client-side OEF behavior thresholds
node verify_behavior.mjs

# 6. Mutation matrix: does the suite actually kill semantic drift?
#    (~2-3 min, needs node; writes MUTATION_MATRIX.md + mutation_matrix.json)
python mutation_matrix.py
```

Expected canonical CRCs (the determinism gate):
`minimal_idle=0x8E1099E7`, `speech_bs4=0x38966E08`, `hangover_tail=0x7EC8DA2F`,
`extreme_values=0x75CE3EEC`, `bs8_chunk1=0x23A861E5`.

## Wire format in one screen

32-byte little-endian header, then payload, then CRC-32 (IEEE, zlib poly
`0xEDB88320`) over `[0, 32+N)`:

| offset | size | field |
|---|---|---|
| 0 | 4 | magic `"GRG1"` |
| 4 | 1 | version_major = 1 |
| 5 | 1 | version_minor = 4 |
| 6 | 1 | flags — one-hot: `FLAG_IDLE=0x01` / `FLAG_SPEAKING=0x02` (I3) |
| 7 | 1 | bs_count ∈ {1,2,4,8,32,52,72} (I6) |
| 8 | 2 | fps |
| 10 | 2 | chunk_size |
| 12 | 4 | seq — u32, strict +1 per emitted frame (I1) |
| 16 | 4 | dur_us — **advisory only**, floor of dur_ns |
| 20 | 4 | payload_len N — validated **before** CRC (defence-in-depth) |
| 24 | 8 | t_ns — u64, **ground truth for pacing**, strict step (I2/I9) |
| 32 | N | payload, N/4 float32 LE, N = bs_count × chunk_size × 4 |
| 32+N | 4 | crc32 over `[0, 32+N)` |

Key protocol decisions (details in `PROTOCOL.md`):

- **`t_ns` is ground truth.** `dur_us = 133333` is the advisory floor of the
  real step `dur_ns = chunk_size·10⁹/fps = 133333333 ns`; clients MUST pace by
  `t_ns[i+1] − t_ns[i]` (a naive `dur_us·1000` drifts ~9 ms/hour, ~1.5 s/week).
- **CRC residue invariant:** for any valid frame, `crc32(frame_with_crc)` is
  the constant `0x2144DF1C` (LE CRC store) — a free structural check on every
  frame, independent of content.
- **`payload_len` is checked before the CRC** — a corrupted length or a
  truncated frame produces a specific error even with a broken CRC field.
- **Reconnect = new session:** seq restarts at 0 with a fresh `t_ns` epoch;
  the queue is not inherited. Clients fade-in on the first frames.
- **Hold-last tail in HANGOVER:** after `model_done` the last speech payload
  is held; late model chunks are rejected and can never resurrect the tail.

## Integration sketch

```python
from gorgon_state import GorgonConfig
from gorgon_glue import Gorgon

cfg = GorgonConfig()            # fps=30, chunk_size=4, hangover_ms=500, max_queue_depth=8
g = Gorgon(cfg, bs_count=4, idle_gen=my_idle_gen, model_queue=my_queue)

g.on_ws_open(start_t_ns=0)      # per-WebSocket session: seq=0, t_ns epoch
# ... on_vad_start / on_model_chunk / on_vad_end / on_model_done from adapters ...
g.tick(now_us)                  # once per chunk period (≈133.33 ms)
frame = g.take_frame()          # bytes ready for ws.send(), or None
```

`Gorgon` never drops speech (I7/I8), never emits half-chunks, and shifts
`seq`/`t_ns` in exactly one place — `SessionStateMachine.commit()` — which
runs only after a successful `encode()`, so an encode failure cannot create a
sequence gap.

## Invariants (locked)

| ID | Invariant |
|---|---|
| I1 | `seq` strictly +1 within a session |
| I2 / I9 | `t_ns` strict step = `chunk_size·10⁹/fps`, monotone |
| I3 | flags exactly one of IDLE / SPEAKING |
| I4 | CRC-32 valid on every frame; residue `0x2144DF1C` |
| I5 | seq = 0 on every new WebSocket session |
| I6 | bs_count ∈ {1,2,4,8,32,52,72} |
| I7 | no speech chunk dropped while utterance is live |
| I8 | no half-chunks / partial payloads on the wire |


## LiveKit Agent and UE5 transport

The optional LiveKit v0.x bridge is in `livekit_bridge.py`. Install its pinned
integration dependencies with `pip install -r requirements-livekit.txt`. The
TTS adapter taps `SynthesizedAudio.frame` from the concrete LiveKit chunked
stream; it does not infer speech state from the user's microphone VAD. Avatar
speech lifecycle is driven by the agent output-start/output-stopped events,
with EOS delayed until playback has drained.

For a separate UE5 WebSocket transport, run `gorgon_frame_relay.py` through
`GorgonFrameRelay` and configure `GORGON_FACE_WS_URL` and
`GORGON_FACE_WS_TOKEN` in the LiveKit worker. See
`TRANSPORT_ARCHITECTURE.md` for the endpoints, security boundary, and queue
semantics. Without these variables the existing LiveKit DataChannel path is
used.

MetaHuman mapping diagnostics are exposed through
`UMetaHumanRetargetComponent::GetMappingDiagnostic()`. This reports which
morph targets resolve on the assigned mesh; it is not a substitute for
asset-specific visual calibration. Follow `META_HUMAN_VALIDATION.md` before
claiming compatibility with a particular MetaHuman asset or UE version.
