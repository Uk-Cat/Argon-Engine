# Vulkan Backend Optimization Roadmap — Servo/WebRender Port

**Audit Scope:** Core Vulkan backend in `components/paint/`, `components/shared/paint/`, and `ports/servoshell/desktop/`.  
**Architecture:** WebRender + wgpu (Vulkan) → offscreen texture → CPU readback → OpenGL upload → window blit.

---

## Executive Summary

The current Vulkan backend **does not actually use Vulkan for presentation**. It renders via WebRender/wgpu to a Vulkan texture, then **reads back the entire frame to CPU memory** (`renderer.read_pixels_rgba8`), **uploads to an OpenGL texture** (`Framebuffer::write_pixels`), and **blits to the window**. This GPU→CPU→GPU round-trip dominates frame time and negates Vulkan's advantages.

**Ranked by expected frame-time impact:**

---

## 1. [Priority: Critical] Full-Frame CPU Readback + OpenGL Re-upload

- **Location:** `components/paint/painting_backend.rs:146-181` (`copy_frame_to_context`), `components/shared/paint/rendering_context.rs:1059-1064` (`present_pixels`), `components/shared/paint/rendering_context.rs:761-797` (`Framebuffer::write_pixels`)
- **Current Behavior:**  
  ```rust
  // painting_backend.rs:172
  let pixels = renderer.read_pixels_rgba8(rect);  // GPU → CPU (staging buffer map)
  // rendering_context.rs:1063
  self.framebuffer.borrow().write_pixels(pixels, size);  // CPU → OpenGL texture (glTexSubImage2D)
  // rendering_context.rs:943 (blit_framebuffer)
  gl.blit_framebuffer(...);  // OpenGL texture → window framebuffer
  ```
- **Why It Hurts:**  
  - **GPU stall:** `read_pixels_rgba8` forces `vkQueueSubmit` + `vkWaitForFences` + `vkMapMemory` — serializes GPU and CPU.
  - **Memory bandwidth:** 4 bytes × W × H × 2 (readback + upload) per frame. At 1920×1080 ≈ 16 MB/frame readback + 16 MB upload = **32 MB/frame PCIe traffic**.
  - **CPU overhead:** `glTexSubImage2D` incurs driver-side format conversion, validation, and copy.
  - **No async overlap:** Frame N+1 cannot start recording until readback completes.
  - **OpenGL/Vulkan interop:** Two separate devices, no semaphore/timeline sync — implicit `glFinish`/`vkDeviceWaitIdle` likely.

- **Concrete Implementation Plan:**
  1. **Eliminate CPU readback entirely.** Share the Vulkan image with the presenter via **VK_EXT_external_memory / VK_KHR_external_memory_win32 / VK_KHR_external_memory_fd** (depending on OS).
  2. **Create a `VulkanRenderingContext`** that owns a `VkDevice`, `VkQueue`, and a **swapchain of `VkImage`s** (or `wgpu::Texture` with `TextureUses::COPY_SRC | TextureUses::RENDER_ATTACHMENT | TextureUses::TEXTURE_BINDING`).
  3. **WebRender/wgpu renders directly into the swapchain image** (or a texture aliased to it via `VkImageMemoryBarrier`).
  4. **Present via `vkQueuePresentKHR`** — zero copies, zero CPU involvement.
  5. **If OS compositor requires OpenGL** (e.g., X11/Wayland without dmabuf), use **VK_KHR_external_semaphore + VK_KHR_external_fence** to sync Vulkan render → OpenGL blit **on GPU**, not CPU. `glEGLImageTargetTexture2DOES` + `VkExportMemoryAllocateInfoKHR` + `VkImportMemoryFdInfoKHR`.

- **Validation & Measurement:**
  - **Vulkan Validation Layers:** `VK_LAYER_KHRONOS_validation` — check for `VUID-vkQueuePresentKHR-pWaitSemaphores-parameter`, layout transitions (`VK_IMAGE_LAYOUT_PRESENT_SRC_KHR`).
  - **RenderDoc:** Capture frame — verify **zero `vkCmdCopyImageToBuffer`**, **zero `vkMapMemory`**, single `vkQueuePresentKHR`.
  - **Tracy/Perfetto:** Mark `WR_render`, `Vk_present` — expect **< 1 ms GPU→present latency** at 60 Hz.
  - **Frame-time delta:** Before/after `WR_FRAME_PROFILE=1` — `readback_ms` and `present_ms` should drop to **~0**.

---

## 2. [Priority: High] `UploadMethod::Immediate` — No Staging Buffer Pooling

