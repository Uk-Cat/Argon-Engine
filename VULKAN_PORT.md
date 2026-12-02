# Vulkan compositor port — dependency manifest

Baseline record for the WebRender GL → Vulkan (wgpu) port. Every port change must be
re-verifiable against these exact upstream revisions.

## Upstream baselines

| Component | Repository | Branch | Commit | Date | Versions |
|---|---|---|---|---|---|
| Servo | `servo/servo` | `main` | `b59cc398cd653a501d681751432f9684b445dc15` | 2026-11-18 | — |
| WebRender | `servo/webrender` | `0.70` | `d399b904fdce7bab553fb6514204790155a7fb07` | 2026-10-29 | `webrender` 0.70.1, `webrender_api` 0.70, `wr_malloc_size_of` 0.2.2 |

Local checkouts (outside this repository):

- Servo fork: `C:\Users\Ant\AppData\Local\Temp\opencode\servo-vk`, branch `vulkan-compositor`
- WebRender fork: `C:\Users\Ant\AppData\Local\Temp\opencode\webrender-vk`, branch `0.70`

## Patch mapping

`servo-vk/Cargo.toml` → `[patch.crates-io]`:

| Crate | Path override | Resolved version |
|---|---|---|
| `webrender` | `../webrender-vk/webrender` | 0.70.1 |
| `webrender_api` | `../webrender-vk/webrender_api` | 0.70.0 |
| `wr_malloc_size_of` | `../webrender-vk/wr_malloc_size_of` | 0.2.2 |

Also pulled in as path dependencies of `webrender`: `webrender_build` 0.70.1,
`wr_glyph_rasterizer` 0.70.1, `peek-poke` 0.3.0 (and `peek-poke-derive` 0.3.0).

`wgpu` 30.0.1 is already present in `Cargo.lock` through `vello` 0.11.0, so adding a
high-level `wgpu` dependency to WebRender introduces no new crate versions and no
wgpu-version conflict.

## Toolchain

| Component | Version | Location |
|---|---|---|
| rustc / cargo | 1.99.1 (pinned by `rust-toolchain.toml`) | `C:\Users\Ant\.cargo\bin` |
| LLVM / clang | 22.1.7 (`clang-cl`, `lld-link`) | `C:\Program Files\LLVM\bin` |
| MSVC CRT | 14.50.35710 | `C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools` |
| Python (mach venv) | 3.11.9 | `servo-vk\.venv` |
| GStreamer | 1.22.8 msvc_x86_64 | `servo-vk\target\dependencies\gstreamer\1.0\msvc_x86_64` |

## Build

```powershell
$env:PATH = ($env:PATH -replace '"','')
$env:PATH = "$env:PATH;C:\Program Files\LLVM\bin;C:\Users\Ant\AppData\Local\Programs\Python\Python312\Scripts"
$env:LIBCLANG_PATH = "C:\Program Files\LLVM\bin"
.\mach.bat fetch
.\mach.bat build --profile release
```

Artifact: `target\release\servoshell.exe` (release build of the patched tree, 0 errors).

### Windows environment prerequisites

- The machine's `PATH` contains a stray `"` (`C:\Program Files\GitHub CLI"`). `cmd.exe`
  then fails to resolve executables, which breaks every `shell=True` call in Servo's
  Python tooling (`'cargo' is not recognized…`). Strip the quote per shell as above;
  the persistent environment is left untouched.
- `mach bootstrap-gstreamer` requires UAC elevation, which cannot be granted in a
  non-interactive session. GStreamer was installed instead with administrative MSI
  installs (no elevation needed):

  ```powershell
  msiexec /a gstreamer-1.0-msvc-x86_64-1.22.8.msi TARGETDIR="servo-vk\target\dependencies" /qn
  msiexec /a gstreamer-1.0-devel-msvc-x86_64-1.22.8.msi TARGETDIR="servo-vk\target\dependencies" /qn
  ```

  Sources: `servo/servo-build-deps` release `msvc-deps`.

## GL baseline (P0-1 verification)

Deterministic capture page: `servo-vk/baseline.html` (solid red left half, green box,
black→white horizontal gradient, 48px text).

```powershell
target\release\servoshell.exe -z -x --output=baseline-1024x768.png --window-size=1024x768 `
  file:///C:/Users/Ant/AppData/Local/Temp/opencode/servo-vk/baseline.html
```

Result on this machine:

- Image: 1024×768 PNG, SHA-256
  `CB18923D516AF52230A3C31531CDF7F1260DA389EC10E7FC8CF8E2916D11F690`
- Two consecutive runs produced byte-identical output (deterministic on a fixed
  machine/driver).
- Sampled pixels: `(100,400) = #FF0000`, `(700,300) = #00FF00`, `(10,10) = #020202`,
  `(1010,10) = #FBFBFB`; 365 distinct colors on a 4px grid (gradient + text
  antialiasing present), 47168 of 47360 sampled pixels non-black.

Comparison policy: byte-identical captures are used for same-machine, same-driver
regression checks. Cross-machine or cross-driver comparison uses documented pixel
tolerances, never byte equality. Web-platform-test pass rates are always compared on
the same revision and environment.

## Phase roadmap

| Phase | Scope |
|---|---|
| P0 | Foundations: fork + patch (done), inert `vulkan` feature (done), pref registration (done), capture harness (done), spikes S1–S4 (done) |
| P1 | Backend-neutral `Device` layer in `webrender/src/device/traits.rs` (P1.1 done: neutral ops + GL delegation; P1.2 done: neutral resource types with GL payloads; P1.3 done: resource ops in the trait + no GL access from the renderer; P1.4a done: vertex streams neutral; P1.4b done: uploads neutral; P1.4c done: readback neutral; P1.5 done: `Renderer.device` is `Box<dyn DeviceApi>`; P1.6 approved: interface frozen at revision 1, remaining `FBOId` leaks deferred; P1.7 done: standalone Vulkan smoke test passes on NVIDIA and AMD) |
| P2 | Shader pipeline: GLSL → SPIR-V (P2.1 done: pinned toolchain, 58/58 corpus variants compile, pass `spirv-val` and validate under naga; P2.2 done: representative conversion + recorded special handling; P2.3 done: wgpu accepts the modules and renders with them) |
| P3 | wgpu device implementation in `webrender/src/device/wgpu.rs` (P3.0 done: the SPIR-V origin is decided; P3.1 done: the device, the textures and the render targets work against the neutral interface) |
| P4 | Servo-side Vulkan `RenderingContext` (done: P4.1 the Vulkan backend of the fork is usable from outside the crate; P4.2 Servo selects the backend with a preference and presents the Vulkan frame through the existing GL path; P4.3 in progress: P4.3.1 static coverage, P4.3.2 the partial-update readback, P4.3.3 driven scene updates, scrolling and animation states, P4.3.4 lifecycle) |
| P5 | GL subsystem interop (WebGL/WebXR/GStreamer/egui), CPU `RawData` copy first |
| P6 | Verification, visual-regression harness, rollout |

Upstream tracking issue: <https://github.com/servo/servo/issues/37149>

## Gap tracker

The gaps that are known to be open, with the priority they carry for the port.
Each one names where it is measured or explained. A gap is moved out of this
table only when the cause is gone, not when a comparison is loosened.

| Gap | Priority | Effect | Where |
|---|---|---|---|
| Native GL textures are unavailable to the Vulkan backend | Medium | WebGL canvases are not sampled; a WebGL page renders with a documented placeholder instead of panicking. This is graceful degradation, **not WebGL support** | P4.2, P4.3.4, P5 |
| Video swaps red and blue under the Vulkan compositor | Fixed | the shared colour texture stores RGBA8 while the caller supplies BGRA8; the swizzle decision compared the descriptor to `external` (already BGRA8) and skipped the swap. It now compares the storage format to the expected input format | P4.3.4 |

| Subpixel text antialiasing | Medium | the wgpu backend reports no dual-source blending, so glyph edges are grayscale on Vulkan and subpixel on OpenGL | P4.2, P4.3 (`text`) |
| Sampling and blending round the last bit differently | Low | up to 1 level per channel on images, SVG, transforms, blend modes and gradients; flat fills are bit-exact | P4.3 |
| Filters round up to three levels differently | Low | blur, drop-shadow and colour matrices | P4.3 |

Closed: the sub-rect readback of the Vulkan backend ignored the origin of the
rectangle (High). P4.3.2 fixed it and added the regression test at every corner.

Closed: the window resize panic of the Vulkan composer (High). It was not an
external resource at all: the renderer read the GL storage of a wgpu-owned
texture. P4.3.4 fixed it with a backend-neutral texture kind accessor, and the
driven window session now passes under Vulkan.

Not a gap, but worth tracking: the CPU readback and the GL upload are deliberate
and not optimised (P4.2); and headless servoshell uses software rendering, so
the Vulkan compositor can only be exercised with a window (P4.3).

## P0 progress

### P0-1 — fork, patch, release build, GL baseline (done)

See the sections above for upstream commits, patch mapping, toolchain, build commands
and the GL baseline capture.

### P0-2 — inert `vulkan` feature (done)

Feature plumbing (no behaviour change, no Vulkan device, no Vulkan initialization):

- `webrender/Cargo.toml`: `vulkan = []`
- `webrender/src/renderer/mod.rs`: `GraphicsApi::Vulkan` variant, `#[cfg(feature = "vulkan")]`
- `webrender/src/renderer/init.rs`: warns at renderer creation that the feature is enabled
  while the active graphics API is still OpenGL
- `components/paint/Cargo.toml`: `vulkan = ["webrender/vulkan"]`
- `components/servo/Cargo.toml`: `vulkan = ["paint/vulkan"]`
- `ports/servoshell/Cargo.toml`: `vulkan = ["servo/vulkan"]`

Verification:

```powershell
.\mach.bat build --profile release --features vulkan
target\release\servoshell.exe -z -x --output=baseline-vulkan-feature.png --window-size=1024x768 `
  file:///C:/Users/Ant/AppData/Local/Temp/opencode/servo-vk/baseline.html
```

- Build with `--features vulkan` succeeds (4m24s incremental).
- Runtime log: `WARN webrender::renderer::init] The `vulkan` feature is enabled, but no
  Vulkan device is implemented yet: the active graphics API is still OpenGL.`
- Capture SHA-256 `CB18923D516AF52230A3C31531CDF7F1260DA389EC10E7FC8CF8E2916D11F690` —
  byte-identical to the P0-1 GL baseline, proving the feature changes nothing.

### P0-3 — compositor preferences and config UI exposure (done)

New preferences in `components/config/prefs.rs` (this Servo revision uses a
`Preferences` struct plus the `ServoPreferences` derive, not `define_preferences!`;
pref keys are Rust identifiers and the derive registers them automatically):

| Pref | Type | Default |
|---|---|---|
| `dom_vulkan_compositor_enabled` | bool | `false` |
| `dom_vulkan_compositor_backend` | String | `""` (wgpu default backends) |

Explicit UI exposure: `dom_vulkan_compositor_enabled` is listed in
`ports/servoshell/prefs.rs` `EXPERIMENTAL_PREFS`, so it is reachable from the
`servo:preferences` page and from the servoshell toolbar “☢ experimental preferences”
toggle.

Upstream bug fixed in this fork — `resources/resource_protocol/config.html`: the search
filter callback never returned a value, so `Array.prototype.filter` discarded every
match and any non-empty search showed an empty table. It now returns the match result,
which is what makes the new prefs reachable in the advanced config UI.

Verification (Servo WebDriver server, `--webdriver=7000`):

- `navigator.servo.preferenceList()` contains
  `dom_vulkan_compositor_enabled` and `dom_vulkan_compositor_backend`; the pref list
  holds 181 entries.
- `preferenceType` → `bool` / `String`; `getPreference` → `false` / `""`;
  `defaultPreferenceValue` → `false`.
- `setBoolPreference('dom_vulkan_compositor_enabled', true)` → reads back `true`.
- The real `servo:config` page filtered to “vulkan” lists both prefs with editable
  controls (string editor / boolean toggle); screenshot:
  `target/release/prefs-ui-servo-config.png`.
- CLI: `--pref=dom_vulkan_compositor_enabled=true` starts cleanly and keeps the GL
  baseline capture byte-identical (`CB18923D…`); an unknown pref still panics with
  `Unknown preference: "doesnotexist"`, confirming the registration path is live.

The preference is inert until the Vulkan backend exists (Phase P3/P4).

### P0-5 — capture/compare harness with explicit tolerances (done)

Policy (per the port constraints):

- Same machine and driver: repeated captures of the same page must be **byte-identical**
  (strict profile); any difference is a regression.
- Cross-machine / cross-driver: compare with **documented tolerances**, never byte
  equality. The comparison has two gates: (1) at most `max_diff_fraction` of pixels may
  differ by more than `max_channel_delta` in any channel, and (2) the mean absolute
  channel delta must stay under `max_mean_delta`. `max_channel_delta` is a per-pixel
  tolerance, not a hard cap, so a few antialiased edge pixels differing by 255 do not
  fail a cross-driver comparison. Profiles: `cross-driver` (tolerance 3, fraction 0.2 %,
  mean 0.5) and `cross-machine` (6, 1 %, 1.5); `strict` (0, 0, 0) reduces to exact pixel
  equality, which is what same-machine comparisons use.
- Web-platform-test pass rates are only ever compared on the same revision and the same
  environment.

Tool: `tools/capture_compare.py` (run with the mach venv Python; needs Pillow, which is
already installed there).

```powershell
$py = .\.venv\Scripts\python.exe
& $py tools\capture_compare.py capture --page baseline.html --size 1024x768 `
    --output target\release\capture.png --repeat 3 --require-deterministic `
    --servoshell target\release\servoshell.exe
& $py tools\capture_compare.py compare --reference target\release\baseline-1024x768.png `
    --candidate target\release\capture.png --profile strict
```

The capture command also forwards `--pref name=value` and `--servoshell-arg …`, and
`compare` reports byte equality, max channel delta, mean absolute delta, differing pixel
fraction, bounding box, and a pass/fail verdict (exit code 1 on failure).

Validated:

- 3 repeated captures → `deterministic: true`, SHA-256 `CB18923D…` (matches P0-1).
- Identical images → `strict` passes; a 10-pixel +2 perturbation → `strict` fails,
  `cross-machine` passes (as intended).
- Single-pixel 255-delta outlier → `strict` fails, `cross-driver` passes with
  `diff_fraction 1.27e-06` (this is the case the hard-cap design got wrong: an
  antialiased edge pixel would have failed every tolerant profile).
- Capture with `--pref dom_vulkan_compositor_enabled=true` → same SHA-256.

### P0-6 — spikes S1–S4 (done)

**S1 — GLSL → SPIR-V.** Current pipeline: `webrender/build.rs:316-356` scans
`res/*.glsl` and generates `OUT_DIR/shaders.rs` with `UNOPTIMIZED_SHADERS` (raw source
plus `#include`-expanded digest) and `OPTIMIZED_SHADERS` (variants optimized by
`glslopt`, which is a C++ build dependency). `webrender_build/src/shader.rs:65-101`
expands `#include`, `:161-224` prepends `#version 150` / `300 es` / `100` and the
feature defines, `:227-238` appends the expanded main body. Runtime lookups:
`webrender/src/device/gl.rs:777-784`.

Blockers for a Vulkan/Vulkan-GLSL pipeline: loose uniforms (`res/shared.glsl:67`
`uTransform`, loose `sampler2D` declarations) which naga requires as
`layout(binding=N)` blocks; `sampler2DRect` / `samplerExternalOES`
(`res/shared.glsl:216-226`); the `layout(blend_support_all_equations)` qualifier
(`res/shared.glsl:87-89`); and `#version 150/300 es/100` versus naga's 440/450/460 core
frontend.

Decision: use **naga 30** (`glsl-in` + `spv-out`, already in the local registry and in
`Cargo.lock` through vello) at build time, emit SPIR-V words, and feed
`ShaderSource::SpirV` / raw words to the Vulkan backend. This requires rewriting the
shaders to `#version 450 core` with explicit `layout(binding=…)` blocks or push
constants, removing the external-image types, and dropping the advanced-blend shader
variant. `shaderc`, `glsl-to-spirv` and `spirv-tools` are C++ and absent from the local
cache; `naga_oil` is composition-only.

Dual-source outputs are supported end to end by naga:
`layout(location=0, index=0/1)` → `Binding::Location { blend_src }` →
`Capabilities::DUAL_SOURCE_BLENDING` in the SPIR-V backend.

**S2 — blending.** wgpu 30's `BlendState` expresses every simple WebRender mode
(`Alpha`, `PremultipliedAlpha`, `PremultipliedDestOut`, `Screen`, `Exclusion`,
`PlusLighter`) and both dual-source modes (`SubpixelDualSource`, `MultiplyDualSource`)
through `Features::DUAL_SOURCE_BLENDING`, restricted to a single color target. The
GL mapping to mirror is `webrender/src/device/gl.rs:4016-4084`; advanced blend is
`gl.rs:4110-4140`.

`BlendMode::Advanced(MixBlendMode)` has no wgpu 30 equivalent (Vulkan's
`VK_EXT_blend_operation_advanced` exists in the `ash` bindings but wgpu exposes
nothing). Decision: rely on the existing shader fallback — `from_mix_blend_mode` already
prefers `Screen`/`Exclusion`/`PlusLighter`/`MultiplyDualSource`
(`webrender/src/renderer/mod.rs:652-681`) and the remainder use `brush_mix_blend` with
backdrop readback (`webrender/src/picture_composite_mode.rs:461-466`,
`res/brush_mix_blend.glsl`). Also gate every blended format on
`TextureFormatFeatureFlags::BLENDABLE` and every filtered one on `FILTERABLE`; note wgpu
30 has `MULTI_DRAW_INDIRECT_COUNT` but no plain multi-draw-indirect.

**S3 — egui UI.** Servo pins `egui`/`egui-winit`/`egui_glow` 0.34.3 (`Cargo.toml:82-84`)
and renders the UI with `EguiGlow` (`ports/servoshell/desktop/gui.rs:37`), painting into
the surfman GL context (`gui.rs:742-751`: `make_current`, `prepare_for_rendering`,
`context.paint(window)`, `present`) and blitting the page texture through a
`PaintCallback` that calls `render_to_parent(painter.gl(), rect)` (`gui.rs:699-710`).
The page itself renders to an offscreen FBO
(`components/shared/paint/rendering_context.rs:745-828`); egui draws to the window
framebuffer and `glBlitFramebuffer` composites the two.

Version matrix (crates.io index): `egui-wgpu 0.34.3` requires **wgpu ^29.0.1**;
`egui-wgpu 0.36.x` and `0.37.0` require **wgpu ^30.0** and `winit ^0.30.13` (Servo is on
winit 0.30.13). So the wgpu-30 port cannot use egui-wgpu 0.34.3 — the whole egui family
(egui, egui-winit, emath, epaint) must move to ≥ 0.36. Decision: when the Vulkan window
path lands, bump egui to 0.37.0 and swap `egui_glow` for `egui-wgpu` 0.37 sharing the
WebRender wgpu device/queue; the page composition becomes a wgpu render pass (egui
`PaintCallback` with wgpu types) instead of the glow blit. `egui_wgpu::Renderer` only
borrows `&Device`/`&Queue` and records into a caller-supplied `RenderPass`, so it can
target an offscreen texture as well as the swapchain. Until then, keep egui on GL and
composite the Vulkan page texture back.

**S4 — GL + Vulkan coexistence on Windows.** Servo builds the GL context directly from
the winit window handles (`ports/servoshell/desktop/headed_window.rs:165-172`) via surfman
(`components/shared/paint/rendering_context.rs:460-473`:
`Connection::from_display_handle` → `create_adapter` → `SurfmanRenderingContext::new` →
`create_native_widget_from_window_handle` → `SurfaceType::Widget` → `bind_surface` →
`make_current`). Both `gleam` and `glow` GL handles are retained
(`rendering_context.rs:573-579`).

Correction to the earlier note: the Windows build does **not** use WGL. `ports/servoshell`
enables `servo/no-wgl` (`ports/servoshell/Cargo.toml:163-164`), which selects
`surfman/sm-angle-default` (`components/servo/Cargo.toml:78`) — i.e. **ANGLE (EGL/GLES
over D3D11)**, and `GLApi::GLES` (`surfman-0.14.0/src/angle/connection.rs:62-63`). WGL is
only surfman's default when the ANGLE features are off. So the target combination on
Windows is **D3D11-via-ANGLE + Vulkan on the same HWND and adapter**, not WGL + Vulkan.
surfman can attach to an existing HWND in both backends
(`wgl/connection.rs:117-130`, `angle/connection.rs:147-157`).

wgpu 30 can create a surface from any `HasWindowHandle` (`Instance::create_surface`,
`api/instance.rs:184-273`); the Vulkan Win32 path needs only `HWND` + `HINSTANCE`
(`wgpu-hal/src/vulkan/instance.rs:486-520`, `:912-918`) and performs no cross-API check.
winit 0.30.13, surfman 0.14 and wgpu 30 all use raw-window-handle 0.6.2, so the same
handle can feed both.

Conclusion: one HWND can host both an ANGLE/EGL context and a Vulkan swapchain, but only
one may present at a time — the GL context is thread-affine (`make_current`), and two
independent presenters cause flicker/undefined ordering. Adopted rule: during P5 GL stays
the sole presenter, the wgpu device renders the page to an offscreen texture and that is
composited into the GL parent context (CPU readback first, shared texture later); P6 flips
to Vulkan-present plus egui-wgpu, moving GL-only subsystems (WebGL/WebXR/GStreamer) onto
offscreen contexts or interop. With ANGLE there is no automatic GL↔Vulkan texture sharing;
interop would need `VK_KHR_external_memory_win32`/DXGI shared handles or a copy.

## P1 progress

### P1.1 — backend-neutral trait scaffold (done)

New file `webrender/src/device/traits.rs` defines `DeviceApi`, implemented by the
existing GL `Device` by delegation. No call site changes, so behaviour is unchanged.

The 133 methods of `impl Device` (`webrender/src/device/gl.rs:1544`) are classified
into three groups, documented at the top of the file:

1. **Neutral, object safe** — frame lifecycle, capability queries, render-target
   state, blend state, and draw submission. This is the `DeviceApi` trait
   (55 operations); it takes no backend-owned resource handle.
2. **Resource bearing** — texture/program/VAO/FBO/PBO creation, uploads, blits and
   readback. These take or return `Texture`, `Program`, `VAO`, `PBO`, whose GL handle
   fields must be split into backend-neutral definitions (P1.2).
3. **Generic** — `create_vbo<T>`, `bind_texture<S>`, `update_vao_instances<V: Clone>`,
   `upload_texture_immediate<T: Texel>`, `reuse_render_target<T: Texel>`. These either
   become byte-slice operations over `VBOId`/`IBOId` handles or move into a
   monomorphized command buffer (P1.3).

Note: upstream `servo/webrender` (`main`, checked 2026-11-19) still has only
`device/{gl,mod,query_gl}.rs` — there is no upstream trait to copy, so this design is
ours; tracking issue servo/servo#37149 is about the higher-level `Renderer`/`RenderApi`
abstraction, not the device layer.

Verification:

- `cargo check -p webrender` in `webrender-vk` passes (no warnings after the temporary
  `#[allow(dead_code)]` on the not-yet-used trait).
- Full `.\mach.bat build --profile release` in `servo-vk` succeeds (5m50s).
- Baseline capture still SHA-256 `CB18923D…`, deterministic over two runs, strict
  comparison passes.

### P1.2 — backend-neutral resource types (done)

New file `webrender/src/device/resources.rs`. `Texture`, `Program`, `TextureFlags`,
`FBOId`, `RBOId`, `VBOId` and `IBOId` now live there; the GL payload structs
`GLTexture` (`id`, `target`, `active_swizzle`, `fbo`, `fbo_with_depth`) and `GLProgram`
(`id`, `u_transform`, `u_texture_size`) live in `gl.rs` and are `pub(crate)`.

Shape of the split: a `Texture` no longer *is* an OpenGL texture, it *has* OpenGL
storage (`texture.gl`), next to backend-neutral metadata (`format`, `size`, `filter`,
`flags`, `last_frame_used`) that every backend shares. The public API is unchanged
(`get_dimensions`, `get_format`, `get_filter`, `supports_depth`, `is_render_target`,
`used_in_frame`, `used_recently`, `flags`, `flags_mut`, `size_in_bytes`) and mentions no
GL type; `get_target` and the `replay`-only `into_external` stay in `gl.rs` because they
translate GL enums. Handle newtypes are opaque `u32` IDs. `VAO`, `CustomVAO`, `PBO` and
the depth-target pool remain GL-internal on purpose: Vulkan has no VAO and no PBO, so
they must not appear in the neutral contract.

Also fixed in `tools/capture_compare.py`: the tolerant profiles previously gated on a
hard per-pixel maximum, which made `cross-driver`/`cross-machine` fail on a single
antialiased edge pixel. See the P0-5 note above for the two-gate policy that replaced it.

Verification:

- `cargo check -p webrender` in `webrender-vk` passes, including `--features
  vulkan`, `--features capture` and `--features replay`.
- `.\mach.bat build --profile release` in `servo-vk` succeeds (5m03s).
- Baseline capture is byte-identical to P0-1 (`CB18923D…`), deterministic over two runs,
  `strict` comparison passes.

### P1.3 - resource operations in the trait, GL access removed from the renderer (done)

`DeviceApi` now covers the resource-bearing operations WebRender actually needs, all in
neutral terms:

- `TextureDescriptor` (`target`, `format`, `size`, `filter`, `render_target`) and
  `ProgramDescriptor` (`base_filename`, `features`) join `device/resources.rs`; GL
  `create_texture`/`create_program` keep their positional signatures and the trait
  adapts the descriptor, so call sites can migrate one at a time.
