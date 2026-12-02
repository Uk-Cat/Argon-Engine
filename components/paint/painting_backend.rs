/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! The backend that a painter draws the page with.
//!
//! The rendering context describes which backend owns the page (see
//! [`paint_api::rendering_context::RenderingBackend`]). This module turns that
//! description into the parts of a painter that are specific to a backend: the
//! WebRender renderer, the texture upload method, the external images the
//! backend can sample, and the way the frame reaches the context.
//!
//! The Vulkan backend draws the page into a texture of its own. The pixels of
//! that texture are copied into the framebuffer of the context before the
//! context presents it. The copy is a temporary boundary: it costs a readback
//! of the texture, a transfer of the pixels to the CPU and an upload into the
//! framebuffer of the context, and it waits for the frame. The rows are not
//! flipped on the CPU; the blit to the window flips them instead. The bridge
//! lives here, behind the painter, so that a backend that shares its texture
//! with the presenter can replace it without changing the renderer.

use std::rc::Rc;

use gleam::gl;
#[cfg(not(feature = "vulkan"))]
use log::error;
#[cfg(feature = "vulkan")]
use log::warn;
use paint_api::rendering_context::{RenderingBackend, RenderingContext};
use webrender::{
    ONE_TIME_USAGE_HINT, RenderApiSender, Renderer, RendererError, UploadMethod, WebRenderOptions,
};
use webrender_api::RenderNotifier;
#[cfg(feature = "vulkan")]
use webrender_api::units::{DeviceIntSize, FramebufferIntRect, FramebufferIntSize};

/// The backend that a painter draws the page with.
///
/// Unlike [`RenderingBackend`], which describes which backend owns a rendering
/// context, this is the backend that this build can actually draw with. The
/// `Vulkan` variant only exists when the `vulkan` feature of this crate is
/// enabled, because that is the feature that builds the Vulkan device of
/// WebRender.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum PaintingBackend {
    /// WebRender draws the page with OpenGL, into the framebuffer of the
    /// context, and the context presents that framebuffer.
    OpenGl,
    /// WebRender draws the page with Vulkan, into a texture of its own. The
    /// painter copies the pixels of that texture into the framebuffer of the
    /// context, which presents it.
    #[cfg(feature = "vulkan")]
    Vulkan,
}

impl PaintingBackend {
    /// The backend that this build can draw with, for the backend that the
    /// rendering context asks for.
    ///
    /// A build without the `vulkan` feature cannot create the Vulkan device of
    /// WebRender, so it keeps drawing with OpenGL and says so.
    pub(crate) fn available(requested: RenderingBackend) -> Self {
        match requested {
            RenderingBackend::OpenGl => Self::OpenGl,
            #[cfg(feature = "vulkan")]
            RenderingBackend::Vulkan => Self::Vulkan,
            #[cfg(not(feature = "vulkan"))]
            RenderingBackend::Vulkan => {
                error!(
                    "The Vulkan backend was requested, but this build does not include it. \
                     Build with the `vulkan` feature to use it. Drawing with OpenGL instead."
                );
                Self::OpenGl
            },
        }
    }

    /// Whether the backend can sample the textures of OpenGL.
    ///
    /// The images of WebGL and of the GL accelerated video are native textures
    /// of OpenGL. The Vulkan backend draws with another device and cannot
    /// sample them, so they are only offered to the OpenGL backend.
    pub(crate) fn supports_gl_textures(self) -> bool {
        matches!(self, Self::OpenGl)
    }

    /// The method that the backend uploads textures with.
    pub(crate) fn upload_method(self, gl_renderer: &str) -> UploadMethod {
        match self {
            Self::OpenGl => {
                // Use the same texture upload method as Gecko with ANGLE:
                // https://searchfox.org/mozilla-central/source/gfx/webrender_bindings/src/bindings.rs#1215-1219
                if gl_renderer.starts_with("ANGLE") {
                    UploadMethod::Immediate
                } else {
                    UploadMethod::Staged(ONE_TIME_USAGE_HINT)
                }
            },
            // The Vulkan backend uploads every texture on the spot.
            #[cfg(feature = "vulkan")]
            Self::Vulkan => UploadMethod::Immediate,
        }
    }

    /// Creates the WebRender renderer of the backend.
    pub(crate) fn create_renderer(
        self,
        gl: Rc<dyn gl::Gl>,
        notifier: Box<dyn RenderNotifier>,
        options: WebRenderOptions,
    ) -> Result<(Renderer, RenderApiSender), RendererError> {
        match self {
            Self::OpenGl => webrender::create_webrender_instance(gl, notifier, options, None),
            #[cfg(feature = "vulkan")]
            Self::Vulkan => {
                let device = webrender::WgpuDevice::new()
                    .expect("Unable to create the Vulkan device of WebRender.");
                webrender::create_webrender_instance_with_device(
                    Box::new(device),
                    notifier,
                    options,
                    None,
                )
            },
        }
    }

    /// Copies the frame of the backend into the framebuffer of the context, if
    /// the backend draws the page into a texture of its own.
    #[cfg_attr(not(feature = "vulkan"), allow(unused_variables))]
    pub(crate) fn present_frame(self, renderer: &mut Renderer, context: &dyn RenderingContext) {
        match self {
            Self::OpenGl => {},
            #[cfg(feature = "vulkan")]
            Self::Vulkan => copy_frame_to_context(renderer, context),
        }
    }
}

/// Copies the pixels of the last frame of the renderer into the framebuffer of
/// the context.
///
/// The renderer draws into a texture of its own, so the pixels of that texture
/// are read back and copied into the framebuffer of the context, which is the
/// one that is presented.
#[cfg(feature = "vulkan")]
fn copy_frame_to_context(renderer: &mut Renderer, context: &dyn RenderingContext) {
    let size = context.size();
    if size.width == 0 || size.height == 0 {
        return;
    }

    // The framebuffer of the context has the size of the context, and the
    // pixels are copied into it as a whole. A frame of another size would not
    // fit, so it is not copied.
    let context_size = DeviceIntSize::new(size.width as i32, size.height as i32);
    if renderer.device_size() != Some(context_size) {
        warn!(
            "The renderer drew a frame of {:?}, but the context is {context_size:?}. \
             Not copying the frame.",
            renderer.device_size(),
        );
        return;
    }

    let rect = FramebufferIntRect::from_size(FramebufferIntSize::new(
        size.width as i32,
        size.height as i32,
    ));
    let profile = crate::frame_profile::is_enabled();
    let start = std::time::Instant::now();
    let pixels = renderer.read_pixels_rgba8(rect);
    if profile {
        crate::frame_profile::record_readback(start.elapsed(), pixels.len(), size.width, size.height);
    }
    let start = std::time::Instant::now();
    context.present_pixels(&pixels, size);
    if profile {
        crate::frame_profile::record_present(start.elapsed());
    }
}