- **Location:** `components/paint/painting_backend.rs:99-102`
  ```rust
  Self::Vulkan => UploadMethod::Immediate,
  ```
- **Current Behavior:** Every texture upload (images, glyphs, canvas) goes through `UploadMethod::Immediate` → wgpu creates a **staging buffer per upload**, maps, copies, submits, waits. No pooling, no reuse.
- **Why It Hurts:**  
  - **Allocation churn:** `vkCreateBuffer` + `vkAllocateMemory` per upload (or wgpu pool fragmentation).
  - **Sync overhead:** Each upload = `vkQueueSubmit` + fence wait.
  - **No batching:** Small uploads (glyphs, icons) cannot be coalesced.

- **Concrete Implementation Plan:**
  1. **Switch to `UploadMethod::Staged` with a persistent ring buffer** (wgpu `BufferUses::COPY_SRC | MAP_WRITE`).
  2. **Implement `TextureUploader` trait** in WebRender's wgpu backend: single `vkCmdCopyBufferToImage` per frame with multiple regions.
  3. **Use `VK_KHR_maintenance4` / `VK_EXT_host_image_copy`** if available — direct `vkMapMemory` into image (no staging buffer).
  4. **Lifetime:** `Arc<Mutex<StagingRing>>` shared across `Painter`s; reset per frame after `vkQueueSubmit`.

- **Validation & Measurement:**
  - **RenderDoc:** Count `vkCreateBuffer`/`vkAllocateMemory` per frame — should be **0** after warmup.
  - **Tracy:** `staging_upload` span — batch all copies into **one `vkCmdCopyBufferToImage`**.
  - **Frame-time:** Texture-heavy pages (image galleries) — expect **30–50% CPU submission reduction**.

---

## 3. [Priority: High] Descriptor Set Churn — No Bindless / Push Constants

- **Location:** WebRender/wgpu backend (external crate, but called via `webrender::WgpuDevice`). Servo-side: `components/paint/painter.rs:280-283` (renderer creation), `components/paint/webrender_external_images.rs:83-90` (WebGL texture binding).
- **Current Behavior:**  
  - WebRender wgpu backend creates **new `VkDescriptorSet` per draw call** (via `wgpu::BindGroup`).
  - WebGL external images: `lock_swap_chain` → `create_texture` → `glGenTextures` → `glBindTexture` **per frame per WebGL context**.
- **Why It Hurts:**  
  - **CPU overhead:** `vkAllocateDescriptorSets` + `vkUpdateDescriptorSets` per draw.
  - **GPU overhead:** `vkCmdBindDescriptorSets` per draw — pipeline cache misses.
  - **WebGL interop:** OpenGL texture → Vulkan sampler requires **external memory import** (not implemented — falls back to CPU readback).

- **Concrete Implementation Plan:**
  1. **Enable WebRender's `bindless` feature** (requires `descriptor_indexing` + `shaderSampledImageArrayNonUniformIndexing`).
  2. **Push constants for per-draw data** (transform, clip, color) — WebRender already supports this via `PushConstant` in shaders.
  3. **WebGL/Vulkan interop:** Implement `VK_KHR_external_memory` + `VK_KHR_external_semaphore` for WebGL textures:
     - `surfman` → `VkImage` via `VkImportMemoryFdInfoKHR` (Linux) / `VkImportMemoryWin32HandleInfoKHR` (Windows).
     - `VkSampler` in bindless array — **zero CPU copies**.
  4. **Descriptor pool:** Single `VkDescriptorPool` with `VK_DESCRIPTOR_POOL_CREATE_FREE_DESCRIPTOR_SET_BIT` + `VK_DESCRIPTOR_POOL_CREATE_UPDATE_AFTER_BIND_BIT` (for bindless).

- **Validation & Measurement:**
  - **RenderDoc:** `vkCmdBindDescriptorSets` count — should be **1 per pipeline change**, not per draw.
  - **Vulkan Validation:** `VUID-vkCmdBindDescriptorSets-pDescriptorSets-parameter` — no `VK_ERROR_OUT_OF_POOL_MEMORY`.
  - **Frame-time:** Complex pages (many images, WebGL) — expect **20–30% CPU submission reduction**.

---

## 4. [Priority: Medium] Synchronization — Broad Barriers & Missing Async Transfer