- Textures: `create_texture`, `delete_texture`, `bind_texture`, `bind_external_texture`,
  `delete_external_texture` (replay-only, as in the GL device), `upload_texture_immediate`
  (`&[u8]`, no longer `T: Texel`), `copy_texture_sub_region`, `invalidate_render_target`,
  `reuse_render_target` (no longer generic - the `T` was unused).
- Draw/read targets: `bind_draw_target`, `bind_read_target_impl`, `reset_read_target`,
  `attach_read_texture`, `attach_read_texture_external`, `create_fbo`, `delete_fbo`,
  `blit_render_target`, `blit_render_target_invert_y`, `clear_target`.
- Programs: `create_program`, `create_program_linked`, `link_program`, `bind_program`,
  `delete_program`, `bind_samplers` (takes neutral `TextureSlot`s, replacing the
  `S: Into<TextureSlot>` generic), `set_uniforms`, `set_shader_texture_size`.
- Readback/memory: `read_pixels`, `read_pixels_into`, `report_memory`.
- Backend identity: `BackendKind`, `ShaderLanguage` (`Glsl`/`Gles`/`Spirv`), `DeviceError`,
  plus `api_version`, `renderer_name`, `get_last_error`, `blend_barrier`,
  `start_tiling`/`end_tiling` (neutral flags instead of the QCOM bitmask) and
  `create_gpu_profiler`.

`ExternalTexture` moved out of `gl.rs` into `resources.rs`: its fields are now
`ExternalTextureId` (= `u32`), `ImageBufferKind`, `TexelRect` and `ImageRendering`;
`gl.rs` converts the kind with `get_gl_target` at bind time. `CapturedExternalImageData`
in the replay path uses `ExternalTextureId` instead of `gl::GLuint`.

Boundary enforcement: `Device::gl()` and `Device::rc_gl()` are gone. The renderer no
longer names `gleam::gl`, `GlType::*`, `gl::GLuint` or `gl::COLOR_BUFFER_BIT0_QCOM`;
`shade.rs` probes `device.shader_language()` (and threads `ShaderLanguage` instead of
`GlType` through `Shaders`/`CompositorShaders`), `screen_capture.rs` derives its ANGLE row
order from the same accessor, and `init.rs` asks the device for its `GpuProfiler` and its
shader language. The only remaining `gleam` mention in the renderer is the
`Rc<dyn gl::Gl>` context handle that `renderer::init` receives to construct the GL device,
which is the backend entry point rather than a device query.

Deliberately still open (P1.6, after `Renderer.device` became a trait object in
P1.5): the `TextureUploader`/`UploadPBOPool` staging path and the `PBO` readback path in
`screen_capture.rs`. Both need neutral streaming/readback contracts (byte ranges and
strides, not GL buffer objects); switching the field first would force GL-shaped APIs back
into the trait. The vertex-stream half of this list was closed in P1.4a, below.

Verification:

- `cargo check -p webrender` in `webrender-vk` passes with default features, with
  `--features "capture replay"` and with `--features vulkan`; no warnings.
- `.\mach.bat build --profile release` in `servo-vk` succeeds (4m22s).
- Capture `target/release/p13b-capture.png` is byte-identical to P0-1
  (`CB18923D…`, 243271 bytes), deterministic over three runs, `strict` comparison passes
  (delta 0, 0 pixels over threshold).

Closed in P1.4b/P1.4c/P1.5: `TextureUploader`/`UploadPBOPool` are now
`TextureUploadSet`/`UploadBufferPool`, the PBO readback path is now the token-based
readback, and `Renderer.device` is a `Box<dyn DeviceApi>`. The list below is what
remains. P1.6 then removed the last framebuffer-handle items. The original text read:
readback path, then `Renderer.device` switches to the abstraction (`&mut dyn DeviceApi` or
a generic parameter, decided on architecture rather than diff size).

### P1.4a — review decisions and neutral vertex streams (done)

Decisions taken on the P1.3 review points:

1. **`DeviceError` stays two-valued on purpose.** It is the reduced result of the device's
   post-draw error check (what the renderer reacts to), not a general failure channel.
   Shader failures are reported through `ShaderError` from
   `create_program`/`link_program`; format and descriptor validity are programmer
   preconditions (`assert`/`debug_assert`); device loss is not modelled yet and is handled
   at the platform layer until P6. Recorded as a limitation at the enum and repeated here.
2. **`ExternalTextureId` is now an opaque newtype** (`from_raw`/`raw`). The value still
   originates outside WebRender, so the platform layer supplies it, but a handle produced
   by one resource system can no longer be silently consumed as another. Conversions are
   confined to `renderer/external_image.rs` and the replay path.
3. **`TextureDescriptor.target` became `kind`** and is documented as the caller's
   coordinate/sampling model (`ImageBufferKind`: normalized vs texel space, opaque external
   buffer) rather than a GL target. `render_target` is documented as usage, not as an
   attachment mechanism; the GL backend keeps creating FBOs eagerly, a Vulkan backend may
   defer to first use. `filter` is sampling intent, applied by the backend when it creates
   its sampler/view.
4. **`bind_read_target_impl` became `bind_read_target_at`**, with a doc comment stating
   that it binds an explicit framebuffer handle at a device-space offset for callers that
   own a render target (screen capture, composite readback) instead of a `ReadTarget`.
5. **Program lifecycle is documented as a translation, not a GL requirement.**
   `create_program` = reserve identity / start compilation; `create_program_linked` =
   produce a drawable pipeline for a given vertex layout; `link_program` = complete the
   second phase. The Vulkan backend is expected to map `create_program` to pipeline-cache
   lookup and `create_program_linked` to pipeline creation; callers only see the two-phase
   shape they already use.

Vertex streams are now neutral. `VertexArray` (in `resources.rs`) is an opaque handle whose
`GLVertexArray` payload (`gl.rs`) owns the VAO id and its three buffer objects. The trait
takes bytes and a semantic descriptor:

- `create_vertex_array(&VertexDescriptor, instance_divisor, VertexIndexKind)`,
  `create_vertex_array_with_shared_geometry(&VertexDescriptor, &VertexArray)`,
  `delete_vertex_array`, `bind_vertex_array`.
- `update_vertex_positions(&VertexArray, &[u8], VertexUsageHint)`,
  `update_vertex_indices(&VertexArray, &[u8], VertexUsageHint)`,
  `update_vertex_instances(&VertexArray, &[u8], VertexUsageHint, Option<NonZeroUsize>)`.
- Draws no longer name an index encoding: `draw_indexed_triangles`,
  `draw_indexed_triangles_instanced`; `draw_triangles_u16`/`_u32` are gone. The array
  fixes `U16`/`U32` at creation and the GL device tracks the element type of the bound
  array.

Because the layout lives in the handle, the renderer never states a stride: instance data
is validated as a whole number of `instance_stride`-sized records. `repeat = Some(n)`
keeps the existing "store each instance n times" trick used for non-instanced quads out of
the caller. `VertexUsageHint` is unchanged (static/dynamic/one-time) since it is a
lifetime hint, not an API detail.

Renderer side: `renderer/vertex.rs` gained `as_bytes<T>(&[T]) -> &[u8]` (documented POD
view) and passes byte slices; `renderer/debug.rs` selects `VertexIndexKind::U32` for its
`u32` index buffers. `VAO`/`VBO<T>`/`Stream`/`CustomVAO` no longer appear in the renderer;
they remain `pub` in `gl.rs` only for the unused `create_custom_vao`/`create_vbo` helpers.

Verification:

- `cargo check -p webrender` passes with default, `capture replay` and `vulkan` features;
  no warnings.
- `.\mach.bat build --profile release` in `servo-vk` succeeds (4m26s).
- Capture `target/release/p14b-capture.png` is byte-identical to P0-1 (`CB18923D…`,
  243271 bytes), deterministic over three runs, `strict` comparison passes (delta 0).

### P1.4b — upload contract (implemented)

Status: implemented and verified. The renderer no longer names a PBO, a mapping, a
staging buffer id or an upload usage hint.

The renderer never sees a PBO, a mapping or a buffer id. The device owns the staging
memory; the renderer drives uploads through a per-frame set.

Types (all in `device/resources.rs`, opaque handles with GL payloads in `gl.rs`):

- `UploadBufferPool` — the device's pool of staging buffers. Created by the device
  (`create_upload_buffer_pool(default_size)`), owned by the renderer for the lifetime of
  the device, and recycled/fenced by the device at frame boundaries
  (`recycle_upload_buffer_pool`, `fence_upload_buffer_pool`). Memory pressure and
  reporting go through `trim_upload_buffer_pool` and `report_upload_buffer_pool_memory`.
- `TextureUploadSet<'a>` — one batch of uploads. Obtained with
  `begin_upload_set(&'a mut UploadBufferPool)`. It borrows the pool for the duration of
  the batch, so a staging region cannot outlive the set.
- `TextureStaging<'a>` — a writable staging region obtained from
  `stage_texture_data(set, format, size)`. Exposes `stride()` (bytes per row) and
  `bytes()` (`&mut [MaybeUninit<u8>]`). It is handed back to the device by
  `upload_staged_texture_data`.

Operations:

- `upload_texture_data(set, texture, rect, stride, format_override, data: &[u8]) -> usize`
  — direct upload. `data` holds tightly packed rows unless `stride` says otherwise;
  `stride` is in bytes. Returns the number of bytes uploaded.
- `stage_texture_data(set, format, size) -> Option<TextureStaging<'a>>` — reserves a
  staging region of the given format and size and returns it for writing. May return
  `None` when the backend cannot provide staging memory right now (for the GL backend:
  the PBO pool could not allocate); the caller then falls back to a CPU buffer, exactly
  as today. This is *not* an error: staging exhaustion is a recoverable condition.
- `upload_staged_texture_data(set, texture, rect, format_override, staging) -> usize` —
  submits a staged region to the texture.
- `flush_texture_uploads(set)` — the ordering boundary.

Rules:

- `upload()` may be called after `stage()` in the same set; the set mixes direct and
  staged uploads, and `flush()` submits both.
- `flush()` makes every staged and direct upload in the set visible to subsequent draw
  commands. Callers must not draw with the affected texture between staging and
  flushing.
- `stage()` may return `None` for temporary staging exhaustion; it is never a permanent
  failure.
- A `TextureStaging` cannot outlive its `TextureUploadSet`: the staging borrows the
  set's pool, and the set cannot be flushed or dropped while a staging region is alive.
- Dropping a set without flushing it is a programming error (asserted), as today.

`UploadMethod` is neutralised to `Immediate`/`Staged`: the renderer asks "are uploads
staged in device memory or written directly?" and never sees a usage hint or a PBO.

What was implemented:

- `resources.rs`: `UploadMethod`, `VertexUsageHint`, `UploadBufferPool`,
  `TextureUploadSet<'a>`, `TextureStaging<'a>` (with `stride()` and `bytes()`).
  `UploadMethod`/`VertexUsageHint` moved here from `gl.rs`; the GL mapping of the usage
  hint stayed in the backend.
- `gl.rs`: `GLUploadBufferPool` (the former `UploadPBOPool`), `GLTextureUploadSet` (the
  former `TextureUploader`) and `GLTextureStaging` (the former `UploadStagingBuffer`) are
  backend payloads. The neutral device API is `create_upload_buffer_pool`,
  `recycle_upload_buffer_pool`, `fence_upload_buffer_pool`, `trim_upload_buffer_pool`,
  `report_upload_buffer_pool_memory`, `destroy_upload_buffer_pool`, `begin_upload_set`,
  `upload_texture_data`, `stage_texture_data`, `upload_staged_texture_data`,
  `flush_texture_uploads`.
- Renderer: `renderer/upload.rs`, `renderer/vertex.rs`, `renderer/mod.rs` and
  `renderer/init.rs` use the neutral API; the `upload_pbo_default_size` option is now
  `upload_staging_default_size` and the `required_pbo_stride` query is now
  `required_upload_stride`.
- `components/paint/painter.rs` (Servo side) uses `UploadMethod::Staged`.

Behaviour notes:

- The GL backend keeps the PBO batching exactly as before: the pool still recycles
  buffers across frames and still fences them at frame end. `begin_upload_set` performs
  the pool's begin-of-frame recycling, as `upload_texture` used to.
- Uploads take byte slices. The vertex-data path pads its rows by reserving capacity
  rather than by pushing elements, so it passes a byte view over the reserved region
  (documented at the call site) - the same bytes the GL path used to upload.
- `stage_texture_data` returns `None` where the old code returned `Err`, and the batched
  upload path falls back to a CPU buffer exactly as before.

Verification: `cargo check -p webrender` clean (default, `capture replay`, `vulkan`);
release build 4m24s; capture byte-identical to P0-1 (`CB18923D...`, 243271 bytes),
deterministic over three runs, `strict` comparison passes.

### P1.4c — readback contract (implemented)

Status: implemented and verified. The renderer no longer names a PBO, a mapping or a
stride it computed itself.

Two distinct semantics, neither of which may mention a PBO, a mapping or a fence.

**Synchronous (blocking) readback** — composite readback and texture-cache readback,
where the frame logically depends on the result:

- `read_pixels(descriptor) -> Vec<u8>` — dense rows in the descriptor's format.
- `read_pixels_into(rect, format, &mut [u8])` — caller-allocated form. May stall until
  the GPU has caught up and may flush internally. On return the bytes are the contents
  of the bound read target for `rect` at the point of the call.

**Asynchronous (deferred) readback** — screenshots and profiler captures, polled across
frames:

- `create_readback_buffer(&ReadbackDescriptor) -> ReadbackBuffer`. The descriptor
  carries the maximum rectangle and format. The backend computes any row padding; the
  caller never computes a stride.
- `begin_readback(target: ReadTarget, rect, format, &ReadbackBuffer) -> ReadbackToken` —
  records a copy of the target contents at this point in the frame. The token is the
  identity of that submission; the buffer is only the storage.
- `try_readback(token: ReadbackToken) -> Option<Readback>` — non-blocking; `None` means
  "not yet available". `Readback { bytes: &[u8], stride: usize, format }` borrows the
  readback storage; dropping it releases the borrow.
- `delete_readback_buffer(ReadbackBuffer)`.

Ordering guarantee: the readback captures the specified target contents at the point
`begin_readback` is called, including commands submitted earlier in the same device
command stream. Later commands do not affect that readback.

Ownership and lifetime:

- A buffer cannot be used for another readback while its previous operation is pending.
- A buffer cannot be deleted while a readback is pending.
- A completed readback releases the buffer for reuse.
- Dropping a completed `Readback` releases its borrowed mapping.
- Dropping a token does not silently cancel GPU work; the work completes and the buffer
  becomes reusable once it does.
- `Readback` borrows the readback storage, not the device, so the caller may issue other
  GPU commands while it processes the bytes.

What was implemented:

- `resources.rs`: `ReadbackDescriptor`, `ReadbackTarget` (default framebuffer or a
  renderer texture), `ReadbackBuffer`, `ReadbackToken` and `Readback`. The token owns the
  storage the result is copied into, so `Readback` borrows the token rather than the
  device and the caller may keep issuing commands while it processes the bytes.
- `gl.rs`: the device owns the readback allocations (`readback_buffers`) and the
  submissions that are in flight (`pending_readbacks`). `begin_readback` records the copy,
  `try_readback` collects it, `delete_readback_buffer` frees the storage. A buffer that
  still has a pending readback cannot be reused or deleted. Dropping a token marks the
  submission as abandoned: the queued work is not cancelled, but the buffer is released
  once the driver has executed it in order.
- The GL backend keeps its fast path: a read from a texture is widened to the width the
  driver prefers (clamped to the texture), and the padding is invisible to the caller
  because the backend reports the stride it used.
- `screen_capture.rs`: the screenshot path uses `create_readback_buffer`,
  `begin_readback` and `try_readback`. A readback that is not ready is kept and retried
  instead of being dropped.
- The old PBO readback entry points (`read_pixels_into_pbo`, `map_pbo_for_readback`) and
  the `BoundPBO` mapping guard were removed from the GL device.

Verification: `cargo check -p webrender` clean (default, `capture replay`, `vulkan`);
release build 4m17s; capture byte-identical to P0-1 (`CB18923D...`, 243271 bytes),
deterministic over three runs, `strict` comparison passes.

Stride and length guarantees:

- `stride` is measured in bytes.
- `stride` is at least the minimum row size for the requested format and width.
- `bytes.len()` covers `stride * height` (the padded region). Padding bytes are
  unspecified and callers must not interpret them as pixels.
- Callers use the reported stride; they never compute one themselves. `required_pbo_stride`
  leaves the trait.

Preconditions and failure policy:

- `begin_readback` cannot fail: descriptor validity and buffer state are preconditions.
  Violating them is a programming error, not a recoverable asynchronous failure.
- `try_readback` returning `None` means "not ready". A backend may return `None`
  spuriously; callers already tolerate that (the screenshot path retries each frame and
  has its own timeout).
- Permanent `None` is possible only on device loss, which is deferred to P6. The design
  reserves an error/status path for it (the token will gain a terminal state) so that
  callers will not have to poll forever once device loss is modelled.

### P1.5 - the renderer talks to a trait object (implemented)

Status: implemented and verified. `Renderer.device` is now `Box<dyn DeviceApi>`, so the
renderer can only reach the neutral surface; a second backend can be selected at runtime.

What changed:

- `Renderer.device` is a `Box<dyn DeviceApi>`. The renderer creates the GL device in
  `renderer/init.rs` and hands it over as the trait object.
- Every renderer-side helper takes `&mut dyn DeviceApi`: the renderer modules, the
  texture cache, the resource cache, the compositor traits (`Compositor`,
  `MappableCompositor`, `CompositeSurface`) and the software compositor.
- The renderer now uses the descriptor-based calls that the trait already offered:
  `create_texture(&TextureDescriptor)`, `create_program(&ProgramDescriptor)` and
  `create_program_linked(&ProgramDescriptor, &VertexDescriptor)`.
- `bind_shader_samplers` became part of the trait. The GL method was generic over the
  sampler type, which a trait object cannot be, so the neutral signature takes the
  texture slot and the renderer converts its sampler enums.
- The texture counters (`textures_created`, `textures_deleted`) are queried through the
  trait instead of being read off the device struct.

The architectural test now holds: the renderer mentions textures, vertex arrays, upload
sets and readback buffers, and never a PBO, a GL mapping, a GL buffer id or a GL enum.
The only backend-shaped leftovers are the framebuffer handles (`FBOId`) used by
`ReadTarget`/`DrawTarget` and the native compositor operations, which are listed for
P1.6.

Verification: `cargo check -p webrender` clean (default, `capture replay`, `vulkan`);
release build 4m16s; capture byte-identical to P0-1 (`CB18923D...`, 243271 bytes),
deterministic over three runs, `strict` comparison passes.

### P1.6 - opaque render targets, native compositor split, GL-semantics audit (implemented; interface frozen)

Status: implemented and verified. The neutral device contract is frozen after this phase.

#### P1.6a - read and draw targets are opaque handles

- `RenderTargetId` (`resources.rs`) is an opaque, device-assigned identity. `Texture`
  carries `render_target: Option<RenderTargetId>` and `has_depth: bool`, exposed through
  `render_target_id()`, `supports_depth()` and `is_render_target()`.
- `DrawTarget::{Default, Texture, NativeSurface}` and
  `ReadTarget::{Default, Texture, NativeSurface}` carry that handle plus the semantic
  geometry of the draw (`dimensions`, `rect`, `offset`, `with_depth`,
  `surface_origin_is_top_left`). No framebuffer, image view or other backend object
  crosses the boundary.
- Deliberate deviation from the literal `RenderTarget { id }` shape: the enum must be
  `Copy` and returned by value (for example `bind_debug_overlay -> Option<DrawTarget>`),
  while `Texture` is neither `Copy` nor cheaply borrowable next to the `&mut self` call
  sites. The handle is the identity; the surrounding fields describe the operation. One
  identity covers both read and draw because the resource is the same GPU object.
- The handle is Vulkan-friendly: `with_depth` is a property of the draw, not of an
  attachment arrangement. The GL backend maps the handle to a pair of framebuffers;
  a Vulkan backend maps it to an image view and selects the render pass (including a
  resolve attachment) from the same information.
- `ExternalRenderTargetId` identifies a surface owned by the platform compositor. It is
  `#[repr(transparent)]` and crosses the FFI boundary in `NativeSurfaceInfo`, whose
  `fbo_id: u32` became `target: ExternalRenderTargetId`.
- Removed from `DeviceApi`: `create_fbo`, `delete_fbo`, `bind_read_target_at`,
  `attach_read_texture`, `attach_read_texture_external`. Reading pixels back is now a
  device operation on a texture: `read_texture_pixels(&Texture, rect, format, &mut [u8])`
  and `read_external_texture_pixels(ExternalTextureId, ImageBufferKind, &ImageDescriptor)`.
  The backend creates, binds, attaches to and destroys whatever scratch target it needs
  and restores the caller's read target.
- Dead code left over from the neutralisation was removed as part of the freeze:
  the `External` target variants (never constructed), `Stream`/`VBO`,
  `CustomVAO`, `UniformLocation`/`get_uniform_location`, `copy_entire_texture` and
  `get_tex_image_into`.

#### P1.6b - the native compositor is a separate interface

- The platform compositor was already a separate set of traits (`Compositor`,
  `MappableCompositor`, `CompositeSurface` in `composite.rs`), distinct from `DeviceApi`,
  and the software compositor (`compositor/sw_compositor.rs`) is its GL/surfman
  implementation. P1.6b removes the last GL type from that interface: the compositor
  hands back an `ExternalRenderTargetId` instead of a framebuffer id and never names an
  FBO. A Vulkan swapchain compositor will implement the same traits.
- `NativeSurfaceInfo` stays `#[repr(C)]` because Servo consumes it through FFI; that is
  why `ExternalRenderTargetId` is `repr(transparent)`.

#### P1.6c - semantic GL leakage: audit and intentional exceptions

The audit looked for GL *semantics*, not GL names. What remains, and why:

- Stateful target binding. `bind_draw_target`/`bind_read_target` set a target that
  subsequent draws use; the GL backend tracks `bound_draw_fbo`/`bound_read_fbo`. This is
  a rendering model both APIs share (a Vulkan backend records the same choice into a
  command buffer), and the neutral layer never exposes the framebuffer itself.
- Global mutable bindings (texture slots, bound vertex array, index width). These stay
  backend-internal; the neutral layer has explicit `bind_texture`, `bind_vertex_array`
  and `bind_shader_samplers` calls and never reads or writes global state directly.
- Immediate execution versus deferred submission. GL executes as called, so `DeviceApi`
  has no submit operation. This is intentional: WebRender already has explicit frame and
  flush boundaries (`begin_frame`/`end_frame`, `flush_texture_uploads`,
  `end_frame`), which is where a Vulkan backend records and submits command buffers.
  Adding a neutral queue now would invent a contract the renderer does not use.
- Implicit synchronisation. GL readback blocks inside the driver; `try_readback`
  returning `None` is already the "not ready" answer and callers tolerate it. The token
  design leaves room for an explicit device-loss state in P6.
- State restoration. The device restores what it changes (bound framebuffers, buffers,
  textures, the read origin). The neutral contract does not promise restoration to
  callers, and no renderer code depends on it.
- Attachment ownership. On GL a texture owns its framebuffers; the neutral promise is
  only that `delete_texture` retires them. A Vulkan backend owns image views and render
  passes the same way.
- Explicit copies. `blit_render_target` and `copy_texture_sub_region` describe pixel
  moves, not GL blits; Vulkan expresses them as `vkCmdCopyImage`/`vkCmdBlitImage`.

The GL-specific framebuffer cache (`render_targets`) is backend state and does not
appear in the neutral surface. No exception in the frozen interface requires a GL
concept; the remaining backend-shaped details are all on the GL side of the boundary.

#### P1.6 regression tests

- `renderer::vertex::padded_bytes_tests` covers the P1.4b bug directly: a row-padded
  vertex upload must produce a byte view over reserved capacity, not just `len()`. The
  helper `padded_bytes` now owns that computation, and the tests check both the padded
  and the unpadded case.
- `device::gl::readback_tests` covers the P1.4c abandonment contract: dropping a
  `ReadbackToken` marks the submission abandoned, and retiring abandoned submissions
  releases their buffer for reuse while live submissions keep theirs claimed. The GPU
  copy itself is not simulated (GL executes it in order); the test covers the
  bookkeeping the backend is responsible for.

#### P1.6 verification

- `cargo check -p webrender` clean (default, `capture replay`, `vulkan`); no warnings.
- `cargo test -p webrender --lib`: 114 passed, including the four new tests.
- `.\mach.bat build --profile release` in `servo-vk` succeeds (4m50s).
- Capture `target/release/p16-capture.png` is byte-identical to P0-1
  (`CB18923D516AF52230A3C31531CDF7F1260DA389EC10E7FC8CF8E2916D11F690`, 243271 bytes);
  the three runs agree, and the `strict` comparison reports
  `max_channel_delta 0`, `mean_abs_delta 0.0`, `diff_fraction 0.0`, `passed: true`.

The neutral interface is now frozen. The end-to-end Vulkan smoke test that follows
(P1.7) was developed separately from Servo content, so that the wgpu version, surface
formats and synchronisation are validated before the backend grows.

#### Interface freeze record

- `DEVICE_API_REVISION: u32 = 1` in `webrender/src/device/traits.rs`.
- SHA-256 over the frozen surface (`device/traits.rs` followed by `device/resources.rs`,
  as stored on disk): `6EF4337B78741490307F727F5333DDFE286F95C710B7E9014663EA4A510A0D1A`.
- Rules from here on: additions take the next revision; changing an existing signature needs
  a justification against every implemented backend; during backend work no Vulkan-specific
  convenience goes into the interface. A missing abstraction is written down first, then
  classified as (a) inside the interface, (b) inside the backend, or (c) outside both.
- The P1.7 smoke test below ran against exactly this surface and required no change to it.
- **Superseded by revision 2 in P3.1**: the Vulkan backend added its own storage to the
  neutral resource wrappers, which the design of those wrappers had anticipated. No
  `DeviceApi` signature changed; see the P3.1 section for the new digest.

