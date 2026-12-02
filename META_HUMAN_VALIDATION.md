# MetaHuman mapping validation gate

Gorgon's 72 FaceContract channels are not a universal MetaHuman rig contract.
The existing table contains ARKit-name direct mappings, selected compositions,
and intentionally deferred/ignored channels. A non-null channel name does not
prove that a particular MetaHuman asset contains the corresponding morph target
or that the deformation is visually correct.

## Required validation

1. Record the exact Unreal Engine version and MetaHuman asset/LOD.
2. In the target project, call `GetMappingDiagnostic()` on the retarget component
   after assigning its target skeletal mesh. Save the returned inventory.
3. For each resolved direct mapping, drive an isolated 0→1→0 channel ramp and
   verify the expected facial region. Check left/right symmetry independently.
4. For composition mappings, test each source channel separately and verify
   that the additive targets do not double-drive an ARKit channel.
5. Record missing targets and deferred Control Rig channels explicitly; do not
   silently substitute a neighboring morph.
6. Run speech, blink, idle, interruption, reconnect, and profile-switch tests
   at the target frame rate and inspect the rendered result.

Acceptance requires an asset-specific mapping report and visual sign-off. The
repository's Python/JS vectors validate protocol and temporal behavior only;
they do not validate MetaHuman deformation.