- **Location:** `components/paint/painter.rs:445-473` (`render` — `renderer.update()`, `renderer.render()`, `present_frame`), `components/shared/paint/rendering_context.rs:906-957` (`blit_framebuffer`).
- **Current Behavior:**  
  - `renderer.update()` + `renderer.render()` — WebRender/wgpu inserts **implicit barriers** (likely `VK_PIPELINE_STAGE_ALL_COMMANDS_BIT`).
  - `read_pixels_rgba8` — implicit `vkQueueWaitIdle` (staging buffer map).
  - `blit_framebuffer` — OpenGL `glBlitFramebuffer` with no explicit sync to Vulkan render.
- **Why It Hurts:**  
  - **Pipeline stalls:** `ALL_COMMANDS_BIT` forces full GPU drain.
  - **No transfer/compute overlap:** Texture uploads (transfer queue) cannot run concurrent with fragment shading.
  - **Cross-device sync:** Vulkan render → OpenGL blit has **no semaphore** — driver inserts full wait.

- **Concrete Implementation Plan:**
  1. **Split queues:** `GraphicsQueue` (render) + `TransferQueue` (uploads) + `PresentQueue` (present).
  2. **Fine-grained barriers:**  
     - Render → Transfer: `VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT` → `VK_PIPELINE_STAGE_TRANSFER_BIT`, `VK_ACCESS_SHADER_READ_BIT` → `VK_ACCESS_TRANSFER_WRITE_BIT`.
     - Transfer → Present: `VK_PIPELINE_STAGE_TRANSFER_BIT` → `VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT`.
  3. **Timeline semaphores (`VK_KHR_timeline_semaphore`):** Frame N render → Frame N present → Frame N+1 acquire.
  4. **Async texture upload:** `wgpu::Queue::write_texture` on transfer queue; signal `VkSemaphore` when done; graphics queue waits.

- **Validation & Measurement:**
  - **RenderDoc:** Barrier tracker — verify **no `ALL_COMMANDS_BIT`**, correct stage/access masks.
  - **NVIDIA Nsight / Radeon GPU Profiler:** Timeline view — **transfer queue active while graphics queue renders**.
  - **Frame-time:** Heavy animation — expect **5–10% GPU utilization improvement**.

---

## 5. [Priority: Medium] `OffscreenRenderingContext` Double Blit (OpenGL → OpenGL)

- **Location:** `components/shared/paint/rendering_context.rs:882-957` (`render_to_parent_callback`, `blit_framebuffer`).
- **Current Behavior:**  
  - Vulkan → CPU → OpenGL texture (FBO) → `glBlitFramebuffer` to window FBO.
  - Even for OpenGL backend, `OffscreenRenderingContext` does **extra FBO blit** (lines 892-901: `flip_y` logic).
- **Why It Hurts:**  
  - **Extra GPU blit** per frame (memory bandwidth).
  - **OpenGL state changes:** `glBindFramebuffer`, `glScissor`, `glEnable/Disable` per WebView.
  - **No direct scanout:** Window surface not used as WebRender target.