### P1.7 - standalone Vulkan smoke test (implemented, passing)

Location: `vulkan-smoke/`, a new workspace member of the WebRender fork. Standalone
executable: no Servo, no WebRender, no rendering pipeline above wgpu.
`cargo run -p vulkan-smoke --release`.

Scope boundaries:

- wgpu is built with `default-features = false, features = ["std", "vulkan", "wgsl",
  "parking_lot"]`, so no GL, D3D12 or Metal backend is compiled in at all. The instance is
  additionally created with `Backends::VULKAN`, and a selected adapter that reports a
  non-Vulkan backend is a fatal error rather than a fallback. A green run therefore cannot be
  a different rendering path in disguise.
- No GL fallback: if Vulkan initialisation fails, the real failure is printed and the process
  exits with code 2.

What the run does (scripted, no interaction, exits by itself):

| Step | Check |
| --- | --- |
| adapter enumeration | every Vulkan adapter listed with type, driver, surface support; discrete GPU preferred |
| device | `request_device` with the adapter's limits and no optional features |
| surface | configure, present, reconfigure, occlusion |
| upload | 257x129 and 33x17 textures (non-power-of-two, odd width) from deterministic patterns |
| draw 1:1 | exact equality against the CPU reference |
| draw 2x nearest | exact equality |
| draw 2.5x linear | documented tolerance |
| present | the verified offscreen target is composited to the surface and presented |
| resize | 640x480 -> 800x600 mid-run, re-render, re-verify, present |
| repeat | present + readback five times on the same resources |
| minimise | zero-sized surface must be skipped safely |
| restore | present and verify again |
| capability | the format selector rejects a capability list with no usable format; `Rgba8Unorm` really supports copy_src + render_attachment |
| drain | `instance.poll_all(true)`; any uncaptured device error fails the run |

The comparison policy is the one asked for: exact equality for deterministic CPU-side data
(1:1 and integer-scale transfers), a documented tolerance for filtered output
(`max channel delta <= 4`, `mean abs <= 1.0`, `<= 2%` of pixels above a delta of 2).

The pattern is built so that failures are visible, not just numeric: independent horizontal
and vertical gradients over all channels, four distinctly coloured corner blocks (one
translucent), a 1px border, and a centre checkerboard. Channel swaps, wrong row strides,
vertical flips and off-by-one edges all show up.

Exit codes: 0 pass, 1 test failure, 2 initialisation failure, 3 watchdog (180 s). Artifacts
(default `target/vulkan-smoke/`): `report.json` plus `<case>-captured.png` and
`<case>-reference.png` for every case, with the difference amplified on failure.

Results:

- NVIDIA GeForce RTX 5060 Ti, discrete, Vulkan 1.4 / driver 617.14: 10/10 pass, exit 0.
  `frame-linear-2p5x` max channel delta 2, mean abs 0.0223; every exact case 0.
- AMD Radeon 780M, integrated, Vulkan 1.4 / LLPC 26.8.1: 10/10 pass, exit 0.
  `frame-linear-2p5x` max channel delta 1, mean abs 0.0226.
- Adapter-unavailable path (`--adapter-name-contains` matching nothing): exit 2 with
  "no Vulkan adapter matching ... supports this surface", no panic.
- Determinism: the exact-case captures are byte-identical across repeated runs and across the
  two GPUs (`frame-nearest-1to1-captured.png` SHA-256 `BD4C2170...` in all three runs).
- The 1:1 capture was inspected by eye: red and green top corners, blue bottom-right,
  translucent grey bottom-left, gradients, 1px border and centre checkerboard are all where
  the CPU reference puts them, so there is no vertical flip or channel swap.
- Reported environment, for cross-machine comparison: surface format `Bgra8Unorm`, present
  mode `Fifo`, present modes `[Fifo, FifoRelaxed, Mailbox, Immediate]` (NVIDIA) and
  `[Immediate, Fifo, FifoRelaxed]` (AMD), `max_texture_2d` 32768 (NVIDIA) / 16384 (AMD),
  `min_uniform_offset_alignment` 64 (NVIDIA) / 32 (AMD).

### Observations for later phases (no interface change was needed)

The frozen `DeviceApi` was sufficient: nothing in the smoke test required a new trait method.
The findings are about what lives around the interface.

1. **Presentation is a queue operation, not a device operation.** wgpu 30 presents with
   `Queue::present(Texture)`, and acquisition returns an enum
   (`Success`/`Suboptimal`/`Timeout`/`Occluded`/`Outdated`/`Lost`/`Validation`) instead of a
   `Result`. The queue is not part of `DeviceApi`, so presentation belongs to the
   `CompositeSurface`/compositor layer in P4. This is the one real architectural gap the test
   found, and it sits outside the frozen interface by design.
2. **Zero-sized surfaces are normal.** A minimised window produces a zero-sized surface; the
   backend must skip rather than configure. This matches the existing decision that
   `begin_readback` is infallible and that "not ready" is a normal answer.
3. **Driver-chosen row padding is mandatory.** `copy_texture_to_buffer` needs a multiple of
   256 bytes per row, so a 257-wide RGBA8 image becomes 1280 bytes per row. The P1.4c model
   (backend owns and reports the stride) is correct and needed no change.
4. **sRGB surface formats change the numbers.** The test renders into a non-sRGB `Rgba8Unorm`
   offscreen target, verifies there, then composites to a `Bgra8Unorm` surface. The Vulkan
   backend must pick target formats to match what WebRender's shaders expect, not what the
   surface prefers.
5. **wgpu 30 has no push constants at this level** (`immediate_size` / `Features::IMMEDIATES`
   instead), which matters for P2/P3 if a converted shader needs them.
6. **`min_uniform_buffer_offset_alignment` is vendor-specific** (64 NVIDIA, 32 AMD); a uniform
   ring must take it from the adapter limits.
7. **WGSL works end to end**, which supports the P2 plan: prove correctness with WGSL-able
   test shaders, keep GLSL -> SPIR-V for WebRender's existing shaders.
## P2 progress

The P2 work lives in the WebRender fork (`webrender-vk`), in the new
`tools/shader-corpus` crate and the `vulkan-smoke` crate.

### P2.1 - pinned toolchain, corpus compilation and validation (done)

**Decision kept:** GLSL -> SPIR-V stays the source path. The WGSL route was
investigated and rejected as the primary path (see "Rejected alternatives"
below); naga/wgpu can still consume the resulting SPIR-V.

#### Pinned toolchain

