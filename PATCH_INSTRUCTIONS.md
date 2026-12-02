# Gorgon LiveKit / UE5 integration patch

## Apply

1. Check out `feature/livekit-bridge-ue5-integration` at base commit `08d2305b20d1785a4c7ea566effd6a3c5678105b`.
2. Make a backup or create a working branch.
3. Extract this archive into the repository root, preserving paths and allowing overwrite.
4. Review `git diff`, then run the checks below.
5. Commit and push from your own machine. No remote repository changes were made by this patch.

## Files

The archive contains 11 repository-relative replacement/addition files. Existing files are replacements; `gorgon_frame_relay.py`, `test_gorgon_frame_relay.py`, `TRANSPORT_ARCHITECTURE.md`, `META_HUMAN_VALIDATION.md`, and `requirements-livekit.txt` are new.

## Verification performed in the patch workspace

- Python compile: PASS.
- Full unittest discovery: 73 tests PASS.
- LiveKit bridge and relay network tests: included in the 73 tests; relay fan-out tested with two clients, binary frames byte-exact, control messages delivered, invalid frames rejected.
- UE5 golden vector verifier: 71/71 checks PASS.
- JavaScript FaceContract verification: 22 frames PASS.
- JavaScript behavior verification: PASS.
- FaceContract Python vectors: PASS.
- Existing Gorgon WebSocket self-test: PASS.

## Explicit limits

- No real LiveKit room / provider credentials were available; SDK stream tapping was aligned to the LiveKit Agents v0.12 API contract but not exercised against a live room.
- No Unreal Engine toolchain or target MetaHuman project/asset was available; C++ compilation and visual deformation are not verified. `GetMappingDiagnostic()` is an inventory tool, not proof of rig compatibility.
- Model queue saturation fails fast rather than silently dropping speech; full upstream async backpressure/pause-resume remains future work.
- Client-originated relay commands are not forwarded upstream.