- **Concrete Implementation Plan:**
  1. **OpenGL backend:** Render directly to window surface (`WindowRenderingContext`) — remove `OffscreenRenderingContext` for single-WebView case.
  2. **Multi-WebView:** Use **single large FBO** (atlas) + one blit, or **Vulkan backend with swapchain** (see #1).
  3. **If Offscreen needed:** `glInvalidateFramebuffer` after blit to avoid resolve.

- **Validation & Measurement:**
  - **RenderDoc:** Count `glBlitFramebuffer` calls — target **1 per frame**.
  - **Frame-time:** Multi-tab — expect **2–3 ms reduction** at 4K.

---

## 6. [Priority: Low] Frame Profiling — GPU Timestamps Not Wired

- **Location:** `components/paint/frame_profile.rs:10-11`
  ```rust
  //! GPU execution time is not collected: timestamp queries are not wired up in
  //! this backend yet, and CPU submission time is not a substitute for it.
  ```
- **Current Behavior:** Only CPU-side `Instant::now()` for `update`, `render`, `readback`, `present`.
- **Why It Hurts:** Cannot correlate CPU spikes with GPU bubbles; no visibility into `vkQueueSubmit` latency.

- **Concrete Implementation Plan:**
  1. **Add `VkQueryPool` with `VK_QUERY_TYPE_TIMESTAMP`** in `VulkanRenderingContext` (new type).
  2. **Write timestamps** at: render start, render end, transfer start, transfer end, present.
  3. **Read back asynchronously** (2-frame latency) via `vkGetQueryPoolResults` with `VK_QUERY_RESULT_WAIT_BIT`.
  4. **Expose via `frame_profile.rs`** — `record_gpu_render`, `record_gpu_transfer`, `record_gpu_present`.

- **Validation & Measurement:**
  - **Tracy/Perfetto:** GPU timeline — verify **no overlap gaps**, correct pipeline stages.
  - **RenderDoc:** Timestamp queries — confirm **< 16 ms frame budget** on GPU.

---

## 7. [Priority: Low] WebGPU Integration — Separate Device, No Resource Sharing

- **Location:** `components/constellation/constellation.rs:238-246` (`WebRenderWGPU`), `components/webgpu/wgpu_thread.rs:73-141` (wgpu-core Global).
- **Current Behavior:**  
  - WebGPU (`wgpu-core`) creates **separate `VkDevice`** from WebRender's wgpu device.
  - External images via `WebGpuExternalImageMap` — **CPU copy** (mapped buffer → WebRender texture).
- **Why It Hurts:**  
  - **Two Vulkan devices** = double memory, no shared heaps, no semaphore sync.
  - **WebGPU → WebRender texture** = `vkMapMemory` + `vkCmdCopyBufferToImage` per frame.

- **Concrete Implementation Plan:**
  1. **Share `VkDevice`/`VkPhysicalDevice`** between WebRender wgpu and WebGPU wgpu-core.
  2. **Use `VK_KHR_external_memory` + `VK_KHR_external_semaphore`** for texture sharing.
  3. **WebGPU `GPUExternalTexture`** → WebRender bindless array — zero copy.

- **Validation & Measurement:**
  - **RenderDoc:** Single `VkDevice` — verify **shared `VkDeviceMemory`** for external textures.
  - **Frame-time:** WebGPU + WebRender page — expect **elimination of copy spike**.

---

## Implementation Order & Dependencies

| Phase | Tasks | Blocks |
|-------|-------|--------|
| **0** | Add `VulkanRenderingContext` skeleton (new file), implement `RenderingContext` trait with `vkQueuePresentKHR` | — |
| **1** | **Eliminate CPU readback** — Wire WebRender/wgpu → swapchain image → `vkQueuePresentKHR` | #1 (Critical) |
| **2** | **Staging ring buffer** — Replace `UploadMethod::Immediate` with pooled staging | #2 (High) |
| **3** | **Bindless descriptors** — Enable `descriptor_indexing` in WebRender/wgpu shaders | #3 (High) |
| **4** | **Fine-grained sync** — Split queues, timeline semaphores | #4 (Medium) |
| **5** | **Remove Offscreen blit** — Direct scanout or single atlas blit | #5 (Medium) |
| **6** | **GPU timestamps** — Wire `VkQueryPool` into `frame_profile` | #6 (Low) |
| **7** | **Unify WebGPU + WebRender devices** — Share `VkDevice`, external memory | #7 (Low) |

---

## Validation Checklist (Per Phase)

- [ ] **Vulkan Validation Layers** clean (no errors/warnings)
- [ ] **RenderDoc capture** — zero CPU readback, single present, correct barriers
- [ ] **Tracy/Perfetto** — GPU/CPU timeline shows overlap, no idle bubbles
- [ ] **`WR_FRAME_PROFILE=1`** — `readback_ms ≈ 0`, `present_ms < 1 ms`
- [ ] **Frame-time regression test** (Talos/PageLoad) — **≥ 15% improvement** on image-heavy sites
- [ ] **WebGL/WebGPU conformance** — no visual regressions, external textures render correctly

---

## Files to Modify (Primary)

| File | Role |
|------|------|
| `components/shared/paint/rendering_context.rs` | Add `VulkanRenderingContext`; remove `OffscreenRenderingContext` for Vulkan |
| `components/paint/painting_backend.rs` | Replace `copy_frame_to_context` with direct present; change `UploadMethod` |
| `components/paint/painter.rs` | Use `VulkanRenderingContext`; remove `present_frame` call for Vulkan |
| `ports/servoshell/desktop/headed_window.rs` | Create `VulkanRenderingContext` instead of `OffscreenRenderingContext` |
| `components/paint/frame_profile.rs` | Add GPU timestamp recording |
| WebRender (external) | `wgpu` backend: bindless, staging ring, timeline semaphores, external memory |

---

## Risk Mitigation

- **Incremental rollout:** Gate behind `dom_vulkan_compositor_enabled` pref; fallback to OpenGL path.
- **Platform coverage:** Start with Windows (VK_KHR_external_memory_win32) + Linux (VK_KHR_external_memory_fd + dmabuf).
- **WebRender upstream:** Coordinate with `webrender` crate for bindless/staging changes — may require upstream PRs.
- **Testing:** Headless CI with `vulkan` feature + `WR_FRAME_PROFILE=1`; compare frame profiles pre/post.