| Component | Version | Source | SHA-256 |
|---|---|---|---|
| glslang | 16.6.0 (Windows x86_64 release) | Khronos glslang release | `82BF434E69B9BB4829DE7E2B4BC2C5E7A7861E53D66CF75E5CC70F5F694A8D9B` |
| SPIRV-Tools | `ef96ed763b43b59b33b31b362f09a02b729fa1c9` | Khronos GitHub archive | `82C62146083FD558735A3171CF97CFC47903CA7D368482E87F94BD44883C0F00` |
| SPIRV-Headers | `496543121ce6419f23d6fa5d7194ba66c36212d2` | Khronos GitHub archive | (fetched by SPIRV-Tools' own checkout) |
| SPIRV-Cross | `a0fba56c34a6700f1724bf9b751da5b488a3775c` (`vulkan-sdk-1.4.341.0`) | Khronos GitHub archive | `1E79592B0A498FFB854F7D71E0D5811FCEDB87A25201644BBF5DBBA438E01264` |

Pins live in the fork as `tools/shader-tools/versions.json`; `tools/shader-tools/fetch.py`
downloads and verifies the archives. `spirv-val --version` reports
`SPIRV-Tools v2026.4`. The target environment is `vulkan1.2`.

SPIRV-Cross is pinned but **not** used by the pipeline: it has no WGSL backend,
and the HLSL round trip (SPIRV-Cross -> HLSL -> glslang `-D`) produced an empty
entry point (`MissingVertexOutputPosition`), with and without `--hlsl-iomap`.

#### Pipeline

`tools/shader-corpus` (`shader-corpus` crate) expands WebRender's shaders with
`webrender_build::shader::build_shader_strings` and compiles each stage with:

1. `glslang -V --target-env vulkan1.2 --auto-map-bindings --auto-map-locations`
2. `spirv-opt --split-combined-image-sampler`
3. a Rust SPIR-V patch that renumbers sampler bindings to `texture binding + 64`
4. `spirv-val --target-env vulkan1.2`
5. `naga` parse + validation (naga 30.0.1, `spv-in` feature)

The transform set is recorded per variant in the audit output:

- `version-450` - the GLSL ES sources are compiled as desktop GLSL 450.
- `matrix-varying-split(...)` - matrix varyings are split into N `vec4`
  varyings (see P2.2).
- `uniform-block-wrap(uTransform)` - the loose `uTransform` uniform becomes one
  `std140` block at binding 0 (`WRUniforms`).
- `sampler-bindings(...)` - every sampler gets an explicit `layout(set = 0,
  binding = N)`, with N in 1..=11 (`sColor0`..`sTransformPalette`).
- `varying-locations(...)` / `attribute-locations(...)` - explicit locations,
  with matrix-typed varyings counted as multiple locations.
- `sampler-split(offset=64)` - the `spirv-opt` split plus the binding patch.

Per-variant metadata (source hash, SPIR-V version, entry points, descriptor
layout, inputs/outputs, required features, compiler logs) is written to
`audit/audit.json` next to a human-readable `audit/audit.md`.

#### Result

```
58 variants: 0 ok_raw, 58 ok_mechanical, 0 manual, 58 naga_valid
```

The corpus is 58 variants of the ~44 shaders in `webrender/res`, covering the
feature combinations the build matrix derives (`TEXTURE_2D`, `TEXTURE_RECT`,
`YUV`, `DUAL_SOURCE_BLENDING`, `ADVANCED_BLEND`, `ALPHA_PASS`, `ANTIALIASING`,
`REPETITION`, `DEBUG_OVERDRAW`, `FAST_PATH`). `ok_raw` is 0 because the GLSL ES
sources cannot be compiled for Vulkan unchanged ("ES shaders for SPIR-V require
version 310 or higher"); every variant compiles after the mechanical transform.

#### Rejected alternatives

- **naga's GLSL front end** cannot declare sampler uniforms
  (`Not implemented: variable qualifier`), needs ES-style precision and rejects
  `precision float;`.
- **glslang cannot emit separate image/sampler pairs for SPIR-V**:
  `GL_ARB_bindless_texture` is "not allowed when using generating SPIR-V codes"
  for both `-V` and `-G`, and `--auto-sampled-textures` merges in the opposite
  direction.
- **naga 30 cannot represent a combined image+sampler**: its
  `ImageClass::Sampled { kind, multi }` has no "sampled" flag, and its SPIR-V
  front end expects `OpSampledImage` to combine a separate image and sampler
  (`naga/src/front/spv/image.rs:236`). glslang emits `OpTypeSampledImage` plus
  `OpLoad`/`OpImage`, which naga rejects with `invalid id %158`.
- **No public WebRender -> WGSL port** exists (`servo/webrender` has no wgpu
  branch).

The way through is `spirv-opt --split-combined-image-sampler`, which turns the
combined sampler into an image and a sampler variable with the same bindings.
wgpu-core rejects duplicate bindings (`DuplicateBinding`,
`wgpu-core-30.0.1/src/binding_model.rs:171`), so the samplers are moved to
`binding + 64`: textures stay in 1..=11, samplers live in 65..=75, the uniform
block is binding 0. The backend's bind group layout has to match that layout.

### P2.2 - representative conversion and recorded special handling (done)

`webrender/res/solid.glsl`, `blur.glsl` and `mix_blend.glsl` and their variants
are covered by the 58-variant corpus; the following conversions are **not**
mechanical and are recorded here rather than hidden in the transform:

1. **`gl_FragColor` / `oFragColor`.** WebRender declares `oFragColor` (not
   `gl_FragColor`) and, with `DUAL_SOURCE_BLENDING`, a second output
   `oFragBlend` at the same location with `index = 1`. The transform adds
   explicit `layout(location = 0)` (and `index = 1` for the blend source) and
   keeps the feature's branch structure, so a variant without the feature still
   has a single output. wgpu expresses dual-source blending with
   `BlendFactor::Src1` and the `DUAL_SOURCE_BLENDING` feature.
2. **`texture2D` -> `texture`.** The GLSL ES 1.00 spelling is rewritten by the
   desktop-GLSL compile; `TEX_SIZE`/`TEX_SAMPLE` macros in `shared.glsl` use
   `textureSize`/`texture` and work unchanged.
3. **Explicit locations.** Every varying and attribute gets an explicit
   `layout(location = N)`. A `mat4` varying occupies four locations, a `mat3`
   three, and the tables are allocated with those spans so the two stages agree.
4. **Uniform and sampler binding conventions.** Loose uniforms are wrapped into
   one `std140` block at binding 0; samplers get explicit bindings 1..=11 and
   are renumbered to 65..=75 after the split.
5. **Swizzle behaviour.** `v_funcs`/`v_color_offset` are `flat` `vec4`
   varyings whose components are addressed with `.r/.g/.b/.a`; they survive the
   conversion unchanged.
6. **Matrix varyings (naga/WGSL limitation).** naga does not allow matrix
   types at `@location` (its `TypeFlags::IO_SHAREABLE` excludes matrices), so
   `v_color_mat` (mat4), `vRgbFromDebiasedYcbcr` (mat3) and `vColorMat` (mat4)
   are split into N `vec4` varyings. The vertex stage keeps a working copy in a
   global `matN`, copies it into the split varyings at the end of `main` (the
   matrix is produced by an `out` parameter of `SetupFilterParams`, so it needs
   an l-value), and the fragment stage rebuilds the matrix with
   `matN(c0, c1, ...)` at the use site. This changes the interface the host has
   to fill: a matrix varying becomes N `vec4` varyings.
7. **Reserved identifiers.** `cs_svg_filter_node` has a parameter named
   `sampler`, which is a keyword in GLSL 450; it is renamed to `samplerParam`.
8. **Function parameter qualifiers.** `blend.glsl` has `out vec3 color, out
   float alpha` parameters; the fragment-output rewrite only touches global
   scope (brace and parenthesis depth are tracked), so those are left alone.

### P2.3 - wgpu accepts the modules (done)

`vulkan-smoke` gained a second binary, `shader_pipeline`, and wgpu's `spirv`
feature:

```powershell
cargo build -p vulkan-smoke --release --bin shader_pipeline
.\target\release\shader-corpus.exe build --shader brush_solid --config none `
  --transform mechanical --tools-dir <shader-tools>\bin --out target\p23 --keep
.\target\release\shader_pipeline.exe target\p23\base\work
```

It loads `shader.vert.wgpu.spv` and `shader.frag.wgpu.spv` as
`wgpu::ShaderSource::SpirV`, builds a bind group layout that matches the
reflected descriptor layout (uniform buffer 0, textures 1..=11, samplers
65..=75), creates a render pipeline with the WebRender vertex layout
(`aPosition` vec2 at location 0, `aData` ivec4 per instance at location 1),
draws one triangle into an offscreen `Rgba8Unorm` target and checks that wgpu
reported no device errors. `brush_solid` and `brush_blend` both pass.

**Push constants.** wgpu 30 has no push constants at this level
(`PipelineLayoutDescriptor::immediate_size` / `Features::IMMEDIATES`). The
converted WebRender shaders need no push constants: the only uniform is the
`uTransform` block at binding 0, so the values are carried in a uniform buffer.

**Dual-source and advanced blend** remain a separate blocker (P2.4): the
dual-source path is expressible in wgpu (`BlendFactor::Src1`), but the
advanced blend equations (`ADVANCED_BLEND`) still need the shader-based
fallback decision.

### P2.3a - reproducibility metadata in the audit record (done)

Every variant in `audit/audit.json` now carries the metadata needed to
reproduce and to attribute a result:

| Field | Meaning |
|---|---|
| `source_hash` | SHA-256 of the expanded GLSL pair (vertex + fragment) |
| `expanded_source_hash` | same value, kept under the explicit name |
| `corpus_hash` | SHA-256 over every `webrender/res/*.glsl` file, so a record can be tied to the exact shader sources |
| `compiler_version` | the full `glslang --version` banner (version, ESSL/GLSL versions, SPIR-V generator) |
| `naga_version` | the naga release the tool was built against, read from the workspace `Cargo.lock` |
| `target_env` | `vulkan1.2` |
| `spirv_version` / `spirv_generator` | from the SPIR-V header |
| `spirv_validation` | `pass`/`fail` from `spirv-val --target-env vulkan1.2` |
| `naga_validation` | `pass`/`fail` plus the naga error text |
| `descriptor_layout`, `entry_points`, `inputs`, `outputs`, `push_constants`, `dual_source_blending` | the reflection result |

The current run is `target/shader-corpus-audit8/audit/audit.json`:

```
58 variants: 0 ok_raw, 58 ok_mechanical, 0 manual, 58 naga_valid
```

The corpus hash is `a46d0ed1a0b922eb1885bd78a0cbb101dffc017a676a2b92eba5b2d1a7921c6f`,
the compiler is glslang 16.6.0 and naga is 30.0.2.

### P2.3b - the binding convention as an explicit reflection contract (done)

The corpus, the `shader_pipeline` gate and the future backend must agree on
one layout. It is now written down as a contract rather than implied by the
code:

| Binding | Resource | Type | Notes |
|---|---|---|---|
| 0 | `WRUniforms` | uniform buffer, `std140` | the wrapped `uTransform` block; 64 bytes in the current corpus |
| 1 | `sColor0` | texture 2D, float | filterable |
| 2 | `sColor1` | texture 2D, float | filterable |
| 3 | `sColor2` | texture 2D, float | filterable |
| 4 | `sGpuBufferF` | texture 2D, float | filterable |
| 5 | `sGpuBufferI` | texture 2D, **integer** | `Sint`, non-filtering sampler |
| 6 | `sPrimitiveHeadersF` | texture 2D, float | filterable |
| 7 | `sPrimitiveHeadersI` | texture 2D, **integer** | `Sint`, non-filtering sampler |
| 8 | `sClipMask` | texture 2D, float | filterable |
| 9 | `sDither` | texture 2D, float | filterable |
| 10 | `sRenderTasks` | texture 2D, float | filterable |
| 11 | `sTransformPalette` | texture 2D, float | filterable |
| 65..=75 | samplers | sampler | `texture binding + 64`; `NonFiltering` for 69 and 71 (5 and 7) |

Rules:

- One bind group (`group = 0`) holds the whole contract.
- The integer textures (`sGpuBufferI`, `sPrimitiveHeadersI`) are `Rgba8Sint`
  and must be sampled with a `NonFiltering` sampler.
- The sampler offset of 64 exists because `spirv-opt --split-combined-image-sampler`
  gives the image and the sampler the same binding, and wgpu-core rejects
  duplicate bindings (`DuplicateBinding`, `wgpu-core-30.0.1/src/binding_model.rs:171`).
- The layout is verified against the reflection, not assumed: the audit JSON
  records the reflected descriptor layout per variant, and `shader_pipeline`
  builds its bind group layout from the same table.

### P2.3c - matrix-varying regression case (done)

A matrix varying cannot be an `@location` in naga, so the transform splits it
into N `vec4` varyings. That reconstruction is easy to get subtly wrong, so
it now has a dedicated regression case:

- `tools/shader-corpus/fixtures/matrix_varying/matrix.vert` and `matrix.frag`
  carry a **non-symmetric** `mat3` (every column and every row holds distinct
  values, so a transposition or a column swap changes the result) and a `flat`
  `mat3`.
- `shader-corpus fixture --vert ... --frag ...` pushes the pair through the
  *production* transform and writes `shader.<stage>.wgpu.spv`.
- `vulkan-smoke`'s `matrix_varying` binary renders that module pair and
  compares every pixel against a CPU reference that interpolates the matrix
  columns barycentrically itself. It covers column order, `m[column][component]`
  indexing, the `flat` qualifier (the provoking vertex's value must arrive
  unchanged) and the vertex-to-fragment hand-off.

```powershell
.\target\release\shader-corpus.exe fixture `
  --vert tools\shader-corpus\fixtures\matrix_varying\matrix.vert `
  --frag tools\shader-corpus\fixtures\matrix_varying\matrix.frag `
  --tools-dir <shader-tools>\bin --out target\matrix-varying
.\target\release\matrix_varying.exe target\matrix-varying
```

Result on the NVIDIA RTX 5060 Ti:

```
matrix varying semantics preserved: 4096 pixels match the CPU reference within 2 of 255
(worst delta 1 at (9, 0)); column order, m[column][component] indexing, flat interpolation and
the vertex-to-fragment hand-off all verified
```

`cargo test -p shader-corpus` adds five transform-level tests that assert the
same properties without a GPU (column order, interpolation qualifiers,
precision handling, reconstruction shape and the padding value).

#### Two bugs the regression case found

1. **The split's padding component must not be zero.** The fourth component of
   a varying is the divisor of the perspective-correct interpolation. The
   transform padded the unused components of a `mat2`/`mat3` column with `0.0`,
   which makes every interpolated fragment divide by zero. The padding is now
   `1.0` (the `mat4` case keeps its real fourth row). This does not affect the
   current corpus, because all four WebRender matrix varyings are `flat`
   (`v_color_mat`, `vRgbFromDebiasedYcbcr`, `vColorMat`), but a smooth matrix
   varying would have been broken.
2. **glslang 16.6.0 mis-compiles `mat3(vec4, vec4, vec4)`.** It flattens the
   operands and shifts the components: the generated SPIR-V builds the columns
   from `(a.x, a.y, a.z)`, `(a.w, b.x, b.y)`, `(b.z, b.w, c.x)` instead of
   `(a.xyz, b.xyz, c.xyz)`. The reconstruction therefore always narrows
   explicitly (`mat3(c0.xyz, c1.xyz, c2.xyz)`, `mat2(c0.xy, c1.xy)`), and the
   corpus was checked: it only builds `mat4` from `vec4` operands (safe, the
   row count matches), `mat3`/`mat4` from scalars, and `mat3` from a `mat3`.
   The transform's own reconstruction was verified through naga's WGSL
   backend (`mat4x4<f32>(...)` keeps the four columns in order).

### P2.4 - blend compatibility (done)

#### What was measured

`vulkan-smoke`'s `blend_matrix` binary renders every blend mode WebRender can
ask for, over the same premultiplied backdrop, and compares every pixel with a
CPU reference:

- **native** - the fixed-function path, using exactly the blend factors of
  WebRender's own GL device (`webrender/src/device/gl.rs`,
  `set_blend_mode_*`) and the algebra documented in
  `BlendMode::from_mix_blend_mode` (`webrender/src/renderer/mod.rs:670-677`);
- **fallback** - the shader path, which computes the CSS compositing algebra
  the way `webrender/res/brush_mix_blend.glsl` does;
- **multipass** - the GL device's two-pass contingency for hardware without
  dual-source blending (`set_blend_mode_subpixel_pass0` /
  `set_blend_mode_subpixel_pass1`).

The native result is additionally compared with the CSS reference, so the report
states whether the two paths agree, not only whether each is self-consistent.

```powershell
.\target\debug\blend_matrix.exe --adapter-name-contains "NVIDIA"
.\target\debug\blend_matrix.exe --adapter-name-contains "AMD"
```

Full reports: `webrender-vk/target/blend-matrix-nvidia.md` and
`webrender-vk/target/blend-matrix-amd.md`.

#### Result

| mode | native | fallback | multipass | native vs CSS ref | GPU ms (NVIDIA / AMD) | CPU ms (software) |
|---|---|---|---|---|---|---|
| None | yes | yes | - | yes | 0.0016 / 0.0000 | 0.60 |
| Alpha | yes | yes | - | yes | 0.0014 / 0.0057 | 0.61 |
| PremultipliedAlpha | yes | yes | - | yes | 0.0013 / 0.0063 | 0.58 |
| PremultipliedDestOut | yes | yes | - | yes | 0.0014 / 0.0062 | 0.59 |
| SubpixelDualSource | yes | yes | yes | yes | 0.0014 / 0.0058 | 0.58 |
| MultiplyDualSource | yes | yes | - | yes | 0.0014 / 0.0062 | 0.57 |
| Screen | yes | yes | - | yes | 0.0014 / 0.0062 | 0.57 |
| Exclusion | yes | yes | - | yes | 0.0014 / 0.0061 | 0.57 |
| PlusLighter | yes | yes | - | **no** | 0.0013 / 0.0063 | 0.58 |
| Advanced(16 CSS modes) | no fixed-function path | yes | - | - | 0.0015 / 0.0063 | 0.53-1.21 |

Worst per-channel deviation from the reference: 0-1 of 255 on both GPUs
(tolerance 2). "GPU ms" is the mean duration of one 64x64 blended pass, taken
with timestamp queries; "CPU ms" is the time the CPU reference needs for the
same 4096 pixels, i.e. the cost of doing the same blend in software.

#### Findings

1. **Dual-source blending works on both GPUs** through
   `Features::DUAL_SOURCE_BLENDING` (`VK_EXT_dual_src_blend` in wgpu-hal). It
   still has to be probed per adapter: support on one device says nothing about
   another, and the backend must fall back to the multipass or shader path when
   it is missing.
2. **naga's WGSL needs both sources.** A dual-source fragment output must
   declare `@blend_src(0)` *and* `@blend_src(1)`; declaring only `@blend_src(1)`
   is a validation error ("`@blend_src` structure must specify two sources").
   wgpu-core also allows exactly one colour target when dual-source factors are
   used (`DualSourceBlendingWithMultipleColorTargets`).
3. **wgpu 30 exposes no advanced blend equations.** `EXT_blend_operation_advanced`
   is not reachable through wgpu, so the 16 `MixBlendMode`s cannot use the
   `GL_KHR_blend_equation_advanced` path that the GL device uses
   (`set_blend_mode_advanced`). On Vulkan they have to take the shader path
   (`brush_mix_blend`), which reproduces the CSS spec within 1/255 on both GPUs.
4. **The fixed-function path and the CSS shader path agree** for `Alpha`,
   `PremultipliedAlpha`, `PremultipliedDestOut`, `SubpixelDualSource`,
   `MultiplyDualSource`, `Screen` and `Exclusion` - the native pixels match the
   CSS reference exactly, so the backend can use either path for those modes.
5. **Only `PlusLighter` differs.** WebRender's GL backend implements it as a
   plain fixed-function add, while the CSS formula composites the clamped sum
   over the backdrop. The Vulkan backend must keep the add to match the GL
   baseline; the shader path would change the output for a translucent backdrop.
6. **The dual-source multiply algebra checks out.** With the GL factors
   (`ONE_MINUS_DST_ALPHA`, `ONE_MINUS_SRC1_COLOR`) and `SRC1 = As - Cs`, the
   result is exactly `Cs*Cd + Cs*(1-Ad) + Cd*(1-As)`, and the alpha is
   `As + Ad*(1-As)`, which is what the mix-blend spec requires regardless of the
   RGB output.
7. **The two-pass subpixel contingency only matches the dual-source result when
   the source colour is the coverage itself** (white text): it scales the
   backdrop by `(1 - source colour)` instead of `(1 - coverage)`.

#### What is still missing

The harness's fallback shader is a WGSL model of `brush_mix_blend.glsl`, not the
converted WebRender shader itself. P2.5 has to run the real
`brush_mix_blend` variant through the GLSL-to-SPIR-V transform and check the
mix-blend path end to end against the GL baseline.

### P2.5 - the converted shader runs on the real instance data (brush_solid done)

#### What was built

`vulkan-smoke`'s `brush_solid` binary (`vulkan-smoke/src/bin/brush_solid.rs`)
renders the **converted** WebRender shader - the SPIR-V that
`shader-corpus build --shader brush_solid` produces - through the **real**
WebRender instance data, and compares every pixel with the expected image:

```powershell
cargo run -p vulkan-smoke --bin brush_solid -- target\brush-solid\base\base
cargo run -p vulkan-smoke --bin brush_solid -- target\brush-solid\base\base --adapter-name-contains NVIDIA
```

The harness builds the six data textures WebRender uploads, the instance
buffer and the `uTransform` uniform, binds them with the P2.3b contract
(uniform 0, data textures 4/5/6/7/8/10/11, samplers at binding + 64), draws a
48x40 device-pixel rectangle, reads the target back and compares all 4096
pixels with a tolerance of 2/255. Three cases are run:

- **control** - the same uniform and vertex buffers with a hand written WGSL
  shader, to separate harness plumbing from shader problems;
- **opaque** - the converted `brush_solid` with blending off;
- **translucent** - the converted `brush_solid` with the GL device's
  premultiplied-alpha blend factors (`ONE`, `ONE_MINUS_SRC_ALPHA`).

The instance-data layout was reverse engineered from the expanded GLSL and the
SPIR-V of `brush_solid` (`spirv-dis`), and is now pinned by the harness:

| texture | contents used by `brush_solid` |
|---|---|
| `sPrimitiveHeadersF` (6) | texel 0: local rect, texel 1: local clip rect |
| `sPrimitiveHeadersI` (7) | texel 0: (z, specific prim address, transform id, picture task address), texel 1: user data (opacity = x/65535) |
| `sRenderTasks` (10) | texel 0: task rect, texel 1: (device pixel scale, content origin) |
| `sTransformPalette` (11) | texels 0..3: transform columns, 4..7: inverse columns |
| `sGpuBufferF` (4) | address -> (address % 1024, address / 1024), one vec4 per address |
| `sGpuBufferI` (5) | unused by the solid brush |

`aData` carries (primitive header address, clip address,
segment index | flags << 16, resource address | brush kind << 24);
`aPosition` is a 2xU8Norm vertex attribute and `aData` a 4xI32 instance
attribute (`webrender/src/device/gl.rs:131-137`,
`webrender/src/renderer/vertex.rs:35-40`). The uniform is WebRender's
`Transform3D::ortho(0, W, 0, H, near, far)` in column-major order; the GL and
wgpu clip spaces disagree on the origin, so the readback rows are flipped
before the comparison.

#### The blocker: `texelFetchOffset` does not work on Vulkan

The first run rendered nothing. The control experiment proved that the
harness, the uniform, the vertex buffer, the projection and the row flip were
correct, and diagnostic shader patches showed that the data textures were
reachable but that **every fetch returned the wrong texel**: for example
`pic_task.device_pixel_scale` read 0 instead of 1.

The cause is the `ConstOffset` image operand:

- `webrender/res/base.glsl:18-33` defines
  `TEXEL_FETCH(sampler, position, lod, offset)` as
  `texelFetchOffset(sampler, position, lod, offset)`;
- glslang lowers that to `OpImageFetch` with a `ConstOffset` operand, and the
  emitted SPIR-V is correct (`spirv-dis` shows
  `Lod|ConstOffset %int_0 %160` and the expected constant composite);
- the module passes `spirv-val` and naga's validator;
- wgpu passes the original words through unchanged
  (`wgpu-core-30.0.1/src/device/resource.rs:2389-2400` parses the module for
  validation only, `:2522` hands the original `desc.spirv` to the driver);
- and **the offset is still ignored on both test GPUs** (NVIDIA GeForce RTX
  5060 Ti and AMD Radeon 780M). Every `texelFetchOffset` reads the texel at
  the base coordinate.

The fix is to fold the offset into the coordinate, which is the form WebRender
already uses on mobile and macOS
(`texelFetch(sampler, position + offset, lod)`). It is implemented as a
**corpus transform**, not as a change to the WebRender sources:

- `tools/shader-corpus/src/main.rs`: `rewrite_texel_fetch_offset()` rewrites
  every `texelFetchOffset(s, p, l, o)` in the expanded GLSL to
  `texelFetch(s, p + o, l)`;
- the transform is recorded in every manifest as
  `texel-fetch-offset(<count>)`, so the corpus record shows that the module
  was rewritten and by how many call sites;
- with the transform, the converted `brush_solid` renders the expected
  pixels.

Because the rewrite happens on the expanded source, the WebRender fork itself
is untouched (`git diff --stat webrender/res/` is empty).

#### Tooling fix: stack overflow in a debug build of the corpus

`naga`'s SPIR-V front end and validator recurse over the expression tree of a
module, and the largest WebRender shader (`cs_svg_filter_node`, 70 kB of
expanded GLSL) is deep enough to exhaust the 1 MiB main thread stack of a
debug build. The release build fits, so the audit only failed when it was run
without `--release`. The corpus now runs its work on a worker thread with a
64 MiB stack (`run_with_large_stack()`), so both profiles behave the same.

#### Result

| case | NVIDIA RTX 5060 Ti | AMD Radeon 780M |
|---|---|---|
| control (plain WGSL) | 4096/4096 pixels, 0 mismatches | 4096/4096 pixels, 0 mismatches |
| opaque `brush_solid` | 4096/4096 pixels, 0 mismatches | 4096/4096 pixels, 0 mismatches |
| translucent `brush_solid` | 4096/4096 pixels, 0 mismatches | 4096/4096 pixels, 0 mismatches |

1920 brush pixels per case, tolerance 2/255, so the converted shader is exact
within the tolerance on both GPUs. The images are written to
`webrender-vk/target/brush-solid-opaque.png` and
`webrender-vk/target/brush-solid-alpha.png`.

The whole corpus still compiles with the new transform:
`target/shader-corpus-audit9/audit/audit.json` reports 58 variants, 58
`ok_mechanical`, 58 naga valid, 0 manual. The corpus hash is unchanged
(`a46d0ed1a0b922eb1885bd78a0cbb101dffc017a676a2b92eba5b2d1a7921c6f`), because
the transform changes the compiled output, not the WebRender sources.

### P2.5b - the mix blend path end to end (done)

`vulkan-smoke`'s `brush_mix_blend` binary
(`vulkan-smoke/src/bin/brush_mix_blend.rs`) runs the converted
`brush_mix_blend` module - the shader path WebRender takes when the device
cannot do the CSS blend modes in fixed function hardware, which is the case
on Vulkan, because wgpu 30 exposes no advanced blend equations - through the
real instance data and compares every pixel with a CPU implementation of the
same CSS algebra:

```powershell
cargo run -p shader-corpus -- build --shader brush_mix_blend --config none \
    --transform mechanical --tools-dir ..\shader-tools\bin --out target\mix-blend
cargo run -p vulkan-smoke --bin brush_mix_blend -- target\mix-blend\base\base
```

The shader samples the backdrop from `sColor0` and the source from `sColor1`
and takes the blend operation from the primitive user data, so the harness
adds the two colour textures and the image source records:

| item | layout |
|---|---|
| image source record | two vec4s (the uv rect in pixels, the user data) plus four vec4s of extra data (the homogeneous corners of the quad), see `webrender/res/image_source.glsl` |
| primitive user data | (blend operation, backdrop image source address, source image source address, unused) |
| `sColor0`, `sColor1` | `Rgba8Unorm` with a **filtering** sampler, unlike the data textures |
| the draw itself | no fixed function blending: the shader composites the backdrop into its own output, so the group result replaces the backdrop inside the brush rectangle |

The harness renders one brush per blend mode (one primitive header per mode,
selected through the instance's primitive header address) and compares all
4096 pixels with the reference of the same algebra as
`webrender/res/brush_mix_blend.glsl`.

#### Result

| blend mode | NVIDIA RTX 5060 Ti | AMD Radeon 780M |
|---|---|---|
| multiply, overlay, darken, lighten | 4096/4096, 0 mismatches | 4096/4096, 0 mismatches |
| color-dodge, color-burn | 4096/4096, 0 mismatches | 4096/4096, 0 mismatches |
| hard-light, soft-light, difference | 4096/4096, 0 mismatches | 4096/4096, 0 mismatches |
| hue, saturation, color, luminosity | 4096/4096, 0 mismatches | 4096/4096, 0 mismatches |

13 of 13 blend modes match on both GPUs, worst per-channel deviation 0.0024
(AMD) and 0.0022 (NVIDIA), i.e. below one 8 bit step. `screen`, `exclusion`
and `plus-lighter` are not in the list: the shader leaves them to the fixed
function path (`brush_mix_blend.glsl` returns yellow for them), which is what
WebRender does as well.

Two details of the reference are worth recording, because they are easy to
get wrong and they decide whether the comparison passes:

- the colours reach the shader through eight bit textures, so the reference
  has to start from the quantised values; with the unquantised gradients the
  `color-dodge` case is off by up to 3/255, because `Cb / (1 - Cs)`
  amplifies the difference;
- `ClipColor` uses `(L - n)` and not `(n - L)` in the negative branch, which
  is what both the CSS specification and the WebRender shader do; with the
  wrong sign the `saturation` case differs by more than 1.19 in one channel.

#### What is still missing

- The mix-blend group still has to be checked against the GL baseline: the
  harness assumes that the mix blend brush replaces the backdrop inside its
  rectangle (the shader composites the backdrop itself, so the draw must not
  blend again). That assumption has to be confirmed with the full compositor
  in P4.
- The host side still has to produce this instance data: P2.5 reproduces the
  layout by hand in the harness, while the real producer lives in
  `webrender/src/renderer/mod.rs` and is still the GL-oriented one.

## P3 progress

### P3.0 - where the SPIR-V comes from (decided)

The Vulkan backend needs the shader modules as SPIR-V at runtime. The only
question was whether the conversion can happen inside the build with a Rust
toolchain only, so that no C++ compiler is needed to build Servo.

The answer is no. naga 30 has a GLSL front end, but it cannot parse the
WebRender shaders: `tools/shader-corpus` has a `naga-glsl` subcommand that runs
the whole corpus (58 variants, 116 stages) through it.

```powershell
cargo run -p shader-corpus -- naga-glsl
```

Result: 13 stages parse, 103 fail. The first failure is not a WebRender quirk
but a limitation of the front end: a plain

```glsl
#version 450
uniform sampler2D sColor0;
void main() { vec4 c = texture(sColor0, vec2(0.0)); }
```

is rejected with `Not implemented: variable qualifier`
(`naga-30.0.2/src/front/glsl/parser/declarations.rs:448`), because the front
end does not implement global variables with a storage qualifier. WebRender's
shaders additionally use precision qualifiers (`highp`, `mediump`, `lowp`),
which the same front end rejects. naga's GLSL front end is therefore not an
option for the WebRender corpus.

The decision is that the conversion stays where P2 put it: glslang converts
the expanded and transformed GLSL to SPIR-V, and the Vulkan backend consumes
the SPIR-V. For the runtime, the modules have to be embedded in the webrender
binary, which means the conversion moves into the build:

- `webrender_build` grows the mechanical transforms of the corpus tool (they
  are currently in `tools/shader-corpus/src/main.rs`), so that both the corpus
  and the build use the same transformation;
- `webrender/build.rs` writes the transformed GLSL for every shader variant
  and runs glslang on it, and embeds the SPIR-V in a generated table next to
  the GLSL sources it already embeds;
- the Vulkan backend loads the module from that table.

This makes glslang a build dependency of the Vulkan backend. It is the same
tool the corpus already pins (`tools/shader-tools`), and the alternative -
shipping pre-generated binaries in the repository - was rejected because it
takes the shaders out of the build and makes drift invisible.

### P3.1 - the wgpu device backend (done)

`webrender/src/device/wgpu.rs` implements the neutral `DeviceApi` surface on
top of wgpu. The renderer keeps talking to `DeviceApi`, so this file is the
only place that knows about wgpu types; the trait itself did not change.

What works today:

- the device: a Vulkan-only wgpu instance (wgpu is built with the Vulkan
  backend only, so a run cannot silently use another API), the adapter, the
  queue and the capabilities;
- textures: creation, immediate upload, sub-region copies, sampling bindings
  and readback with the driver row padding removed;
- render targets: a texture view plus the description of the render pass that
  owns it, binding, clearing and reading back.

The capabilities follow what the port established earlier: no advanced blend
equations (wgpu 30 exposes none, so the CSS blend modes go through the
`brush_mix_blend` shader), no texture swizzle, dual source blending only when
the adapter has it.

The tests drive the backend through `DeviceApi`, the interface the renderer
uses, so they check the same contract the renderer will use:

```powershell
cargo test -p webrender --features vulkan --lib
```

- `the_device_is_a_vulkan_device` - the backend reports Vulkan and SPIR-V;
- `a_texture_round_trips_through_the_cpu` - upload and readback agree;
- `a_sub_region_can_be_copied_between_textures` - the copy lands at the right
  pixels and leaves the rest of the destination alone;
- `a_render_target_can_be_cleared_and_read_back` - the clear colour survives
  the round trip (0.25, 0.5 and 0.75 become 64, 127 and 191 in eight bit,
  because 127.5 rounds to the even 127).

Two things the implementation had to get right, both of them easy to miss:

- every texture needs the `COPY_SRC` usage, because the neutral interface can
  read any texture back, not only the render targets;
- the instance and the adapter are created once per process. Loading the
  Vulkan loader library from several threads at the same time is not reliable
  on Windows: with one instance per device, the tests intermittently failed
  with "vulkan drivers/libraries could not be loaded".

#### The neutral interface moved to revision 2

`device/resources.rs` carries the backend storage of the neutral resource
wrappers, and the design of those wrappers said from the start that "the
Vulkan backend will add its own payload next to it". That is what happened:
`Texture` gained an optional `wgpu` payload next to the GL one. No signature
of `DeviceApi` changed.

The rules of the freeze say that additions take the next revision, so
`DEVICE_API_REVISION` is now `2`. The frozen surface (the bytes of
`device/traits.rs` followed by the bytes of `device/resources.rs`, as stored
on disk) hashes to
`AF1FADF6112014227361D4708A0C807AA9A8CC978D1F5556AE236E8C31723328`. The
revision 1 digest was `6EF4337B78741490307F727F5333DDFE286F95C710B7E9014663EA4A510A0D1A`.

### P3.2 - the embedded SPIR-V table (done)

The Vulkan backend needs the shader modules at runtime, and the runtime must
not carry a compiler. P3.2 moves the conversion P2 proved into the build and
embeds the result.

#### The runtime representation is independent of the format

`webrender/src/device/shader_artifact.rs` holds the runtime types:

- `ShaderArtifact` is one compiled artifact, `SpirV(&'static [u8])` or
  `Wgsl(&'static str)`. The enum does not mention wgpu, so the artifact format
  and the graphics API are separate decisions;
- `ShaderVariant` is one variant of one shader: the artifacts of its two
  stages plus the provenance of the build that produced them (the hash of the
  expanded source, the hash of the transformed source, the hash of the
  artifact bytes, the compiler version and the target environment);
- `variant_name` and `lookup` implement the naming convention the GL backend
  already uses: the base file name plus the sorted feature names, so
  `brush_image` with `TEXTURE_2D` and `ALPHA_PASS` is
  `brush_image_ALPHA_PASS_TEXTURE_2D`.

The table itself is generated (`OUT_DIR/spirv.rs`) and contains data only, so
the program creation of a backend consumes a `ShaderArtifact` and not the
table.

#### The build pipeline

`webrender_build::spirv` is the single implementation of the conversion, the
same one the corpus audits:

1. `prepare_variant` expands the shader (`webrender_build::shader`, the GLES
   expansion) and applies the mechanical transformations
   (`webrender_build::transform`);
2. `Toolchain::compile_prepared` runs glslang
   (`-V --target-env vulkan1.2 --auto-map-bindings --auto-map-locations`),
   splits the combined image samplers with spirv-opt and moves the sampler
   bindings to the offset the binding contract reserves
   (`webrender_build::spirv_patch`).

The build script (`webrender/build.rs`) compiles the 58 variants in parallel
with `build-parallel` and writes `OUT_DIR/spirv.rs`, which the crate includes
as `crate::spirv_modules` when the `vulkan` feature is on.

Three properties of the build were required:

- **A missing compiler is a hard failure.** The tools are looked for in
  `WR_GLSLANG` and `WR_SPIRV_OPT`, then on the path, then in the directories of
  the repository and of its parent (`tools/shader-tools/bin`). When they are
  not found the build stops with the message that names the tool, the
  environment variable and the paths that were searched. A build without the
  `vulkan` feature never looks for them at all.
- **The cache is content addressed.** The key of a variant covers the
  transformed source, the version of the transformations, the version of the
  SPIR-V post processing, the versions of glslang and spirv-opt, their
  arguments and the target environment. A change of any of them produces a
  different key, so a stale module cannot survive a tool or a shader change.
  A rebuild with unchanged inputs compiles nothing: the build script prints
  `Preparing 58 shader variants` and no compilation.
- **The inputs are watched.** `cargo:rerun-if-changed` is emitted for the
  shader sources, for the tool binaries and for the sources of
  `webrender_build`, and `cargo:rerun-if-env-changed` for the two environment
  variables.

One implementation detail worth recording: the files of the cache use a short
stem derived from the name of the variant, because the names of the variants
are long and the build directory is long as well, and the combined path
exceeded the path length limit of the tools on Windows.

#### Verification

The 58 embedded variants are the variants of the corpus matrix, and they were
checked against the audit of P2:

- all 58 source hashes of the embedded table are the source hashes of
  `target/shader-corpus-audit12/audit/audit.json`;
- all 116 module files (58 variants, two stages) are byte identical to the
  modules the corpus produces from the same sources with the same tools.

The table is also covered by tests inside the crate:

```powershell
cargo test -p webrender --features vulkan --lib
```

- `the_embedded_variant_table_is_complete` - 58 variants, unique names, both
  stages present, the hashes and the metadata filled in;
- `a_variant_is_found_by_its_name` - the lookup finds `brush_solid` and misses
  an unknown name;
- `the_variant_name_matches_the_feature_convention` - the naming convention of
  the GL backend.

121 tests pass with the `vulkan` feature, 114 without it.

#### The renderer asks for variants that exist

The embedded set is the GLES feature set (`GLES | ADVANCED_BLEND_EQUATION |
DUAL_SOURCE_BLENDING | DEBUG`), so the renderer had to be aligned with it:

- `get_shader_feature_flags` maps `ShaderLanguage::Spirv` to the GLES flags
  instead of the GL flags, so the renderer asks for the texture 2D variants
  and not for the texture rectangle ones;
- `has_platform_support` reports no texture rectangle support for the Vulkan
  backend, because the embedded variants have none;
- dithering is off for the Vulkan backend. The dithering variant is not part
  of the embedded set yet, so the renderer must not ask for one, and the
  dither matrix texture is not created either. Embedding the variant is a
  one-line change to the variant matrix, but it changes the audited matrix as
  well, so it is not done together with this milestone.

Embedding a superset of the variants the renderer asks for is fine; asking for
a variant that is not embedded is not.

### P3.2a - the SPIR-V portability spike (done)

#### What was built

A new binary, `vulkan-smoke/src/bin/portability.rs`, takes every embedded
variant and, for every requested backend, turns it into a real render
pipeline:

- the modules are read from the build output directory
  (`target/debug/build/webrender-<hash>/out/spirv`), which the binary finds by
  itself;
- naga parses both stages with the same options wgpu uses
  (`adjust_coordinate_space: false`, `strict_capabilities: true`) and validates
  them;
- the vertex inputs are reflected from naga and turned into a vertex buffer
  layout, so each shader is compiled with the attributes it really consumes
  (2 to 16 inputs, depending on the shader);
- the bind group layout is the WebRender contract: one group, the uniform at
  binding 0, the textures at 1..=11 and the samplers at texture binding + 64;
- the shader modules and the pipeline are created inside a validation error
  scope, and the pipeline creation is wrapped in `catch_unwind` because wgpu
  panics on a pipeline validation error.

The spike runs on a 64 MiB stack thread: naga's validator recurses over the
expression tree and overflows the 1 MiB Windows main thread stack on the
larger shaders. Because the workspace `dev` profile sets `panic = "abort"`, a
`spike` profile with `panic = "unwind"` was added for this binary.

Two extras make the result trustworthy:

- the raw SPIR-V is scanned for its fragment output variables, so a lost second
  blend source cannot hide behind a successful pipeline creation;
- `--verbose` prints the reflected inputs and outputs of every variant, and
  `--dump-hlsl <variant>` prints the HLSL naga generates for it.

#### Result

On an NVIDIA GeForce RTX 5060 Ti:

| backend | compiler | pipelines created |
| --- | --- | --- |
| Vulkan | SPIR-V passthrough | 58/58 |
| DX12 | DXC (shader model 6.x) | 58/58 |
| DX12 | FXC (shader model 5.1 fallback) | 56/58 |

The dual source blending variants work on both backends. naga's SPIR-V front
end maps the second output of the `DUAL_SOURCE_BLENDING` variants to
`blend_src 1` on the same location as the colour output, which is exactly the
model wgpu expects: one colour target plus blend factors that reference the
second source (`BlendFactor::Src1`, `OneMinusSrc1`, `Src1Alpha`,
`OneMinusSrc1Alpha`). The feature `DUAL_SOURCE_BLENDING` was available on both
adapters.

The matrix varying shaders (`brush_blend`, `brush_blend_ALPHA_PASS`) are the
two that fail with FXC. The failure is an internal error of the old compiler,
not invalid HLSL:

```
FXC D3DCompile error (Unspecified error (0x80004005)): ...(97,12-85):
warning X3556: integer divides may be much slower, try using uints if possible.
internal error: compilation aborted unexpectedly
```

The offending construct is naga's safe integer division helper, which the
WebRender GPU buffer helpers need:

```hlsl
uint naga_div(uint lhs, uint rhs) {
    return lhs / (rhs == 0u ? 1u : rhs);
}
```

The same HLSL compiles with DXC, and DXC is what wgpu uses whenever
`dxcompiler.dll` can be loaded. A DX12 backend therefore needs DXC for these
two variants; that is a property of the DX12 shader compiler, not of the
SPIR-V.

#### What this means for the port

- The embedded SPIR-V is portable: naga translates it to HLSL and the driver
  compiles it, on a backend that is not Vulkan, without changes to the
  modules.
- The shader module cache and the pipeline cache can be keyed by the variant
  name alone, plus the pipeline state, because the translation is deterministic
  per backend.
- The one thing that is backend specific so far is the DX12 shader compiler:
  the DX12 backend must have DXC available, or the two matrix varying
  variants have to be reworked to avoid integer division.

### P3.2.6 - the neutral program identity and the shader module cache (done)

#### Identity is backend-neutral

`device/resources.rs` now has `ProgramIdentity`: the base file name plus the
sorted feature names, the same convention the build uses for the variants it
embeds and the GL backend uses for its full shader name. The identity is what
a backend keys its caches by, and it says nothing about pipeline state: vertex
layout, blend state, target formats and sample count are properties of a draw,
so one program can feed several pipelines.

`Program` now carries that identity in every case. It is the neutral part of a
program; it does not name a GL object nor a wgpu handle.

#### The payloads are alternatives

The program state is split per backend:

- `GLProgramState` (in `device/gl.rs`) holds the GL program object, its uniform
  locations and the `ProgramSourceInfo` the GL backend needs to compile and
  link. It is the only place the GL-specific source and lifecycle state lives.
- `WgpuProgram` (in `device/wgpu.rs`) holds the variant name and a reference to
  the shared shader modules.
- `Program` keeps `gl: Option<GLProgramState>` and an optional `wgpu` payload;
  exactly one of them is present.

The GL behaviour is unchanged: creation, linking, binding and deletion run the
same GL calls in the same order, and `Drop` still asserts that the GL program id
was zeroed by `delete_program`. A program without a GL payload drops cleanly,
which is what lets a backend with no GL context create and destroy programs.

#### Modules are cached, programs reference them

`WgpuDevice` owns a `shader_modules` table keyed by variant name. The first
program of a variant loads the embedded artifacts into wgpu shader modules; the
modules are created once and shared through an `Arc`. Deleting a program drops
only that program's reference, so deleting one program cannot invalidate
another program's shader.

This is deliberately separate from a render-pipeline cache, which does not
exist yet: a pipeline is built from a program plus pipeline state, and one
program can produce several pipelines. The module cache is keyed by identity;
the future pipeline cache will be keyed by identity plus pipeline state.

#### Interface revision 3

Revision 3 is required because `Program` changed shape and gained
`ProgramIdentity`. No `DeviceApi` signature changed: `create_program`,
`link_program`, `bind_program` and `delete_program` take and return the same
types as before.

The frozen surface (the bytes of `device/traits.rs` followed by the bytes of
`device/resources.rs`, as stored on disk) now hashes to
`C290F72956EC8343202537C054A945BF6A7DF464DF8957793F861C7B9D3E2D76`. The
revision 2 digest was
`AF1FADF6112014227361D4708A0C807AA9A8CC978D1F5556AE236E8C31723328`.

#### Verification

- `cargo test -p webrender --features vulkan --lib`: 128 passed. The new cases
  cover the identity naming convention, order independence, a program without a
  GL payload dropping cleanly, a program being created and deleted without a GL
  context, two programs of one variant sharing their modules (including after
  one is deleted), and an unknown variant reporting a compilation error.
- `cargo test -p webrender --lib` (GL-only build): 117 passed.
- GL path: the program-related calls in `device/gl.rs` are unchanged except for
  reaching the state through the GL payload.

#### What is still missing in P3

- Render pipelines: `link_program` on the Vulkan backend still reports that
  pipeline creation is the next step.
- Vertex streams and draws.
- Staged uploads and asynchronous readback.
- Blits and the external texture path.
- The backend is not selected by the renderer yet; that happens with the
  Servo-side `RenderingContext` in P4.

### P3.2.7 - render pipeline creation and the pipeline cache (done)

#### The pipeline is not the program

A GL program *is* the pipeline: the blend state, the depth test and the target
format are device state that is set around a draw. On wgpu they are baked into
an immutable render pipeline, so one program can need several pipelines. The
backend therefore keeps the two apart:

- the program identifies a shader variant and owns nothing but a reference to
  its (cached) shader modules;
- a render pipeline is created from a program identity plus the pipeline state,
  is immutable, and lives in a device-owned cache.

`link_program` on this backend has no link step; it makes the shader modules
ready and marks the program initialized. The pipeline itself is created at draw
time, which is where the target format and blend state are known.

#### The cache key is explicit and complete

`PipelineKey` is the cache key. Two draws share a pipeline only when every
field matches:

- the shader variant (`ProgramIdentity`, which also selects the modules);
- the vertex buffers, by slot: array stride, step mode and the
  `(location, format, offset)` of each attribute;
- the primitive state: topology, cull mode, front face, polygon mode;
- the single colour target: format, blend state and colour write mask;
- the depth attachment: format, write flag and compare function;
- multisampling: sample count and alpha to coverage.

Draw parameters (viewport, scissor, bound resources, vertex and index buffers)
are deliberately *not* in the key: they are set per draw and do not change
pipeline compatibility. WebRender always uses triangle lists, no culling and a
fill polygon mode today, but those fields are still in the key so that a future
draw that changes one of them cannot silently reuse a mismatched pipeline.

`PipelineKey::new` takes the neutral `VertexDescriptor` (mapping
`VertexAttributeKind` and its count to a `wgpu::VertexFormat`) and a neutral
`ImageFormat` for the colour target; the depth format is the backend's
`Depth24Plus`. The `api::BlendMode` to `wgpu::BlendState` mapping (including
which modes need the second blend source) belongs to the draw path, so the
description carries a `wgpu::BlendState` for now.

#### Failure cannot poison the cache

wgpu reports pipeline validation errors through its error handling rather than
by returning one, and can panic. Creation therefore runs inside both an error
scope (which captures the error) and `catch_unwind` (in case a backend panics
before the scope sees it). Only `(created, no error)` inserts a cache entry, so
a rejected description leaves the cache untouched; the next valid request still
works. The invalid case is covered by a test that requests a two-sample
pipeline and then confirms a valid one can still be created.

#### A constraint the vertex streams have to respect

wgpu requires every `array_stride` to be a multiple of four, which GL does not.
The brush quad position is `Unorm8x2`, a two byte stride, so the vertex data
has to be padded when the vertex streams are wired in P3.3. This is a property
of the buffer contents, not of the cache key, and it is recorded here because
it was found while testing the key. The pipeline tests use a four byte aligned
layout for now.

The pipeline descriptor also passes `layout: None` (wgpu derives the bind group
layout from the shaders). The explicit WebRender bind group layout (uniform at
0, textures at 1..=11, samplers at texture binding + 64) arrives with the draw
path.

#### Verification

- `cargo test -p webrender --features vulkan --lib`: 134 passed. The new cases
  cover a cache hit for an identical description, a distinct pipeline for every
  changed key field, two programs of one variant using different pipelines,
  deleting one program leaving the other program's pipelines and modules intact,
  a rejected description not poisoning the cache, and a program linking without
  a GL context.
- `cargo test -p webrender --lib` (GL-only build): 117 passed.
- No `DeviceApi` signature changed, so the frozen surface stays at revision 3
  and the digest is unchanged.

#### What is still missing in P3

- Vertex streams and draws: nothing creates a pipeline yet, because the draw
  path is what knows the target format, the blend state and the vertex buffers.
- The `api::BlendMode` to `wgpu::BlendState` mapping, and the padded vertex
  data the stride alignment needs.
- Staged uploads and asynchronous readback.
- Blits and the external texture path.
- The backend is not selected by the renderer yet; that happens with the
  Servo-side `RenderingContext` in P4.

### P3.3a - vertex streams (done)

#### The physical layout is not the packed one

The renderer uploads the same tightly packed vertex bytes the GL backend
consumes, and the interpolation of that data is a fact about the shader: the
brush quad position is `Unorm8x2`, a two byte attribute. wgpu will not accept
that layout as-is. It requires

- every attribute offset to be a multiple of `min(format size, 4)`, and
- every element stride to be a multiple of four.

GL packs the attributes tightly, so neither holds in general: the quad stream
has a two byte stride, and a colour that follows a two byte position sits at
offset two, which a four byte format may not. The fix is in the *layout*, not
in the data: the attribute formats are preserved (`Unorm8x2` stays
`Unorm8x2`), each attribute is moved to its aligned offset, and the stride is
padded up to a multiple of four.

`pipeline_buffers` computes that physical layout once per descriptor. The same
function feeds the pipeline key, so a pipeline and the buffers it reads can
never disagree about the layout.

#### Uploads are repacked, producers are untouched

The renderer keeps calling `update_vertex_positions`, `update_vertex_instances`
and `update_vertex_indices` with packed bytes. When the packed layout is already
physical (the common case for instance data, whose attributes are all four byte
aligned) the bytes are written straight through. Otherwise the backend walks
each element and copies every attribute to its physical offset, zeroing the
padding: `repack_stream`. The instance path also expands each instance when the
renderer asks for it (`repeat`), which is how non-instanced drawing reuses the
instanced layout.

`queue.write_buffer` itself requires the write size to be a multiple of four,
so a short tail is padded past every element the layout reads.

#### The device owns the buffers

The neutral interface updates an array through a shared reference
(`&VertexArray`), so the buffers cannot live in the handle: they live in the
device, keyed by a token, and the handle carries only that token. `bind`
records the token; a draw will read the buffers through it, so a buffer that
grows after a bind is still seen by the next draw. Buffers are created on the
first upload and recreated only when the data outgrows them.

An array created from another array's geometry shares the vertex and index
buffers (the handles are cloned, so both read the same storage) and owns only
its instance buffer, exactly like the GL VAO.

#### Interface revision 4

`VertexArray` gained the second backend's storage, the same way `Texture` did
in revision 2; the handle now carries an identity rather than living only in the
GL payload. No `DeviceApi` signature changed.

The frozen surface (the bytes of `device/traits.rs` followed by the bytes of
`device/resources.rs`, as stored on disk) now hashes to
`5A0A55953854258063D3821BBBE4AE58B08D073AF347CA8D42E500D270DF5F92`. The
revision 3 digest was
`C290F72956EC8343202537C054A945BF6A7DF464DF8957793F861C7B9D3E2D76`.

#### Verification

- `cargo test -p webrender --features vulkan --lib`: 145 passed. The new cases
  cover the padded quad stride, the aligned offsets of a packed descriptor, the
  packed to physical byte mapping of positions and of a descriptor whose second
  attribute is unaligned, instance repetition and padding, an index round trip,
  shared geometry, buffer growth, and deletion.
- `every_physical_layout_respects_wgpu_alignment` checks the exact rule wgpu
  enforces (`offset % min(size, 4) == 0`, `stride % 4 == 0`) for three
  descriptors.
- `a_pipeline_accepts_the_padded_quad_layout` creates a real pipeline from the
  primitive layout: the stride-2 layout was rejected by wgpu in P3.2.7, and the
  padded stride-4 layout is accepted, which is the end-to-end proof that the
  padding is correct.
- `cargo test -p webrender --lib` (GL-only build): 117 passed; the GL VAO path
  is unchanged apart from constructing the neutral handle's empty Vulkan payload.

#### What is still missing in P3.3

- Draws: nothing binds the buffers yet. `bind_vertex_array` records the array
  and the draw methods are still empty; the bind group layout and the actual
  draw calls are P3.3c.
- The `api::BlendMode` to `wgpu::BlendState` mapping (P3.3b).
- An instance divisor greater than one has no wgpu step mode. WebRender uses
  one everywhere, so only zero (per vertex) and one (per instance) are
  distinguished; a larger value is stored but not expressed.

### P3.3b - the blend state mapping (done)

#### An exact translation of the GL state

On GL a blend mode is device state: a pair of source/destination factors for
colour and for alpha, plus an equation. On wgpu it is part of the immutable
pipeline. The backend now translates each neutral `set_blend_mode_*` method
into the exact `wgpu::BlendState` the GL backend would set, and the draw path
puts that state in the pipeline key, so a different mode selects a different
cached pipeline instead of changing an existing one.

The translation (`FixedBlendMode::blend_state`) is one variant per neutral
method:

| mode | colour factors | alpha factors | colour equation |
| --- | --- | --- | --- |
| alpha | `SrcAlpha`, `OneMinusSrcAlpha` | `One`, `OneMinusSrcAlpha` | Add |
| premultiplied alpha | `One`, `OneMinusSrcAlpha` | `One`, `OneMinusSrcAlpha` | Add |
| premultiplied dest out | `Zero`, `OneMinusSrcAlpha` | `Zero`, `OneMinusSrcAlpha` | Add |
| multiply | `Zero`, `Src` | `Zero`, `SrcAlpha` | Add |
| subpixel pass 0 | `Zero`, `OneMinusSrc` | `Zero`, `OneMinusSrcAlpha` | Add |
| subpixel pass 1 | `One`, `One` | `One`, `One` | Add |
| subpixel dual source | `One`, `OneMinusSrc1` | `One`, `OneMinusSrc1Alpha` | Add |
| multiply dual source | `OneMinusDstAlpha`, `OneMinusSrc1` | `One`, `OneMinusSrcAlpha` | Add |
| screen | `One`, `OneMinusSrc` | `One`, `OneMinusSrcAlpha` | Add |
| plus lighter | `One`, `One` | `One`, `One` | Add |
| exclusion | `OneMinusDst`, `OneMinusSrc` | `One`, `OneMinusSrcAlpha` | Add |
| show overdraw | `One`, `OneMinusSrcAlpha` | `One`, `OneMinusSrcAlpha` | Add |
| max | `One`, `One` | `One`, `One` | Max |
| min | `One`, `One` | `One`, `One` | Min |

The alpha equation is always `Add`, matching the GL backend. `show overdraw`
and `premultiplied alpha` have the same factors in GL, so they share one cache
entry. The GL default factors (`One`, `Zero`) are kept as `Replace`: GL leaves
them in place when blending is enabled before a mode is selected, and `Replace`
is exactly what that computes.

#### The fallback decision is not in the backend

Whether an operation needs the `brush_mix_blend` shader is a renderer decision,
not a blend-state translation. `BlendMode::from_mix_blend_mode` asks for the
capabilities and returns `None` when no fixed-function form exists; the renderer
then builds a `MixBlend` batch. The backend reports
`supports_advanced_blend_equation: false`, so on Vulkan the CSS modes without an
exact formulation (overlay, darken, lighten, colour dodge/burn, hard/soft light,
difference, hue, saturation, colour, luminosity) take the shader path, while
screen, exclusion, plus-lighter and multiply (via dual source) use blend state.

`set_blend_mode_advanced` records the mode instead of blending with a different
equation: building a pipeline from that state returns an explicit error with the
mode's name. It is unreachable while the capability gate holds, and if the gate
were bypassed it would fail loudly rather than render differently.

#### Dual source

The `Src1*` factors are preserved. wgpu enforces two constraints that the tests
verify rather than assume:

- a blend state that reads the second source needs the
  `DUAL_SOURCE_BLENDING` feature, which the backend checks before creating the
  pipeline (`check_blend`), and
- the fragment shader must declare a second output. A single-output shader with
  `Src1*` factors is rejected by wgpu, so `brush_solid` cannot be given a
  dual-source state; the test asserts that rejection.

A dual-output shader with the dual-source states is created and drawn by the
pixel test below, so dual-source blending is validated on this adapter.

Finding: the real WebRender dual-source variants cannot be turned into a
pipeline through the automatic layout. Both stages use group 0, binding 1 with
different types, and wgpu's derived layout requires them to agree:
"Derived bind group layout type is not consistent between stages". They need the
explicit bind group layout that P3.3c introduces. The P3.2a spike already
created every variant, dual-source ones included, with an explicit layout on
this adapter, so this is a known gap in the pipeline path rather than an
adapter limitation.

#### No blending and isolated groups

`BlendMode::None` reaches the backend as `set_blend(false)`; the pipeline then
has no blend state and writes its output directly. `PremultipliedDestOut`, which
the renderer uses for isolated-group "destination out", is translated exactly
(`Zero`, `OneMinusSrcAlpha`), so it is not approximated.

#### Verification

- `cargo test -p webrender --features vulkan --lib`: 155 passed. The new cases
  are a table-driven check of every mode's factors and equations, a check that
  only the two dual-source modes read the second source, the device state
  transitions (disabled, fixed, advanced), the advanced-equation error, the
  dual-source capability check, a pipeline for every fixed-function mode, the
  rejection of a dual-source state on a single-output shader, a distinct cached
  pipeline for a changed mode, and a shared pipeline for modes with identical
  factors.
- `blend_pixels_match_the_expected_arithmetic` renders a full-screen triangle of
  opaque red over opaque blue for all 15 states, including the two dual-source
  ones (with a dual-output shader), and compares the centre pixel. The inputs and
  the expected results use fully saturated channels, so every expected value is
  exactly 0 or 255 and the test needs no tolerance; it checks real GPU blend
  arithmetic, not a CPU model.
- `mix_blend_modes_without_advanced_blending_use_the_shader_path` pins the
  renderer-side fallback for the capability profile the backend reports.
- `cargo test -p webrender --lib` (GL-only build): 118 passed.
- No `DeviceApi` signature changed, so the frozen surface stays at revision 4
  and the digest is unchanged.

#### What is still missing in P3.3

- The draw path: `set_blend_mode_*` now records the state, but no draw consumes
  it yet. P3.3c builds the pipeline key from `current_blend()` together with the
  program, the vertex layout and the target format.
- The explicit bind group layout, which the dual-source variants require.
- Real-shader blend verification: the pixel test uses a purpose-built shader;
  the WebRender shaders are exercised in P3.3d together with the regression gate.

### P3.3c - the explicit bind group layout and the first draws (done)

#### The layout is the established contract, spelled out

The backend now owns one bind group layout and one pipeline layout, built once
when the device is created:

| binding | resource | type |
| --- | --- | --- |
| 0 | `WRUniforms` (`uTransform`) | uniform, vertex and fragment, min 64 bytes |
| 1..3 | `sColor0`..`sColor2` | filterable float texture |
| 4 | `sGpuBufferF` | `RGBAF32` data: float texture, **not** filterable |
| 5 | `sGpuBufferI` | `RGBAI32` data: signed integer texture |
| 6 | `sPrimitiveHeadersF` | `RGBAF32` data: float texture, not filterable |
| 7 | `sPrimitiveHeadersI` | `RGBAI32` data: signed integer texture |
| 8 | `sClipMask` | filterable float texture |
| 9 | `sDither` | filterable float texture |
| 10 | `sRenderTasks` | `RGBAF32` data: float texture, not filterable |
| 11 | `sTransformPalette` | `RGBAF32` data: float texture, not filterable |
| 65..75 | samplers | `Filtering` for 1..3/8/9, `NonFiltering` for the data slots |

Every pipeline is created with `layout: Some(...)`. With the automatic layout
the two stages disagreed about the type of group 0 binding 1, which is why the
dual-source variants could not be created in P3.3b; with the explicit layout
**all 58 embedded variants create a pipeline**, dual-source ones with a
dual-source blend state.

#### The vertex interface had to be corrected

Creating all 58 pipelines exposed two real interface problems, both invisible
to GL because it binds attributes by name:

1. **The locations are not the descriptor order.** GLSL assigns locations after
   optimisation, and for several shaders (composite, line decoration, svg
   filter, blur) they do not follow the order the renderer packs its attributes
   in. The build now reflects the `(name, location)` pair of every vertex input
   out of the vertex module and embeds it in the variant table
   (`ShaderVariant::vertex_inputs`); the backend maps the descriptor's
   attributes by name. Descriptor attributes the shader does not declare are
   kept in the layout (their data is packed with the rest) at locations past
   the declared ones, so they can never collide.
2. **Some shaders declare inputs they never read.** The common primitive
   inputs are declared by every shader that includes `prim_shared.glsl`;
   `cs_blur`, for instance, declares `aData` and never uses it. GL leaves an
   unprovided attribute at its default, but wgpu requires the pipeline to
   provide every declared input. A small SPIR-V patch drops located inputs no
   instruction refers to (`spirv_patch::remove_unused_inputs`, part of the
   module hash through `PATCH_VERSION = 3`). The corpus and the build apply the
   same patch: the modules stay byte-identical (checked on `brush_blend`,
   `cs_blur_COLOR_TARGET` and `composite_TEXTURE_2D`), and the refreshed audit
   is 58/58 `ok_mechanical` and 58/58 naga-valid.

One format needed a translation: the neutral `U16` attributes
(`aFilterKind`, `aFilterInputCount`) are declared as `int` by the shader.
WebGPU requires the binding format's shader type to match exactly, so they map
to the signed 16 bit format; the bytes are the same and the values are small.

#### The draw path

A draw (`draw_indexed_triangles[_instanced]`) now:

1. takes the bound program (its modules and physical vertex layout), the bound
   vertex array's buffers and index kind, the bound draw target's format, and
   the current blend state;
2. looks the pipeline up in the cache (creating it on a miss) and builds the
   bind group from the bound textures, with the 1x1 stand-in views and nearest
   samplers filling unbound slots;
3. records one render pass with `Load`/`Store` (a clear is its own pass, so the
   contents survive), sets the pipeline, the bind group, the vertex buffers at
   slots 0 and 1 and the index buffer, and issues the indexed instanced draw.

`set_uniforms` writes the 64 byte `uTransform` block into a device-owned uniform
buffer; every draw's bind group reads the current contents. Each draw is
submitted on its own for now; batching the passes of a frame is a later
optimisation. The debug overlay's non-indexed points and lines are still not
drawn.

#### Verification

- `cargo test -p webrender --features vulkan --lib`: 159 passed. Beyond the
  earlier tests:
  - `every_embedded_variant_creates_a_pipeline_with_the_explicit_layout` builds
    a pipeline for all 58 variants with the real renderer descriptors;
  - `a_solid_rectangle_renders_with_the_expected_orientation` draws a red
    quadrant and checks the other three are untouched, which pins the vertex
    transform direction, the channel order and the framebuffer orientation;
  - `a_textured_quad_samples_with_nearest_and_linear` draws a 2x2 texture and
    checks all four texels for both filters (a 2x2 target makes every pixel
    centre a texel centre, so the values are exact);
  - `repeated_draws_and_target_resizes_stay_valid` draws into targets of 4, 8,
    16, 8, 4 and 12 pixels, checking the whole target each time.
- `cargo test -p webrender --lib` (GL-only build): 118 passed.
- No `DeviceApi` signature changed, so the frozen surface stays at revision 4
  and the digest is unchanged.

#### What is still missing in P3.3

- The renderer does not select this backend yet (P4), so the draw path is
  exercised by the tests rather than by WebRender frames. In particular a
  successful pipeline proves the layout is compatible; it does not prove the
  renderer's bind groups, buffer contents and uniforms are, which is what P3.3d
  has to establish.
- The debug overlay's non-indexed points and lines.
- Batching a frame's draws into fewer render passes.
- Staged uploads, asynchronous readbacks, blits and the external texture path.

### P3.3d - renderer integration (in progress)

#### Gate 1a: the renderer runs on the wgpu device (done)

The renderer used to be constructed only around the GL `Device`. It now has a
backend-injected entry point:

- `create_webrender_instance_with_device(device: Box<dyn DeviceApi>, ...)` takes
  an already created device; `create_webrender_instance` builds the GL device
  and delegates to it, so the public API is unchanged and the whole setup after
  device creation is expressed in terms of the neutral interface;
- the wgpu backend grows the pieces that a real frame needs:
  - `create_gpu_profiler` returns a disabled profiler (a new
    `GpuProfiler::disabled()` that never issues a GL query) instead of
    panicking, so the renderer can start;
  - `max_depth_ids`/`ortho_near_plane`/`ortho_far_plane` report a 24-bit depth
    range like the GL backend (`1 << (24 - 2)`), which the z-buffer id
    generator requires;
  - `DrawTarget::Default` is realised as a device-owned offscreen RGBA8 texture
    matching the requested size (a headless stand-in for the platform
    framebuffer), so the main composite pass has a target and `read_pixels_into`
    can read it back.

A scene built with `RenderApi` (one `set_display_list` + `generate_frame` with
`present = true`) now runs the full pipeline: scene build, shader selection,
frame build, passes, and the composite draw into the default target. The frame
is published, `Renderer::render` returns `Ok`, and the background clear reaches
the readback, which is asserted by
`the_renderer_runs_a_frame_on_the_vulkan_device`.

Three integration facts were verified along the way and are worth recording:

- `generate_frame`'s `present` flag must be `true`; with `false` the renderer
  skips compositing altogether (`render_impl` sets `device_size = None`);
- the notification fires after the result message is queued, so `update()` must
  run once more before `render()` sees the document;
- the renderer needs a non-zero `max_depth_ids` even for a flat scene.



#### Gate 1b: four findings, and the frame now renders

Tracing one rectangle from frame construction to the draws produced four
findings. Three are fixed; the fourth is recorded as the next step.

**1. Renderer texture slots are not shader bindings (fixed).** The renderer
numbers its `TextureSlot`s itself, in a different, 0-based order than the
shader bindings:

| sampler | `TextureSlot` | shader binding |
| --- | --- | --- |
| `sColor0`..`sColor2` | 0..2 | 1..3 |
| `sTransformPalette` | 3 | 11 |
| `sRenderTasks` | 4 | 10 |
| `sDither` | 5 | 9 |
| `sPrimitiveHeadersF` | 6 | 6 |
| `sPrimitiveHeadersI` | 7 | 7 |
| `sClipMask` | 8 | 8 |
| `sGpuBufferF` | 9 | 4 |
| `sGpuBufferI` | 10 | 5 |

On GL this never matters: `bind_shader_samplers` writes the slot number into the
sampler uniform. The backend was treating the slot as the binding, which failed
bind-group validation as soon as a real frame bound `sGpuBufferI` (an `RGBAI32`
texture) at slot 10, where the layout expects `sRenderTasks` (`RGBAF32`).

`bind_samplers`/`bind_shader_samplers` were no-ops; they now record the
renderer's `name -> TextureSlot` list, and the bind group resolves each
contract binding through the name that is bound to it.

**2. Most small tiles are not rasterized at all (expected behaviour).** A tile
with one opaque primitive and an opaque backdrop becomes a
`TileSurface::Color`: there is no render task, no pass target, and the composite
draws a flat colour. The integration scene therefore uses two rectangles, which
forces a texture surface and the rasterization path.

**3. GL and Vulkan disagree about clip-space Y (fixed).** With rasterization
running, the tile texture received the rectangle in its *bottom* rows
(`bbox (0,480)..(31,511)` of a 1024x512 tile), the composite sampled the wrong
region, and the final target showed only the clear colour.

WebRender's projections, including the offscreen ones, are written for GL,
where NDC +y is the top of the window. On Vulkan and WebGPU, NDC +y is the
bottom of the framebuffer. The backend now flips the y row of every projection
it uploads, in `clip_space_matrix` (`device/wgpu.rs`), which `set_uniforms`
calls. This is the same class of difference that naga's
`adjust_coordinate_space` handles for GLSL front ends; WebRender's shaders are
authored for GL, so the flip belongs at the projection boundary. The depth
range is the same kind of difference and is converted in the same place, see
finding 4.

After the flip the tile contains the rectangle at `bbox (0,0)..(31,31)` and the
composite reproduces it in the default target. The two device-level draw tests
that asserted orientation were updated to the backend's convention (a quad
authored in NDC y = 0..1 lands in the bottom half; a texture's rows swap).

**4. Only one primitive of the tile is rasterized (fixed).** The draw path was
instrumented at both ends and is correct:

- upload: 32 bytes, packed stride 16 = physical stride 16, step mode `Instance`,
  one attribute `(location 1, Sint32x4, offset 0)`;
- pipeline: slot 0 `(Vertex, stride 4, aPosition Unorm8x2 at location 0)`,
  slot 1 `(Instance, stride 16, aData Sint32x4 at location 1, offset 0)`;
- draw: indices `0..6`, base vertex 0, instances `0..2`, instance buffer 32 bytes.

So two instances are uploaded, two are drawn, and the pipeline consumes them as
per-instance data. The GPU buffer texture was also read back; both primitive
records are present and correct:

| texel | contents |
| --- | --- |
| 4 | bounds `(0,0)-(32,32)` |
| 5 | clip `(0,0)-(64,64)` |
| 8 | colour red |
| 9 | bounds `(32,32)-(64,64)` |
| 10 | clip `(0,0)-(64,64)` |
| 13 | colour green |

`aData.y` is the texel index into `sGpuBufferF`, so the addresses map exactly as
the shader expects. The instance data and the float GPU buffer contents are
sound.

The integer GPU buffer is not empty either: the headers of the two primitives
are at texel 0 and texel 1, and they differ in exactly one field, the z id:

| texel | transform id | z id | pattern input |
| --- | --- | --- | --- |
| 0 | 0 | 0 | `(0, 0)` |
| 1 | 0 | 1 | `(0, 0)` |

That is the whole difference between the primitive that rasterizes and the one
that does not, and it is a clip space range problem rather than a data problem.

**The cause: GL and Vulkan disagree about the clip space depth range.** GL's
clip space z runs from `-1` to `1`, and the viewport maps it onto the window
depth range `0..1`. Vulkan and WebGPU use the clip space z range `0..1`
directly. WebRender's orthographic projection is built for GL and maps its z
ids onto `[-1, 1]`:

```
near = -max_depth_ids = -(1 << 22)      far = max_depth_ids - 1 = (1 << 22) - 1
tz = -(far + near) / (far - near) = +1 / (2^23 - 1)
m33 = -2 / (far - near) = -2 / (2^23 - 1)
z_clip = m33 * z_id + tz
```

which gives

| z id | GL clip space z | GL window depth | Vulkan clip space z |
| --- | --- | --- | --- |
| 0 | `+1.19e-7` | `0.5` | `+1.19e-7` |
| 1 | `-1.19e-7` | `0.4999999` | `-1.19e-7` |
| 2 | `-3.58e-7` | `0.4999998` | `-3.58e-7` |

The primitive with the z id `0` ends up just inside the Vulkan clip volume and
is drawn; every primitive with a z id of one or more ends up with a negative
clip space z, which is outside the `0..1` range Vulkan and WebGPU clip
against, so the whole primitive is discarded before it reaches the framebuffer.
That is exactly the observed behaviour: the first primitive of the tile draws,
the second one does not, and swapping the primitive records does not change
which one draws, because the z id travels with the header, not with the float
record.

**The fix: convert the depth range with the projection.** The backend already
converts the y axis of every projection, because GL and Vulkan disagree about
the direction of the framebuffer's y axis. The depth range is the same kind of
difference, so it is converted in the same place: `clip_space_matrix` in
`device/wgpu.rs` negates the y row of the projection and rescales the z row
from `[-1, 1]` to `[0, 1]`, that is `z' = (z + w) / 2`. The result is the depth
GL would have produced, so the relative order of the primitives is unchanged and
a depth buffer can be added later without changing the projections.

The conversion is a clip space convention change, not a behaviour change: it
happens where the projection enters the backend, it does not touch the frozen
`DeviceApi`, and it is covered by two unit tests that compare the converted
depth against GL's window depth.


#### Gate 2: textured images (done)

The renderer uploads an image into the texture cache, allocates a texture cache
target, binds the texture to the `sColor0` slot of the brush shader and samples
it in the quad shader. The first renderer-level image test failed with a colour
that was a blend of two texels at the seam between them, and the investigation
produced two findings.

**1. The renderer asks for a linear filter, and the backend gives it one (the
test expectation was wrong).** The renderer picks the filter when it creates the
texture: an image with `ImageRendering::Auto` gets `TextureFilter::Linear`,
while the picture cache textures use `TextureFilter::Nearest`. The backend maps
`Nearest` to a nearest sampler and `Linear`/`Trilinear` to a linear sampler, so
the value at the seam is the average of the two neighbouring texels, exactly as
on GL. The backend was right and the expectation was wrong.

A renderer-level test that wants exact texel values therefore has to ask for
`ImageRendering::Pixelated`, which makes the renderer request the nearest
sampler. `the_renderer_draws_a_textured_image` does that: it uploads a 2x2
image and checks the four texels as exact 16x16 blocks.

**2. `Trilinear` is not really trilinear (a gap).** The backend has no
mipmaps, so `TextureFilter::Trilinear` maps to the same linear sampler as
`Linear`. A large image with mipmaps would be sampled without mip filtering,
which is not what GL produces. The gap is listed below; the images of the
current test scenes do not use it.

##### Gate 2 follow-up: the uniform values belong to the program

`the_renderer_replaces_the_content_of_a_textured_image` renders a scene twice:
the first frame draws a rectangle and an image, the second frame replaces the
content of the image. The second frame came out wrong: the rectangle was
painted over the whole 48x48 picture instead of its own 16x16, and the new
image content was not visible at all.

The quad data was not the cause. The primitive, the header, the instance, the
transform palette and the render task data of the rectangle were byte for byte
the same in both frames, and so were the scissor rectangle and the projection
of the picture cache target. The one input that differed was the uniform
buffer, and it held the projection of the *composite* shader of the first frame
(the 64x64 projection of the screen) instead of the projection of the picture
cache target (1024x512). The rectangle was therefore scaled by 1024/64 = 16,
covered the whole scissor rectangle, and pushed the image quad out of it.

The reason is how the renderer uploads uniforms. `Shader::bind` compares the
projection with the one it used last and only calls `set_uniforms` when it
changed, which is valid on GL, where every program keeps its own uniform state.
The Vulkan backend has a single uniform buffer for all programs, so the values
of another program were still in it.

The backend now keeps the uniform values of each program in its payload
(`WgpuProgram::uniforms`) and writes them into the shared buffer again when
the program is bound, the way a GL program keeps its own uniform state. The
renderer and the device interface are unchanged: the interface says the
uniforms are set for a program, and the backend now honours that.

#### Gate 3: the depth buffer (done)

GL resolves overlapping opaque primitives of a tile with the depth test: the
renderer enables `LessEqual` with depth writes, and the opaque instances of a
tile are drawn front to back (`OpaqueBatchList::finalize` reverses the instance
arrays for exactly that reason), so the nearer primitive is drawn first and the
depth test keeps the farther one from painting over it.

The Vulkan backend had no depth buffer at all: `enable_depth`,
`enable_depth_write` and `disable_depth_write` were no-ops, so where two
opaque primitives overlapped, the last one drawn won, which is the opposite of
what GL produces.

The depth buffer is implemented now:

- `WgpuRenderTarget` owns an optional `WgpuDepthAttachment`: a separate
  `Depth24Plus` texture with `RENDER_ATTACHMENT` usage. A Vulkan image can
  carry a colour and a depth aspect only in a combined format, and WebRender's
  colour targets are plain colour images, so the depth buffer is a texture of
  its own.
- The attachment is created when the renderer asks for it. `reuse_render_target`
  is called with `RenderTargetInfo { has_depth: true }` for the targets that
  have opaque batches, and `bind_draw_target` knows the `with_depth` flag of
  the draw; both create the attachment if the target does not have one yet.
- The depth state lives in two cells on the device, `depth_compare` and
  `depth_write`, because the renderer's `enable_depth`, `disable_depth` and
  `disable_depth_write` take `&self`. `DepthFunction::Always`, `Less` and
  `LessEqual` map onto the wgpu comparisons of the same name.
- The depth state is part of the pipeline state (`DepthDescription` to
  `DepthKey`), so a pipeline with a depth test is a different pipeline from one
  without, and the render pass carries the matching depth attachment. wgpu
  requires the two to agree: a pipeline with a depth state can only be used in
  a pass with a depth attachment of the same format, and a pass with a depth
  attachment needs a pipeline with one. A draw that asks for the depth test on
  a target without an attachment is reported as an error instead of silently
  drawing without the test.
- `clear_target` clears the depth to the value the renderer asks for (1.0, the
  far plane) and restricts the colour clear to the requested rectangle, the
  way the GL backend restricts it with a scissor rectangle. The clear
  rectangle was ignored before, which was a separate fidelity gap.

  The rectangle cannot be honoured by the clear operation itself: in WebGPU a
  clear always covers the whole attachment, the scissor rectangle does not
  restrict it (wgpu starts a Vulkan render pass with the full attachment as
  the render area, and the clear happens before the scissor test). A clear of
  a rectangle is therefore a draw of a triangle that covers the whole target,
  with the scissor rectangle restricting the draw. The clear pipeline writes
  the colour without blending and leaves the depth buffer alone, so it cannot
  change the result of the draws that follow it. A clear of the whole target
  is still a load operation, which is the cheaper path.

  The depth clear always covers the whole depth buffer: a depth value cannot
  be written by a draw, and the renderer only asks for a depth clear of the
  whole target anyway.

The depth values need no change: the clip space conversion of finding 4 already
produces the depth GL would have produced, so the z ids keep their order and
the `LessEqual` test has the same outcome as on GL.

The regression is `the_renderer_keeps_the_nearer_primitive_in_front`: two
overlapping opaque rectangles, the second one nearer, and the overlap has to
show the colour of the nearer one. The test fails when the depth state is
removed from the pipeline, so it really exercises the depth buffer and not the
draw order.

The device has two regressions of its own for the parts the renderer does not
reach: `a_depth_buffer_rejects_the_farther_primitive` draws the nearer
primitive first and the farther one over it, and the farther one has to be
rejected; `a_clear_with_a_rectangle_only_clears_that_rectangle` clears a
quarter of a target and checks that the rest of the target keeps its old
colour.


#### The scissor of the draw path (done)

The renderer clips its tasks with a scissor rectangle, and the GL backend
restricts the draws to it with `GL_SCISSOR_TEST`. The Vulkan backend ignored
the scissor: `set_scissor_rect`, `enable_scissor` and `disable_scissor` were
no-ops, so a draw could paint outside the area its task owns.

The scissor is implemented now:

- The rectangle and the enabled flag live in two cells on the device, because
  the neutral interface sets them through methods that take `&self`.
- The rectangle is in the framebuffer space of the target, with the origin in
  the top left corner, which is the space the renderer passes it in
  (`draw_target.to_framebuffer_rect`). No flip is needed: the clip space
  conversion of finding 4 puts the top of the picture in the first row of the
  texture, and the wgpu scissor rectangle uses the same origin.
- Every draw sets the scissor rectangle of its render pass when the scissor
  test is enabled. The rectangle is clamped to the target, because wgpu
  rejects a scissor rectangle that reaches outside the attachment.

The regression is `a_draw_stays_inside_the_scissor_rectangle`: a draw that
covers the whole target with the scissor rectangle set to a quarter of it, and
the rest of the target has to keep its old colour. `a_scissor_clips_at_every_edge_of_the_target`
repeats that for the left, the right, the top and the bottom edge, because a
scissor that is off by one row is invisible in a single case.


#### The integer GPU buffer (closed)

The investigation of finding 4 showed that the integer GPU buffer was not the
cause of the missing second primitive: its two headers were at texel 0 and
texel 1 and differed in exactly one field, the z id. The cause was the clip
space depth range, which the clip space conversion of finding 4 fixed.

That was an observation, not a regression, so the integer path now has one of
its own. `an_integer_gpu_buffer_keeps_its_contents` uploads the two primitive
headers as an `RGBAI32` texture and reads them back: the headers have to come
back byte for byte, with the z id of the second primitive intact. The renderer
level test `the_renderer_rasterizes_the_second_primitive` covers the same path
end to end, because the second primitive only appears when the header, the
instance data and the depth agree.


#### The blit (done)

The renderer blits the texture of a child task into the tile of its parent
(`handle_blits`), and it blits the surface of a document into the picture cache
(`handle_surface`). The Vulkan backend had no blit at all: `blit_render_target`
and `blit_render_target_invert_y` panicked with `unimplemented!`, so those
paths ended the process.

The blit is implemented now:

- It is a draw, not a copy: the source rectangle is sampled with the filter
  the renderer asked for, the way the GL backend blits with
  `glBlitFramebuffer`. A copy cannot scale and cannot filter, and the
  renderer asks for a linear filter on most of its blits.
- The draw covers the destination rectangle and maps the source rectangle onto
  it. The rectangles are in the framebuffer space of their target, with the
  origin in the top left corner, which is the space the renderer passes them
  in.
- The uniform block of the blit holds the projection of the destination, the
  source rectangle, the size of the source and the destination rectangle. It
  is a uniform block of its own, so the blit cannot disturb the transform the
  renderer uploaded for the next draw.
- The destination rectangle is drawn with the projection of the destination,
  the same one the renderer uses for the draws into it.
- `blit_render_target_invert_y` is an ordinary blit here: the textures and the
  render targets of this backend have the same orientation, so the flip the GL
  backend needs (it stores its textures bottom up) is not needed.
- The source texture needs the `TEXTURE_BINDING` usage, because the blit
  samples it.

The regression is `a_blit_copies_a_rectangle_into_another_target`: a 2x2
source with four colours is blitted into a 4x4 destination, and every texel of
the source has to fill a 2x2 block of the destination. The blit has four more
regressions of its own:

- `a_blit_filters_the_source` blits a black and white source with a linear
  filter and checks the samples between the centres of the two texels, so a
  blit that scaled without interpolating would fail it;
- `a_blit_scales_the_source_down` does the same in the other direction, from a
  4x1 source into a 2x1 destination;
- `a_flipped_blit_keeps_the_orientation_of_the_source` pins the assumption
  behind `blit_render_target_invert_y`: the textures and the render targets of
  this backend have the same orientation, so the flip is not needed and the
  blit keeps the orientation of the source;
- `repeated_blits_between_render_targets_stay_valid` blits one target into
  another, then a third one into it, then the first one again, and checks that
  every blit used its own source.


#### Verification

- `cargo test -p webrender --features vulkan --lib`: 179 passed, none ignored.
  `the_renderer_runs_a_frame_on_the_vulkan_device` keeps checking device
  execution and readback through the clear colour,
  `the_renderer_rasterizes_a_solid_rectangle` keeps checking the red rectangle,
  and the new tests cover the second primitive:
  - `the_renderer_rasterizes_the_second_primitive` checks the green rectangle
    of the same tile, which is the primitive with the z id of one;
  - `the_renderer_rasterizes_primitives_of_different_sizes` renders two
    primitives with different colours and different sizes and checks both the
    pixels and the edges of the smaller one;
  - `the_renderer_draws_a_textured_image` uploads an image through the texture
    cache and checks its four texels as exact blocks;
  - `the_renderer_keeps_the_nearer_primitive_in_front` checks that the depth
    test keeps the nearer of two overlapping opaque primitives in front;
  - `two_instances_with_different_z_ids_are_both_rasterized` is the device
    level version of the same thing: two instances in one draw, with different
    rectangles, different colours and different z ids, both rasterized;
  - `a_depth_buffer_rejects_the_farther_primitive` is the device level check of
    the depth test itself: the nearer primitive is drawn first, the farther one
    over it, and the farther one has to be rejected;
  - `a_clear_with_a_rectangle_only_clears_that_rectangle` is the device level
    check of the clear rectangle: a quarter of the target is cleared and the
    rest has to keep its old colour;
  - `a_draw_stays_inside_the_scissor_rectangle` is the device level check of
    the scissor: a draw that covers the whole target stays inside the scissor
    rectangle;
  - `a_blit_copies_a_rectangle_into_another_target` is the device level check
    of the blit: a 2x2 source is blitted into a 4x4 destination and every texel
    fills a 2x2 block;
  - `a_blit_filters_the_source`, `a_blit_scales_the_source_down`,
    `a_flipped_blit_keeps_the_orientation_of_the_source` and
    `repeated_blits_between_render_targets_stay_valid` cover the filter, the
    downscale, the orientation and the bindings of the blit;
  - `a_colour_clear_leaves_the_depth_alone` draws a primitive, clears the
    colour and then draws a farther one: the farther one has to be rejected,
    which it only is when the colour clear left the depth alone;
  - `a_scissor_clips_at_every_edge_of_the_target` clips a draw at the left,
    the right, the top and the bottom edge of the target;
  - `an_integer_gpu_buffer_keeps_its_contents` uploads the two primitive
    headers as an integer texture and reads them back unchanged;
  - `the_clip_space_conversion_keeps_the_depth_inside_the_clip_volume` and
    `the_clip_space_conversion_mirrors_the_y_axis` check the conversion itself.
- `cargo test -p webrender --lib` (GL-only build): 118 passed.
- No new clippy warnings in the changed files; the same three pre-existing
  errors in `webrender_api` (`color.rs`, `font.rs`).
- The frozen device surface is untouched, so the digest stays at revision 4.

#### What is still missing

- `TextureFilter::Trilinear` maps to a linear sampler without mipmaps, so a
  large image with mipmaps is sampled differently than on GL.
- `invalidate_depth_target` is a no-op. It is a hint for tiled GPUs that can
  avoid writing the depth contents back to memory; keeping the contents is
  always correct, so this is a performance gap and not a correctness one.
- The depth attachment is one texture per render target and is not shared
  between targets of the same size, the way the GL backend shares its depth
  renderbuffers.
- The external texture path (video frames) and the asynchronous readback are
  not implemented; both report that fact instead of pretending to work.

#### What this means

Gate 1 is now solid in the sense that matters: the actual WebRender renderer
produces pixels on the Vulkan backend, through the picture cache, with the
renderer's own shaders, buffers, textures and uniforms, and every primitive of
a tile is rasterized. Gates 2 and 3 add textured images and the depth buffer,
and the scissor, the clear rectangle and the blit work like they do on GL.

The two things the last review asked for are in place:

- the two primitive renderer test (`the_renderer_rasterizes_the_second_primitive`)
  establishes that both primitives of a tile appear, and the integer GPU buffer
  that carries their headers has a regression of its own;
- textured images are done (gate 2): `the_renderer_draws_a_textured_image`
  uploads an image through the texture cache and checks its four texels.

What remains before gate 4 is feature expansion and the GL-versus-Vulkan
regression, which is the section below.

#### Gate 4: the image of the Vulkan backend against the image of the GL backend (done)

##### What was built

Three pieces, all of them in the test tree of the `webrender` crate, so the
renderer is compared with itself and only the backend differs:

- `webrender/src/renderer/mod.rs`: `render_scene_with_device` renders a scene
  through any device, so the same scene can be sent to the GL backend and to
  the Vulkan backend. The readback of the frame happens in a frame of its own,
  because the GL backend only binds a target while a frame is rendered, and
  the rows of the GL target start at the bottom, so they are turned around
  before they are compared.
- `webrender/src/device/gl_reference.rs`: an OpenGL ES 3.0 context for the
  reference, driven by ANGLE.
- `compare_images` and `ImageComparison`: the metrics of the comparison.

The scene of the comparison covers what the two backends can do differently:

| Part of the scene | What it checks |
|---|---|
| the background | the clear of the target |
| a rectangle of a solid colour | the rasterization of a primitive |
| a rectangle with an alpha of one half over another one | the blending |
| two rectangles that overlap | the depth of the target |
| an image of four texels | the sampling of a texture |

##### The reference is ANGLE, and why

The GL backend of this crate needs a desktop GL context, and this machine does
not have one:

- every one of the 216 pixel formats of a device context of the active display
  has a depth of zero, and OpenGL 3.0 and later need a depth buffer;
- only the display device of the AMD Radeon 780M can be opened with
  `CreateDCW`; every other display device fails with `ERROR_INVALID_HANDLE`;
- `wglChoosePixelFormatARB` of the NVIDIA driver crashes the process when the
  device context has a generic pixel format;
- `wglGetProcAddress` returns nothing for the functions of an extension while
  there is no context, so the first context cannot be made without them.

ANGLE is the implementation the browser and Servo use on Windows, so it is the
implementation the reference uses. It is a software adapter on top of the
driver of the display, and it offers the depth buffer the GL backend needs.

The context renders into an off-screen buffer, because the GL backend draws
into the default framebuffer and the default framebuffer of a display is the
screen.

##### The implementations of ANGLE are not the same

The implementation of ANGLE that comes with older programs (2.1.19735, with
the copy of Servo) draws into the off-screen buffer, but reads something else
back: the readback of a cleared framebuffer is a constant `[72, 72, 72, 72]`
instead of the colour that was cleared. A copy of the framebuffer that is
blitted into a texture is empty as well, so the content of the off-screen
buffer never reaches the caller.

The implementation of ANGLE that comes with the emulator of Android
(2.1.22762) reads the off-screen buffer back as it should. The reference
therefore tries every implementation of the machine, in the order of the
environment variable `WEBRENDER_GL_ANGLE`, the directory of the program, the
copy of Servo, the copy of the emulator and the copy of Chromium, and it
accepts the first one that can read the framebuffer back. An implementation
that cannot is reported, so a machine without a usable one fails with a
message that says why.

The window of the reference is not shown and the frame of the comparison is
never presented, so the comparison does not show up on the screen.

##### The metrics and the classification of a difference

`compare_images` reports the number of pixels that are the same, the number of
pixels that differ, the share of the pixels that differ, the mean error of a
channel over all the channels of all the pixels, the largest error of a
channel, and the first differences with their place in the image. The mean is
taken over all the pixels, so it stays small when only a few pixels differ,
which is the measure the capture harness of Servo uses.

The classification of a difference is the place of the difference and the two
colours: a difference that covers the whole image is a difference of the
orientation, a difference that covers only the image is a difference of the
sampling, a difference of one channel is a difference of the colour format, a
difference at the edge of a primitive is a difference of the rasterization,
and a difference in a region of two primitives is a difference of the
blending.

The comparison is strict: the two backends run on the same machine and draw
the same scene, so the images have to be the same, pixel by pixel. The
tolerances of the capture harness of Servo (the profiles `cross-driver` and
`cross-machine`) are for the comparison of two different machines, which is
not what this gate does.

##### The result

The two images are the same: no pixel differs, the mean error of a channel is
zero and the largest error of a channel is zero. The scene is not empty: the
tests check the colour of the rectangle, the colour of the blended rectangle
(`[127, 128, 0, 255]`), the rectangle on top of the other one and the texels
of the image in both images, so the comparison cannot pass because both
backends drew nothing.

##### Verification

- `cargo test -p webrender --features vulkan --lib`: 185 passed, none ignored.
  The new tests are:
  - `the_gl_reference_renders_the_scene` renders the scene of the renderer
    integration tests through the GL backend of this crate and checks the
    rectangle, the colour of the second rectangle and the cleared target;
  - `the_vulkan_backend_draws_the_same_image_as_the_gl_backend` renders the
    scene of the comparison through both backends and compares the images;
  - `the_comparison_of_two_images_finds_the_difference` checks the metrics
    themselves, so a comparison that finds nothing cannot hide a difference.
- `cargo test -p webrender --lib` (GL-only build): 118 passed.
- The frozen device surface is untouched, so the digest stays at revision 4.

##### A quirk of the GL backend that the harness has to work around

The renderer does not delete its textures when it is dropped, and the GL
backend asserts that its textures are deleted before the device is dropped
(`resources.rs`, `assertion failed: thread::panicking() || self.gl.id == 0`).
The renderer of the GL backend is therefore left alive at the end of the
harness, which costs nothing because the test process ends right after the
comparison. The behaviour of the GL backend itself is untouched.

##### What is still missing

- The comparison covers the parts of the renderer the harness can build. The
  blend modes of the host, the gradients and the external textures are not in
  the scene yet, because the renderer does not build them for the harness.
- The comparison is between two backends of the same crate, on the same
  machine. The comparison of the image of Servo on two machines still needs
  the presentation of the Vulkan backend (P5) and the capture harness of
  `tools/capture_compare.py`.

### P4.1 - the Vulkan backend is usable from outside the crate (done)

#### What was built

The backend of the fork was only reachable from inside the crate, so a user
of the crate could not draw with it. The crate root now exports what a user
needs, behind the `vulkan` feature:

- `WgpuDevice`, the Vulkan device of the crate;
- `create_webrender_instance_with_device`, which takes the device of the
  caller;
- `BackendKind`, which tells the user which backend a renderer draws with.

The test `webrender/tests/vulkan_backend.rs` is the proof: it is an
integration test, so it uses the crate the way a user of it does. It creates
the device, creates the renderer with it, draws a frame of a scene, reads the
pixels of the target back and checks the rectangle of the scene and the clear
of the target.

#### A defect the test found: the readback of the target

The readback of the pixels of the target through the public interface of the
renderer (`Renderer::read_pixels_into` and `Renderer::read_pixels_rgba8`)
returned an empty image on the Vulkan backend: a backend reads from the target
that is bound, and the renderer leaves the target of the frame behind when the
frame is over.

The renderer binds the target of the last frame before it reads the pixels,
in a frame of its own, because a backend only binds a target while a frame is
rendered. The fix is backend-neutral: the OpenGL backend reads the same
pixels as before, because the default target of the OpenGL backend is the
framebuffer it draws into.

The readback of a rectangle that is not the whole target was still wrong on
the Vulkan backend: the device read from the origin of the target and ignored
the origin of the rectangle. P4.3.2 fixed it and covers every corner with a
regression test.

#### Verification

- `cargo test -p webrender --features vulkan`: 185 tests of the library, the
  test of the shader validation and the new integration test passed, and the
  documentation tests passed.
- `cargo test -p webrender --lib` (GL-only build): 118 passed.
- The frozen device surface is untouched, so the digest stays at revision 4
  (`5A0A55953854258063D3821BBBE4AE58B08D073AF347CA8D42E500D270DF5F92`).
- The release build of Servo succeeds against the fork of WebRender
  (`cargo build --release -p servoshell`), so the change of the renderer and
  the new exports of the crate do not break the user of the crate.

#### What the next milestone needs

The Servo side is next, and the exploration of the Servo fork found the
places it has to touch:

- `components/shared/paint/rendering_context.rs`: the `RenderingContext`
  trait needs a way to say that the compositor draws with Vulkan. A method
  with a default keeps the trait compatible with the embedders outside the
  repository.
- `components/paint/painter.rs`: the creation of the renderer is tied to the
  OpenGL context, the query of the renderer of the driver and the choice of
  the upload method of ANGLE. The Vulkan branch creates the `WgpuDevice` and
  calls `create_webrender_instance_with_device` instead.
- The frame of the Vulkan backend is in a texture of wgpu, and the presenter
  of Servo is OpenGL, so the frame has to reach the presenter. The first step
  is a copy of the pixels into the framebuffer of the presenter, which is
  slow but simple, and it is what the design of the port asks for: the copy of
  the raw data of the CPU comes before the sharing of a texture between the two
  APIs.
- The preferences `dom_vulkan_compositor_enabled` and
  `dom_vulkan_compositor_backend` are inert. The first one becomes the switch
  of the backend, and the second one has to be redefined, because the backend
  of the fork is Vulkan through wgpu and does not read a list of backends.

### P4.2 - Servo draws with the Vulkan backend (done)

P4.2 is the milestone the user described as four steps: (1) a discriminator
that describes which backend owns the page, (2) a split of the painter by
backend, (3) the preference wiring with OpenGL staying the default, and (4) the
copy of the Vulkan frame into the framebuffer of the presenter. All four are
in, and the end-to-end test below draws the same page byte-for-byte through
both backends.

#### The discriminator describes ownership

`paint_api::rendering_context::RenderingBackend` has two variants, `OpenGl`
and `Vulkan`, and each one describes who owns the page: the rendering device,
the resources of the compositor and the way the page reaches the screen.

- `OpenGl`: WebRender draws into the framebuffer of the context, and the
  context presents that framebuffer. Nothing is copied.
- `Vulkan`: WebRender draws into a texture of its own. The context keeps the
  presentation: the pixels of that texture are copied into the framebuffer of
  the context, which presents it.

`RenderingContext::rendering_backend()` returns the discriminator and defaults
to `OpenGl`, so an embedder outside the repository keeps working unchanged.
`RenderingContext::present_pixels()` is the temporary boundary of the copy: it
takes the pixels of a frame, with the rows of the screen from the top to the
bottom, and copies them into the framebuffer of the context. It does nothing by
default, because a context whose backend draws into its framebuffer does not
need the pixels. Neither method puts a GL or a wgpu type in the generic trait.

#### The painter is split by backend

`components/paint/painting_backend.rs` owns the parts of a painter that differ
between backends, so they are not scattered through the painter:

- `PaintingBackend::available()` resolves the backend that this build can draw
  with. The `Vulkan` variant only exists when the `vulkan` feature of the
  crate is compiled in (that feature enables `webrender/vulkan`, which builds
  the wgpu device). A request for Vulkan in a build without the feature logs an
  error and draws with OpenGL instead of panicking.
- `supports_gl_textures()`: the external images of WebGL and of the GL
  accelerated video are native textures of OpenGL. The Vulkan backend draws with
  another device and cannot sample them, so the handlers are only installed for
  the OpenGL backend.
- `upload_method()`: ANGLE uploads immediately, other OpenGL drivers stage the
  uploads, the Vulkan backend uploads on the spot.
- `create_renderer()`: `create_webrender_instance` for OpenGL,
  `create_webrender_instance_with_device(WgpuDevice)` for Vulkan.
- `present_frame()`: the stub for OpenGL, the copy for Vulkan.

The painter stores the effective backend, so a frame never decides the backend
again, and a Vulkan request that fell back to OpenGL cannot copy a frame that
WebRender already drew into the framebuffer.

#### The preference selects the backend, OpenGL stays the default

`ports/servoshell/desktop/headed_window.rs` creates the offscreen context with
`offscreen_context_with_backend()`. The backend is `Vulkan` only when
`dom_vulkan_compositor_enabled` is set *and* servoshell was built with the
`vulkan` feature; otherwise it is `OpenGl` (with a warning if the preference was
set but the build cannot honour it). `dom_vulkan_compositor_backend` stays inert:
the device of the fork is Vulkan only, so there is no list of backends to read.

The backend is chosen when the rendering context is created, so switching back
to OpenGL is a restart with the preference off. A restart without the preference
never creates a Vulkan device, so no Vulkan state is left behind.

The feature chain is the one that already exists:
`servoshell/vulkan` -> `servo/vulkan` -> `paint/vulkan` -> `webrender/vulkan`.
Builds:

```
cargo build --release -p servoshell                                  # OpenGL only
cargo build --release -p servoshell --features vulkan                # Vulkan available
```

#### The frame of the Vulkan backend reaches the GL presenter

The order of a frame in the Vulkan backend is:

1. `Painter::render()` calls `prepare_for_rendering()`, which binds the
   framebuffer of the offscreen context. The GL context still exists: it owns
   presentation.
2. WebRender renders the page with its Vulkan device into a texture of its own.
3. `PaintingBackend::present_frame()` reads the texture back with
   `Renderer::read_pixels_rgba8()` and hands the pixels to
   `RenderingContext::present_pixels()`.
4. `OffscreenRenderingContext::present_pixels()` uploads the pixels into the
   texture that is the colour attachment of its framebuffer
   (`Framebuffer::write_pixels`).
5. The existing presentation path (the `render_to_parent_callback` blit of
   `Gui::paint`) copies that framebuffer into the window, unchanged.

The costs of the copy are deliberately not optimised yet: a GPU readback, a
transfer of the pixels to the CPU, a turn of the rows around (the rows of the
wgpu target are top-down, a texture of OpenGL starts at the bottom), an upload
into the framebuffer of the context, and a wait for the frame. The copy lives in
`painting_backend.rs`, behind the painter, so a backend that shares its texture
with the presenter replaces it without touching the renderer.

Three details of the copy:

- Writing into the texture that is attached to the bound framebuffer is a
  feedback loop, so `write_pixels()` unbinds the framebuffer around the upload
  and binds it back afterwards.
- The upload is refused with a warning, not an assertion, when the pixels do not
  have the size of the framebuffer. A zero-sized context is skipped by the
  painter before it renders at all.
- `present_frame()` compares the size of the last render with the size of the
  context and skips the copy on a mismatch, so a resize that lands between the
  render and the copy cannot upload a frame of the wrong size.

#### Verification

- `cargo build --release -p servoshell` (OpenGL) and
  `cargo build --release -p servoshell --features vulkan` (Vulkan available)
  both succeed without warnings from the ported code.
- `cargo test -p servo-paint-api`: the row turn-around and the refusal of
  pixels of another size pass. (The pre-existing `test_read_pixels` needs a
  live GL context and fails outside one.)
- **End-to-end**: `tools/vulkan_e2e.py` renders `tools/coverage/flat.html` with
  the same servoshell once through the OpenGL compositor and once through the
  Vulkan compositor (`--pref dom_vulkan_compositor_enabled=true`), and compares
  the two images with the `strict` profile. The two captures are byte-identical
  (same SHA-256, 1536x1074 at a device pixel ratio of 1.5), which proves that
  the Vulkan frame reaches the GL presentation path with the correct
  orientation, dimensions and colours.

#### Known differences and what is still missing

- **Subpixel text antialiasing differs.** Rendering a page with text gives
  glyph edges that differ between the backends: the OpenGL path produces
  subpixel colour fringes, the Vulkan path does not, because the wgpu backend
  reports no support for dual-source blending, which WebRender uses for subpixel
  text antialiasing. The layouts are identical; the difference is confined to
  the glyph rows of the text. That is why the end-to-end page uses flat
  colours: the renderer-level Gate 4 already compares a scene with exact
  pixels, and this difference is a capability of the backend, not a defect of
  the bridge.
- **Gradients can differ by one least significant bit**, the same way any two
  rasterisers round a dithered gradient. A 1-LSB difference over the gradient
  band was measured (16 vs 17 on one channel); the comparer counts it, the
  strict profile rejects it, so the end-to-end page has no gradient.
- **Native GL textures are not available to the Vulkan backend**: WebGL
  canvases and GL accelerated video do not install their image handlers, and
  the wgpu backend's external texture binding is still `unimplemented!()`
  (P3.4). WebGPU external images are raw data, so they are not affected.
- **A readback of a rectangle that is not the whole target was wrong** on the
  Vulkan backend (carried over from P4.1) until P4.3.2 fixed the origin. The
  frame copy always reads the whole target, so the compositor was not affected.
- **The copy is not optimised**: every frame pays the readback, the CPU
  transfer and the upload. Sharing a texture between wgpu and the GL presenter,
  or presenting the Vulkan frame directly, is P5/P6 work.
- **Headless servoshell cannot exercise the Vulkan backend**: it uses
  `SoftwareRenderingContext`, which is why `tools/capture_compare.py` grew a
  `--headed` option and the end-to-end test needs a desktop session.

### P4.3 - coverage of the rendering stack (in progress)

P4.2 proved that one flat page reaches the screen through the Vulkan backend.
P4.3 is about how much of the rest of the rendering stack already agrees, and
where the remaining work is. It is split into small passes; P4.3.1, the static
coverage suite, is done.

#### P4.3.1 - the static coverage suite (done)

`tools/coverage_report.py` renders every page of `tools/coverage/` twice with
the same servoshell: once with the OpenGL compositor and once with the Vulkan
compositor (`--pref dom_vulkan_compositor_enabled=true`). It prints, for every
fixture, whether the captures are byte-identical, the largest channel
difference, the fraction of pixels that differ at all and the mean channel
difference, and it exits non-zero when a fixture is outside its tolerance.

The tolerance of a fixture is a named profile that is scoped to one documented
cause (see the module doc of the script). The `text` fixture is compared twice:
once as a page (where the subpixel antialiasing gap shows) and once with
subpixel antialiasing disabled in both runs (`text-grayscale`), which separates
the gap from the rest of the text path.

#### P4.3.1 results (Windows, 800x600, device pixel ratio 1.5)

```
fixture         verdict  exact max_d  differs     mean  profile          note
flat            exact    True      0   0.000%   0.0000  strict
colors          exact    True      0   0.000%   0.0000  strict
images          within   False     1   0.813%   0.0035  one-level        sampling and blending round the last bit differently
svg             within   False     1   0.029%   0.0002  one-level        sampling and blending round the last bit differently
transforms      within   False     1   0.125%   0.0007  one-level        sampling and blending round the last bit differently
blend           within   False     1   2.737%   0.0091  one-level        sampling and blending round the last bit differently
filters         within   False     3   1.796%   0.0112  filter-rounding  a blur or a colour matrix rounds up to three levels differently
gradients       within   False     1  19.587%   0.1468  gradient-rounding a dithered gradient rounds the last bit differently over a large area
text-grayscale  within   False     1   0.006%   0.0000  one-level        sampling and blending round the last bit differently
text            within   False   197   6.985%   4.1372  subpixel-text    the wgpu backend reports no dual-source blending, so WebRender cannot use subpixel text antialiasing on Vulkan
```

#### What the results mean

- **Flat colour fills are bit-exact.** Every pixel of `flat` and `colors`
  (solid blocks and alpha-blended overlaps) is identical, so the readback, the
  transfer, the turn of the rows and the upload of the bridge preserve the
  values of the renderer. The bridge does not colour the result.
- **Everything that samples or blends rounds the last bit differently**, never
  more than one level for sampling (images, SVG, transforms, blend modes,
  gradients) and never more than three for filters. The differences are
  distributed over the whole affected area (19.6% of a page of gradients), and
  they are concentrated where two rasterisers disagree on a rounding rule:
  - of the blend modes, `color-dodge` is the one that differs (the rest agree);
  - the image paths (linear and nearest scaling, tiling, opacity) agree up to
    1 level over their whole area.
- **Text matches once the capability is aligned.** With subpixel antialiasing
  disabled in both runs, the text page differs in 0.006% of its pixels, all by
  one level, inside a single 133x19 glyph region (`diff_bbox`
  `[305, 241, 438, 260]`). Glyph rasterisation, line breaking and vertical
  metrics therefore agree. With the default preference the GL page keeps the
  subpixel fringes and the Vulkan page does not, which is the documented gap:
  6.985% of the pixels differ, all inside the ink of the text, with the mean
  difference of 4.14 levels over the page.
- **Nothing failed.** Every fixture is inside its scoped tolerance, and the
  suite exits zero on this machine.

The profiles are deliberately not global: a fixture only gets a tolerance for
the cause named on its row, and `flat`/`colors` still require byte equality, so
a regression of the bridge or of the rasteriser would show up as a failure.

#### What is still missing in P4.3

The remaining passes of P4.3 are dynamic and lifecycle coverage, external
resources and performance:

- dynamic content: scrolling, animation, repeated invalidation and partial
  updates (which will also exercise the sub-rect readback gap);
- lifecycle: resizing, navigation, background/foreground transitions and
  window destruction;
- external resources: the WebGL and video fallback behaviour when their native
  GL textures are not offered to the Vulkan backend;
- performance: measure the CPU readback and the GL upload separately, before
  deciding whether an optimised presentation path is worth building.

#### P4.3.2 - the partial-update readback (done)

Partial updates need a readback of a rectangle that is not the whole target:
the target keeps what an earlier frame drew, and only a small region changes.
The Vulkan backend returned the wrong pixels for such a rectangle, because the
copy ignored the origin of the rectangle.

#### The bug and the fix

`FramebufferIntRect` is expressed in the framebuffer space of the target, which
is the native space of the backend (the renderer converts a device rectangle
with `DrawTarget::to_framebuffer_rect`, which flips the rows for a target whose
origin is at the bottom). The Vulkan backend's copy always started at
`Origin3d::ZERO`, so `read_pixels_into` and `read_texture_pixels` returned the
top-left region of the target whatever rectangle they were given. A full-frame
readback, which is what the compositor does, was unaffected, which is why the
end-to-end tests did not see it.

`read_texture` now takes the origin of the rectangle and the two read paths
pass the origin of the `FramebufferIntRect` they are given. The rows stay in
the native order of the target (top-down for the Vulkan backend), which is the
orientation the caller already accounts for through
`DeviceApi::surface_origin_is_top_left`.

#### The regression tests

- `device::wgpu::tests::a_readback_returns_the_rectangle_it_is_given` is the
  device-level test. Every texel of an 8x8 texture encodes its own position
  (the red channel is x+1, the green channel is y+1), and the test reads the
  four corners, an odd origin in the middle, a wide and short rectangle and a
  narrow and tall one. It asserts the length of the result (a tight row
  stride, so the destination is exactly the rectangle) and the colour of every
  texel. An ignored origin, a row order that is turned around, a stride that is
  not the width and a transposed column each fail on a named texel.
- `renderer::tests::a_rectangle_of_the_target_is_read_from_the_place_it_occupies`
  is the renderer-level test. The scene is four 32x32 quadrants of different
  colours, so a rectangle is only right when its origin and its row order are
  both right. The test reads the four corners, a 4x4 rectangle at an odd origin
  that spans the four colours, and two rectangles that do not touch each other
  in the same frame. It runs the same reads through the GL reference and the
  Vulkan device, converting the device rectangles with the production
  conversion (`DrawTarget::to_framebuffer_rect`) and turning the GL rows
  around, and requires the same pixel-exact colours from both backends. This is
  what distinguishes the source rectangle, the destination, the stride, the
  vertical orientation and the place of the rectangle in the target.
- Mutation check: with the origin forced to `(0, 0)` in both read paths, the
  two tests fail with `the readback of (6, 0) 2x2 has the wrong texel at (0,
  0)` and `the Vulkan readback of Box2D((54, 2), (62, 10)) has the wrong
  colour at (0, 0)`. The origin cannot be dropped again without a failure.

#### A test-harness change

A third test that creates a GL context made the test suite crash when the
renderer tests ran in parallel: a GL context belongs to the thread that made it
current, and the renderer of the GL backend is leaked instead of being dropped
(`keep_or_drop`). `lock_gl_tests()` serializes the tests that create a GL
context, and the suite runs in parallel again.

#### Verification

- `cargo test -p webrender --features vulkan`: 187 library tests, the shader
  validation test and the Vulkan integration test passed.
- `cargo test -p webrender --lib` (GL-only): 118 passed.
- `cargo build --release -p servoshell --features vulkan`: succeeds.
- `tools/coverage_report.py` gives the same numbers as P4.3.1 (flat colours
  byte-identical, every fixture inside its documented profile), so the fix does
  not change the compositor path.

#### What is still missing in P4.3.2

The dynamic passes of P4.3 need a driven Servo session rather than the renderer
test harness, which can only render one scene: scrolling and animation
(repeated scene updates), lifecycle (resize, navigation, background and
foreground, window destruction), the WebGL and video fallbacks, and the split
of the readback and upload costs. The partial-update part of that list is now
on a correct readback.

#### P4.3.3 - driven scene updates (in progress)

A browser does not draw each page once: it scrolls, animates and invalidates
regions of the frame while the page is running. P4.3.3 drives the renderer the
way a running page does and checks that the frame it ends on is the frame the
same state draws in one go.

#### The coordinate-space invariant, written down

The readback contract of the previous pass is now an explicit invariant in the
code, so the next work (native presentation) does not reintroduce the bug:

- `DeviceApi::read_pixels_into` documents that the rectangle is in the native
  framebuffer space of the target and that the rows are in the native row
  order, which the backend reports through `surface_origin_is_top_left`, and
  that a caller converts a device rectangle with
  `DrawTarget::to_framebuffer_rect`.
- `DrawTarget::to_framebuffer_rect` documents that it is that one conversion,
  and that a full read and a partial read name the same pixels because both go
  through it.

#### The driven harness

`render_driven_frames` sends several transactions to one renderer, each with
its own display list and its own epoch, and reads the last frame back. A frame
can add images and later frames can update a region of an image with an
`ImageDirtyRect::Partial`, which is what a canvas or an animated image does. The
renderer is not recreated between frames, so the target and the texture cache
are reused the way they are on a running page.

#### The tests

- `updating_regions_of_an_image_frame_by_frame_draws_the_same_image_as_one_update`
  changes the bottom left 2x2 of a 4x4 image in one frame and the top right 2x2
  in the next, then compares the last frame with a frame that uploads the same
  image once. This is repeated invalidation of one image across frames, i.e.
  multiple partial texture updates, compared against a forced full upload.
- `a_scene_that_changes_every_frame_draws_its_last_frame` draws a background
  that alternates and a rectangle that moves one step per frame, so every frame
  invalidates the region of the frame before it, and compares the last frame
  with the same display list drawn once. A stale region or a dropped frame
  shows up as a difference.
- Mutation check: forcing the origin of the partial upload in
  `WgpuDevice::upload_texture_data` to `(0, 0)` makes the first test fail with
  `3072 of 4096 pixels differ (0.7500)`, so the test detects a real regression
  of the upload path and not only a mismatch of the harness.

#### Scrolling through a long page

The coverage suite has a `scrolled` fixture: `tools/coverage/scrolled.html` is
a page of 2048 px of flat colour bands whose script scrolls to a fixed offset
(832 px, thirteen bands) when it loads. The capture is therefore a view of the
page that is not its first screen, and the two compositors have to produce it
in the same way after the scroll. The capture of the OpenGL compositor and the
capture of the Vulkan compositor are byte-identical, and the top band of the
frame is the magenta band at 832 px, which proves the offset took effect rather
than the page staying at the top.

This is the end-to-end scroll test: Servo scrolls the page, the scene is
updated, the Vulkan backend draws the scrolled content and the frame reaches
the GL presenter, which the comparison covers.

The renderer-level test is separate, because it asks a different question:
`scrolling_a_tall_page_frame_by_frame_draws_the_frame_of_the_last_offset`
builds a display list with a scroll frame (an external scroll id, 512 px of
flat colour bands inside a 64 px frame) and drives the external scroll offset
over four frames: 0, 96, 192 and then back to 96. The frame of the last offset
has to be the frame that the same page draws at once with the offset applied in
a single transaction, and the top band of the last frame is band 3, which
proves that the offsets moved the content and that the return to an earlier
offset landed on the right band. This is the case where a picture cache can
keep stale content: the offset 192 region is drawn in between, and the return
to 96 must not reuse it.

Mutation check: ignoring the requested offset in
`SpatialNode::set_scroll_offsets` makes the test fail with `the scroll offsets
did not move the content`. The comparison against the single-transaction frame
alone would not catch that mutation, because both renders would be unscrolled;
the band assertion is what makes the test about scrolling and not only about
equality.

#### Verification

- `cargo test -p webrender --features vulkan`: 190 library tests, the shader
  validation test and the Vulkan integration test passed.
- `cargo test -p webrender --lib` (GL-only) passed.
- The static coverage of P4.3.1 is unchanged, plus the `scrolled` fixture.

#### CSS animation and invalidation

`tools/animation_session.py` renders `tools/coverage/animation-states.html`
through both compositors. The page holds six elements at deterministic
animation states: three animate a painted property (`background-color`, which
forces a repaint) and three animate the position of the element (`left`, which
changes layout), each paused at 25%, 50% and 75% of a four second animation.

A paused animation is a fixed state, which is why it is used here. The command
line saves only the stable image and has no way to ask for an intermediate
frame of a *running* animation: an earlier version of this session drove the
page with `requestAnimationFrame`, and the two captures landed at different
points of the animation (a quarter of the way on one compositor and a twelfth
of the way on the other), because the capture is taken when the page is loaded,
not when the animation ends. Correctness must not depend on the frame cadence,
so the session does not use one.

The session checks, on the Vulkan capture, that the painted states are
intermediate and increase with the progress (64, 128, 191 at 25/50/75%) and
that the moving element is at the left edge the progress says (115, 190, 265
px). That is what proves the animation ran and is deterministic; a frame that
renders the initial state would pass a plain comparison but fail these
assertions. Both captures are repeated and required to be deterministic, and
the frame of the OpenGL compositor equals the frame of the Vulkan compositor
with the `strict` profile (0 differing pixels).

The gap that remains is stated rather than papered over: the command line
cannot capture an intermediate frame of a running animation, so a real
multi-frame animation is covered at the renderer level (the driven scene tests
above) and the Servo level covers the deterministic animation states.

#### What P4.3.3 covers, and what is left

Covered: driven scene updates (animation, repeated invalidation, multiple
partial updates, incremental against a full redraw) at the renderer level;
end-to-end scrolling through Servo; external scroll offsets and the return to
an earlier offset, with the stale picture-cache case, at the renderer level;
and deterministic CSS animation states through both compositors.

Left for the rest of P4.3: capturing intermediate frames of a running animation
needs a harness that can drive the animation time (or take frames from a driven
session), which the command line does not provide.
- Lifecycle and external resources (P4.3.4) and the performance split of the
  bridge (P4.3.5) are untouched.

### P4.3.4 - lifecycle and external resources (in progress)

P4.3.4 asks two separate questions, and the report keeps them separate: can the
renderer survive a transition and continue to draw the right content, and does
the backend that handled a page actually sample the resources of that page.

#### Lifecycle at the renderer level (done)

- `the_renderer_survives_resizes_between_updates` drives one renderer through
  six sizes, in both directions and with odd widths (64x64, 63x47, 100x30,
  31x64, 17x17, 64x64), with a frame at each size. Every frame must have the
  dimensions of its size, the rectangle in the top left corner where it
  belongs, and the clear colour away from it, so a stale target size, a stale
  row stride or a viewport that was not updated shows up. Mutation check:
  making `ensure_default_target` reuse the target whatever its size makes the
  frame of the new size invalid, and the test fails.
- `a_recreated_renderer_draws_a_fresh_frame` creates a renderer with its
  device, draws the scene, drops both, and does it again. Both frames must have
  the pixels of the scene and be identical, so a stale target, a stale program
  or a reused device handle would show.
- Verification: `cargo test -p webrender --features vulkan` 192 library tests
  pass; `--lib` GL-only 118 pass.

#### The driven window session (implemented; the Vulkan run fails on resize)

`tools/window_session.py` drives the real window through the WebDriver server
of servoshell (`--webdriver`), not the command line's single capture. It:

1. captures the baseline frame, and measures the relation between the outer
   window rectangle and the page viewport (device pixel ratio, decorations,
   shell toolbar) from it;
2. resizes to an odd size (601x401) while `tools/coverage/resize-event.html`
   repaints itself when it receives the resize event (the frame after the
   resize must be green), then resizes the other way (900x500) and back;
3. navigates simple -> complex -> simple and requires the second simple page to
   be the first one (document identity);
4. restarts servoshell and requires the new process to draw the baseline frame
   (a fresh rendering context).

Result: **the session passes on the OpenGL compositor and fails on the Vulkan
compositor at the first resize.** The resize is accepted, and the frame that
follows it panics the paint thread with `Unexpected target 0` at
`webrender/src/device/gl.rs:263` (the GL texture to external texture
conversion), so no frame is produced and the next request loses the process.
The harness is kept as a failing test of that defect; `--compositor opengl`
passes all four steps, which shows the driver itself is sound.

The panic has no backtrace: the shell's panic hook prints the location but not
a stack. It is the third failure of the same area (a page with WebGL, and the
guarded variant of it, were the first two): under the Vulkan compositor a GL
texture is still reached and converted into an external texture, and the wgpu
backend has no external texture binding.

What the interface cannot drive, and therefore what this pass does not claim:

- "minimise": there is no Minimize Window command, and Maximize Window is
  rejected (400) for this WebView context; a degenerate size may be clamped by
  the window system, so a zero-sized surface is not asserted.
- resource counts around repeated cycles: WebDriver does not expose them, and an
  embedder diagnostics interface does not exist yet.

#### External resources: the WebGL result is a failure, not a fallback

`tools/coverage/webgl.html` is a canvas whose WebGL context clears it to
magenta, on a white page. Captured through the OpenGL compositor the canvas is
magenta, which is the WebGL content. Captured through the Vulkan compositor the
page does not render: the paint thread panics with
`called Option::unwrap() on a None value` at
`components/shared/paint/lib.rs:656`, because the WebGL external image handler
is only installed for the OpenGL backend and `lock()` unwraps it.

The next step was measured too: guarding that unwrap and serving an invalid
image instead moves the panic to
`not implemented: external textures are not implemented yet (P3.4)` at
`webrender/src/device/wgpu.rs`, because the invalid source still becomes an
`ExternalTexture` and the wgpu backend has no external texture binding. A guard
is not a fallback.

So there is **no fallback today**: a page with a WebGL canvas breaks under the
Vulkan compositor. A real fallback needs one of:

- an external texture binding in the wgpu backend that binds a placeholder when
  the source is invalid or belongs to another device (P3.4/P5), or
- a deliberate page-level fallback to the OpenGL compositor for a page that
  needs a GL-only resource, chosen and recorded by the embedder.

Until one exists, the tracker keeps the native GL texture gap at High with this
concrete consequence, and a successful screenshot of a WebGL page must not be
read as "it works": under Vulkan there is no screenshot at all. The GL video
path uses the same Media handler and native textures, so it is expected to hit
the same limitation; a video asset and GStreamer are needed to measure it, and
it is not tested yet.

#### What is still missing in P4.3.4

- A fix for the window resize panic, which blocks the Vulkan compositor from
  finishing the driven window session. It belongs with the external texture
  work below; the session is the test that will turn green with it.
- Minimise/restore needs an interface that the WebDriver server does not offer
  for the WebView context; resource counts around repeated cycles need an
  embedder diagnostics interface.
- The WebGL and video fallback decision above, and a test that proves which
  path was taken (the effective compositor and the resource path), not only
  that a page loaded.

#### External-resource tracing (in progress)

Three reproductions point at one area, but not necessarily at one root cause:

| Reproduction | Vulkan result |
|---|---|
| WebGL coverage page | paint-thread panic at the missing WebGL handler (`paint/lib.rs`), then the external texture path |
| Guarded WebGL experiment | fails later at `external textures are not implemented yet` (`device/wgpu.rs`) |
| Driven window resize | `Unexpected target 0` in `webrender/src/device/gl.rs` |

The resize case matters most because a normal resize should not need any external
resource. It was narrowed in two steps:

- The session now resizes `tools/coverage/resize-only.html` first, a page whose
  only content is a solid fill (no script, WebGL, video, image or transform).
  It still panics, so the defect is **independent of the page's resources**.
- The panic site (`from_gl_target`, `webrender/src/device/gl.rs`) now logs a
  backtrace before it panics. The backtrace reaches it from a window event:
  `WndProc -> Gui::update -> repaint_webviews -> WebView::paint -> Painter::render`,
  i.e. a frame driven by the window event, with `from_gl_target` converting a GL
  texture whose target is `0`.

What is not yet pinned, and the instrumentation that will pin it:

- the effective backend at the panic. The shell's logger is asynchronous and the
  startup line (`Running on ... backend`) is lost in the crash, and the
  neighbouring backtrace frames are inlined and unreliable. Logging
  `renderer.device.backend_kind()` synchronously (to stderr) when the painter is
  created, and logging the texture identity (id, size, format, render-target
  flag, caller) at `Texture::get_target`, will say whether the resource is a GL
  texture that Vulkan should own, a genuine GL-owned resource, or an optional
  external one. Only then is the policy (fix ownership, explicit interop, or a
  placeholder with defined semantics) chosen.

Regression gates, kept red until the policy lands:

- `tools/coverage/webgl.html`: no paint-thread panic, and either WebGL rendering
  or a documented, deliberate fallback.
- `tools/window_session.py --compositor vulkan`: all steps pass, matching the
  OpenGL run. (`--compositor opengl` already passes, including the solid-fill
  resize.)

Do not start P4.3.5 (performance) while the compositor can crash on an ordinary
resize.

#### The resize crash: root cause and fix (done)

The tracing answered the ownership question, and the answer was neither a
WebGL nor a video resource:

- The painter reports, synchronously, `requested=Vulkan effective=Vulkan`, so
  the reserved compositor is the one that runs.
- The texture that panics is a render target, 1024x512, RGBA8, whose GL payload
  is empty (`id=0`, `target=0`): it is a **wgpu-owned texture**, and the GL
  storage that the conversion reads is simply not its storage.
- The caller is not an external image path. It is
  `Renderer::update_texture_cache`, which builds the reuse information of a
  freed texture-cache entry with `target: old.texture.get_target()`. `get_target`
  is the GL accessor, so the neutral renderer read the storage of the backend
  that does not own the texture.

That is why the failure is content-independent and why it appears on resize: a
resize reallocates the texture cache, and freeing an entry reaches the GL
target of a wgpu texture. The same would happen on any eviction or scroll that
frees a cache texture; the resize is only the easiest way to reach it.

The fix is on the neutral boundary, not a placeholder for a resource:

- `Texture::get_buffer_kind()` returns the buffer kind without reading the
  storage of a backend that does not own the texture. A texture with a wgpu
  payload reports `Texture2D`; a GL-owned texture still uses its GL target.
- `Renderer::update_texture_cache` uses it instead of `get_target()`. The
  GL-only `get_target()` keeps its meaning where GL owns the texture.

Verification:

- `tools/window_session.py --compositor vulkan`: all steps pass (baseline,
  resize of the solid fill to 701x463, resize to 601x401 with the resize-event
  repaint, resize to 900x500 and back, simple -> complex -> simple, restart).
- `--compositor opengl` passes the same session, so the two compositors agree.
- `cargo test -p webrender --features vulkan`: 192 library tests pass;
  `--lib` GL-only: 118 pass.
- The resize-only fixture is kept as the permanent regression test of this
  defect.

What remains of P4.3.4 is the separate external-texture problem, unchanged by
this fix: a WebGL page still panics at the missing WebGL handler and then at
the unimplemented external texture binding, and a policy (interop, deliberate
fallback, or a placeholder with defined semantics) is still to be chosen. The
error path now at least reports an unsupported target instead of converting it
silently.

#### External-resource policy: a placeholder (implemented)

The three options were evaluated in the order the size of the work suggests:

1. **Native interop** (share a GL texture with wgpu) was not attempted. The
   WebGL textures are created by surfman/OpenGL, and sharing them with the
   Vulkan device of wgpu needs platform external-memory extensions and an
   unsafe HAL path that the wgpu safe API does not expose. It remains the only
   option that would make WebGL actually work, and it is P5 work.
2. **Explicit compositor fallback** (choose OpenGL before the resource reaches
   Vulkan) does not fit where the decision can be made. The compositor is
   selected when the rendering context is created, before any page is loaded,
   so there is nothing to select on; changing the compositor of a live page is
   the ownership change the port has avoided.
3. **A defined placeholder** was implemented. Two small changes:

   - `WgpuDevice::bind_external_texture` no longer panics. The bind group of a
     draw already substitutes a 1x1 stand-in for every slot that is not bound,
     so the external slot is left unbound and the draw uses that stand-in.
   - `WebRenderExternalImageHandlers::lock` returns an invalid image when the
     handler for the resource is not installed, and `unlock` tolerates a
     missing handler, instead of unwrapping.

Result, measured on `tools/coverage/webgl.html`:

- OpenGL compositor: the canvas is magenta, which is the WebGL content.
- Vulkan compositor: the page renders, and the canvas shows the placeholder
  (the page background); no paint-thread panic. The capture is deterministic.

So a page with WebGL no longer breaks the browser under Vulkan, and which
compositor drew the page is visible. This is degradation, not support: WebGL
content is still not composited by the Vulkan backend, and GL video is expected
to take the same path but is not tested yet. Video keeps its own acceptance
test.

`read_external_texture_pixels` (the capture path for external textures) is
still unimplemented in the wgpu backend; it is not on the render path used by
this policy.

Verification: `cargo test -p webrender --features vulkan` 192 library tests
pass; `--lib` GL-only 118 pass; `tools/window_session.py --compositor vulkan`
passes all steps (its harness also waits for the first page load before the
baseline and after a restart, which removes a first-frame flake).

#### Video acceptance test (first result: a new defect)

Video does not behave like WebGL. With `media_glvideo_enabled=true`:

- OpenGL compositor: a generated solid-red clip (ffmpeg, 320x240) renders red
  at the centre of the video, `(253, 0, 0)`; `mov_bbb.mp4` renders its frames.
- Vulkan compositor: no crash, but the same solid-red clip renders **blue**,
  `(0, 0, 253)`, i.e. red and blue are swapped. The clip is not replaced by the
  placeholder, so video reaches the renderer through a different path than the
  WebGL external image, and that path has a channel-order defect on Vulkan.

The solid clip makes the capture deterministic (video is time-dependent, so a
real clip's frames are not compared byte for byte; the outcome per compositor
is). This result is why video is kept as its own investigation: the missing
WebGL handler and the video path are not the same code, and the placeholder
policy that closed the WebGL panic does not describe what video does.

Next for video: find where the decoded frames are uploaded (the GL path uses a
BGRA external texture with a swizzle; the Vulkan path appears to sample the
same data without the swap) and fix the format or the swizzle on the Vulkan
upload. Tracked as a separate Medium gap.

#### Video channel-order fix (verified)

Root cause: in the shared colour cache the texture is allocated in the
internal (storage) format, which is RGBA8 on wgpu, while the caller supplies
BGRA8. The upload always uses the internal format when the device can swizzle,
so the shader must swizzle BGRA-in-RGBA8. The swizzle decision compared
`formats.external` (BGRA8, the expected input) to the descriptor (also BGRA8),
concluded "no swap needed", and left the channels inverted. It now compares
`formats.internal` to `formats.external`, so the swizzle is applied exactly
when the storage order differs from the input order. This is format-aware, not
an unconditional R/B swap: RGBA8 inputs and native-BGRA storage still get no
swizzle.

Measured with `media_glvideo_enabled=true` and ffmpeg-generated clips:

- Solid red: OpenGL `(253,0,0)`, Vulkan `(253,0,0)` (was `(0,0,253)`).
- Four vertical stripes red/green/blue/white: both compositors return
  `(253,0,0)`, `(0,125,1)`, `(0,0,253)`, `(253,253,253)` at the stripe
  centres, i.e. identical, so the R/B inversion, the green channel and white
  are all correct.
- Ordinary image (magenta PNG via `<img>`): both `(255,0,255)`, so the shared
  image path did not regress.

Caveat not covered here: a *standalone* BGRA8 texture (for example a large or
nearest-filtered BGRA image) is allocated in a native BGRA format on wgpu, so
the device-level swizzle would be wrong for it. Video and ordinary images take
the shared path; the standalone BGRA8 case is a separate latent issue.

#### WebGL placeholder: under re-examination

A later check changed the picture. A WebGL canvas cleared to **red** rendered
red on both the OpenGL and Vulkan compositors, with white outside the canvas,
rather than the placeholder. The original fixture clears to magenta, and
magenta is invariant under a red/blue swap, so that fixture could not tell a
swap apart from correct output. Two explanations remain: WebGL is composited
through a raw-image readback path (which the shared-cache fix above also
affects), or the earlier placeholder capture was a first-frame artifact. WebGL
support is **not** claimed; this needs confirmation before the placeholder
policy is treated as final.

Instrumented follow-up: `eprintln!` probes were added to
`missing_external_image` (the placeholder path) and to the wgpu
`bind_external_texture`. Running the red WebGL page under both compositors
produced the correct colour, but **neither probe fired on either run**: the
WebGL page does not reach the missing-handler path, and the Vulkan backend is
never asked to bind an external texture for it. Yet the canvas shows the page's
own clear colour (red), and a different page shows magenta, so it is not a
fixed placeholder.

So the red result does **not** prove the Vulkan compositor samples WebGL. The
code registers the page image as an `ExternalImageData` with a `TextureHandle`
and swaps it on a surfman GL swap chain, but the draw/capture that produced the
pixels did not go through the WebRender external-image path. The mechanism
(swap-chain present, capture readback, or something else) is unresolved. Both
the earlier "placeholder" claim and any "WebGL works on Vulkan" claim are
therefore unverified. WebGL support is not claimed. Next: instrument the
surfman swap-chain present and the `-x`/`--output` capture path, and use a
checkerboard plus a CSS overlay so it is observable whether the canvas is
composited by WebRender or presented separately.

### WebGL placeholder: confirmed (the re-examination was wrong)

The earlier "WebGL placeholder: under re-examination" and its "Instrumented
follow-up" are **withdrawn**. Their contradiction had a build cause, not a
rendering cause:

- `vulkan` is **not** a default feature of `servoshell` (`ports/servoshell/Cargo.toml`).
- The re-test used `cargo build --release -p servoshell` **without**
  `--features vulkan`, so the binary was OpenGL-only. With
  `dom_vulkan_compositor_enabled=true` it fell back to OpenGL.
- Both "compositors" in that test were therefore **OpenGL**. That is why the
  WebGL canvas was red on both, why the `[EXT]` probe never fired (the OpenGL
  WebGL handler *was* installed), and why the `[VK]` probe was absent from the
  binary (the wgpu module is not compiled without the feature).

Re-tested on a `cargo build --release -p servoshell --features vulkan` binary,
same fixture, sampling a point inside the 300x300 canvas:

| Backend | Canvas pixel | Log |
| --- | --- | --- |
| OpenGL | `(255,0,0)` red | WebGL handler installed, `NativeTexture` |
| Vulkan | `(255,255,255)` white | `An external image needs the WebGL handler, which this backend does not install` and `webrender::device::wgpu`: `cannot sample the external texture at slot ...; the draw uses a placeholder` |

So the original P4.3.4 placeholder conclusion stands: under Vulkan the WebGL
canvas is registered as an external `TextureHandle` (not a Raw readback), the
handler is not installed, `missing_external_image` serves an invalid image, and
the wgpu backend draws a placeholder. The canvas area shows the page background;
there is no crash and no separate-surface presentation. WebGL is **not**
supported under Vulkan.

### Where `--output` reads from (traced)

`--output` -> `running_app_state.rs::maybe_request_screenshot` ->
`WebView::take_screenshot` -> `paint/screenshot.rs::maybe_take_screenshots`,
which calls `renderer.rendering_context.read_to_image(rect)`. For the headed
Vulkan path the context is the `OffscreenRenderingContext` created by
`WindowRenderingContext::offscreen_context_with_backend`; its
`read_to_image` reads its own GL framebuffer, which is filled by
`present_pixels` (`rendering_context.rs`) from `Painter`'s
`read_pixels_rgba8` of the wgpu renderer (`painting_backend.rs`). The framebuffer
is what is blitted into the window. Therefore `--output` captures **WebRender's
composited output**, not the window surface and not a separate WebGL surface.

### Process note

Vulkan results must be produced by a binary built with `--features vulkan`.
Before interpreting a capture, check the `paint::painter` log line
(`... with Vulkan backend`) or the
`webrender::renderer::init` warning that the `vulkan` feature still built the
OpenGL device. A plain `cargo build` cannot exercise the Vulkan path.

### P4.3.5 - performance (baseline harness)

The first deliverable is measurement, not optimization.

Added:

- `tools/perf_harness.py` - runs each fixture under a requested backend,
  verifies the **effective** backend from the `paint::painter` log line and the
  flat-page pixels before measuring, then reports startup (load + first stable
  frame + `--output` readback) and steady-state (animation, no capture) cost:
  wall time, CPU summed over the process tree, and peak RSS, with median and
  min/max over N runs. It writes `report.md` and `results.json`.
- `tools/perf_compare.py` - diffs two `results.json` files into a
  Vulkan/OpenGL ratio table.
- `tools/perf/fixtures/animation-loop.html` - a continuously animating page for
  steady-state cost (the coverage animation page is paused and deterministic,
  so it cannot drive throughput).
- `tools/window_session.py` - now fails early if the requested backend is not
  the effective one (a plain `cargo build` is OpenGL-only, which previously
  produced a false "Vulkan" session).

How to run (same `--features vulkan` binary for both backends; the pref selects
the backend):

```
cargo build --release -p servoshell --features vulkan
python tools/perf_harness.py --compositor opengl --runs 3 --duration 3 \
    --output-dir target/perf-baseline-opengl
python tools/perf_harness.py --compositor vulkan --runs 3 --duration 3 \
    --output-dir target/perf-baseline-vulkan
python tools/perf_compare.py \
    --opengl target/perf-baseline-opengl/results.json \
    --vulkan target/perf-baseline-vulkan/results.json \
    --out target/perf-baseline-comparison.md
```

Baseline (800x600, 3 runs, 3s steady; ratio = Vulkan/OpenGL):

| fixture | wall ms GL | wall ms VK | ratio | cpu ms GL | cpu ms VK | ratio | RSS MB GL | RSS MB VK | ratio |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| text.html | 498.6 | 684.2 | 1.37 | 1000.0 | 1187.5 | 1.19 | 183.9 | 328.8 | 1.79 |
| images.html | 516.8 | 696.3 | 1.35 | 1062.5 | 1265.6 | 1.19 | 183.7 | 332.8 | 1.81 |
| gradients.html | 505.0 | 695.3 | 1.38 | 968.8 | 1281.2 | 1.32 | 188.0 | 321.0 | 1.71 |
| filters.html | 632.5 | 695.1 | 1.10 | 1375.0 | 1328.1 | 0.97 | 188.8 | 324.1 | 1.72 |
| blend.html | 627.8 | 693.4 | 1.10 | 1125.0 | 1218.8 | 1.08 | 187.0 | 328.8 | 1.76 |
| transforms.html | 438.1 | 689.7 | 1.57 | 750.0 | 1250.0 | 1.67 | 177.9 | 322.0 | 1.81 |
| svg.html | 443.4 | 707.4 | 1.60 | 812.5 | 1296.9 | 1.60 | 184.6 | 330.6 | 1.79 |
| scrolled.html | 442.1 | 697.2 | 1.58 | 812.5 | 1296.9 | 1.60 | 177.4 | 324.0 | 1.83 |

| steady fixture | cpu % GL | cpu % VK | ratio | RSS MB GL | RSS MB VK |
| --- | --- | --- | --- | --- | --- |
| animation-loop.html | 57.8 | 117.7 | 2.04 | 194.2 | 357.2 |

Findings:

- On this build the Vulkan backend is currently **more** expensive, not less:
  about 1.7-1.8x the RSS, about 2x the steady-state CPU, and 1.1-1.6x the
  startup wall time.
- `filters.html` is the one workload whose CPU is at parity (0.97x); everything
  else is 1.08-1.67x.
- Startup includes the `--output` readback and the CPU `present_pixels` copy, so
  it is not pure rendering time. Steady state is capture-free and is the better
  interactive proxy, but it is still CPU-only.
- GPU time is not instrumented. The next step is frame-level timing and a
  breakdown that separates WebRender CPU, command submission, GPU execution,
  readback and presentation. Until then these numbers locate the cost (CPU and
  memory, not GPU) but do not attribute it inside the frame.
- CPU is summed across Servo's processes (100% = one core).

The pixel-correctness suite remains the gate: a faster configuration that
changes rendering is not a pass. The harness verifies the flat page before
measuring for exactly that reason.

#### Frame-level instrumentation

Added an optional, env-gated per-frame profiler
(`components/paint/frame_profile.rs`, enabled with `WR_FRAME_PROFILE`; the
harness turns it on with `--profile`). It wraps the paint-thread boundaries and
reports cumulative per-frame averages every 60 frames:

| stage | what it covers |
| --- | --- |
| update | `Renderer::update` (display-list processing, resource prep) |
| render | `Renderer::render` (WebRender batching/encoding + wgpu submit) |
| readback | `read_pixels_rgba8` (GPU->CPU copy of the whole frame) |
| present | `present_pixels` (CPU upload into the GL framebuffer) |

GPU execution time is **not** collected. The profiler says so explicitly
(`GPU timing unavailable: timestamp queries not implemented`) rather than
reporting CPU submit time as GPU time. When disabled, each entry point is one
branch, so normal builds are unaffected.

Steady animation, 800x600, profiled (`--profile`; values include profiler
overhead and are for attribution, not throughput):

| stage | Vulkan ms/frame (med [min-max], 3 runs) | OpenGL ms/frame (1 run) |
| --- | --- | --- |
| update | 0.034 [0.033-0.041] | 0.303 |
| render | 0.960 [0.955-0.973] | 0.450 |
| readback | 2.619 [2.617-2.655] | 0.000 |
| present | 1.698 [1.690-1.701] | 0.000 |
| **total (paint thread)** | **5.31** | **0.75** |
| readback volume | 3.763 MB/frame | - |

Findings:

- The extra Vulkan paint-thread cost is almost entirely the presentation bridge:
  readback + present are **4.32 ms/frame**, and OpenGL has neither. At roughly
  80-95 fps that is about 320-360 MB/s of readback, which is the single largest
  per-frame cost.
- WebRender's own `render` is also about **2x** OpenGL (0.96 vs 0.45 ms), so a
  smaller part of the overhead is in wgpu encoding/submission, not the bridge.
- `update` is negligible on Vulkan; the OpenGL figure is larger and should be
  re-checked with more samples before reading anything into it.
- This answers "where is Vulkan spending more CPU". It does **not** answer "is
  Vulkan more interactive": that needs GPU execution time and frame latency,
  which are still unmeasured.

Caveats: one OpenGL sample; profiler overhead is included; paint-thread stages
do not sum to the process-tree CPU % because other threads do work too; the
3.763 MB/frame readback volume is the measured `pixels.len()` and is larger than
`width*height*4`, which is worth explaining separately.

Next for P4.3.5, in order:

1. Reduce or remove the readback/present bridge (the dominant cost).
2. Add GPU timestamp queries (asynchronous; report unavailable where the adapter
   lacks support) to separate GPU execution from submission.
3. Break the RSS gap down by allocation category (textures, buffers, pipelines,
   shaders, staging).

#### Readback volume, explained

The profiler now records the readback rectangle and both byte counts. The
"almost 2x" was CSS pixels versus device pixels, not a double copy:

- `--window-size=800x600` at dpr 1.5 has a content area of about 800x548 CSS,
  so the framebuffer is **1200x822 device pixels**.
- logical (tightly packed) = 1200 * 822 * 4 = 3,945,600 B = **3.763 MiB**.
- physical (staging buffer, rows padded to 256 B) =
  ceil(4800 / 256) * 256 * 822 = 4864 * 822 = 3,998,208 B = **3.813 MiB**.

There is one readback per frame and one surface; the padding adds about 1.3%.
`readback_mb` is the logical volume and `readback_phys_mb` the physical one.

#### Can wgpu own and present the window surface?

Not today, and not as a drop-in:

- The window surface belongs to surfman/GL. `WindowRenderingContext` creates a
  surfman GL surface for the window (rendering_context.rs:512), and presentation
  is a GL blit of the offscreen framebuffer into the window's background layer
  (gui.rs:699, `render_to_parent_callback`).
- The Vulkan path creates a `WgpuDevice` and draws into internal render-target
  textures. The adapter is requested with `compatible_surface: None`
  (wgpu.rs:1130), and `read_pixels` reads the bound internal target
  (wgpu.rs:3694). There is no `wgpu::Surface` or swapchain anywhere; the
  `NativeSurface` variants are internal render-target IDs (wgpu.rs:2420).
- Direct presentation would therefore need a wgpu surface/swapchain context
  built from the window handle, a wgpu present path that bypasses surfman for
  the Vulkan backend, and the wgpu renderer drawing into the surface texture.
  That is a real architecture change, not a switch. It would remove readback,
  upload and the row flip together, without GL/Vulkan external-memory interop.

Options, cheapest first:

1. **Copy minimization inside the current bridge.** `present_pixels` does a
   full-frame CPU `flip_rows` (allocates and copies ~3.76 MiB) before the GL
   upload; the flip is redundant if the blit flips instead, with `read_to_image`
   adjusted for screenshots. Also, read back/present only the dirty region when
   the compositor reports one (does not help a full-screen animation).
2. **Share the GPU texture.** wgpu renders into a texture that GL imports via
   external memory. Removes the CPU round-trip while keeping the GL window path;
   this is the interop that was deferred.
3. **wgpu owns the window surface.** Removes the bridge entirely; largest change.

The `present` stage (1.70 ms) is CPU flip + GL upload together. It is worth
splitting those two before choosing, and worth re-running this harness after any
change, since it is the same measurement that found the bridge in the first
place.

#### Copy minimization: the CPU row flip is gone

The redundant full-frame CPU flip has been removed:

- `Framebuffer::write_pixels` uploads the rows as they come (top-down) instead of
  calling `flip_rows`; the helper and its tests were deleted.
- `blit_framebuffer` takes a `flip_y` flag and reverses the source rows when it
  is set. `render_to_parent_callback` sets it only for Vulkan, because the
  OpenGL backend already draws bottom-up. The resize blit does not flip.
- `read_framebuffer_to_image` / `Framebuffer::read_to_image` take a `flip` flag.
  The offscreen context skips the flip for Vulkan (its framebuffer is already
  top-down) and keeps it for OpenGL and for the surfman window readback.

Steady animation, 800x600, 3 runs, profiled:

| stage | before (ms) | after (ms) |
| --- | --- | --- |
| update | 0.036 | 0.038 |
| render | 0.942 | 0.980 |
| readback | 2.632 | 2.565 |
| present | 1.710 | **0.252** |
| paint-thread total | 5.31 | **3.84** |

- The CPU flip was about 85% of `present`; the GL upload alone is only 0.25 ms.
- Paint-thread time fell about 28%. Process-tree steady CPU% moved modestly
  (about 107% to 99.5%), because the readback now dominates and other threads
  contribute to that metric.
- `readback` (2.56 ms) is now about two thirds of the remaining paint-thread
  cost and is the clear next target. Further gains need the readback to be
  asynchronous, shared, or eliminated (wgpu surface), not more CPU-side tuning.

Verification:

- The harness flat-pixel precondition still passes, so screenshot orientation is
  correct. Full Vulkan and OpenGL static coverage and both window lifecycle
  sessions pass.
- The presentation blit was checked on the real screen, not just the offscreen
  framebuffer: a top-half-red / bottom-half-blue page was captured with a screen
  grab, and red is above blue for both backends, so the window is not flipped.
