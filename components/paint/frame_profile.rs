/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Optional per-frame profiling of the Vulkan presentation bridge.
//!
//! Enabled with the `WR_FRAME_PROFILE` environment variable. When disabled every
//! entry point is a single branch, so it does not affect normal rendering.
//!
//! GPU execution time is not collected: timestamp queries are not wired up in
//! this backend yet, and CPU submission time is not a substitute for it.

use std::sync::OnceLock;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

const REPORT_INTERVAL: u64 = 60;

fn enabled() -> bool {
    static ENABLED: OnceLock<bool> = OnceLock::new();
    *ENABLED.get_or_init(|| {
        let on = std::env::var_os("WR_FRAME_PROFILE").is_some();
        if on {
            eprintln!(
                "[FRAMEPROF] per-frame profiling enabled \
                 (GPU timing unavailable: timestamp queries not implemented)"
            );
        }
        on
    })
}

pub(crate) fn is_enabled() -> bool {
    enabled()
}

static FRAMES: AtomicU64 = AtomicU64::new(0);
static UPDATE_NS: AtomicU64 = AtomicU64::new(0);
static RENDER_NS: AtomicU64 = AtomicU64::new(0);
static READBACK_NS: AtomicU64 = AtomicU64::new(0);
static PRESENT_NS: AtomicU64 = AtomicU64::new(0);
static READBACK_BYTES: AtomicU64 = AtomicU64::new(0);
static READBACK_PHYS_BYTES: AtomicU64 = AtomicU64::new(0);
static READBACK_WIDTH: AtomicU64 = AtomicU64::new(0);
static READBACK_HEIGHT: AtomicU64 = AtomicU64::new(0);

/// Matches `COPY_ROW_ALIGNMENT` in the wgpu backend: the staging buffer pads
/// every row to this many bytes, so the physical transfer is larger than the
/// tightly packed logical frame.
const COPY_ROW_ALIGNMENT: u64 = 256;
const BYTES_PER_TEXEL: u64 = 4;

fn add(counter: &AtomicU64, duration: Duration) {
    let nanos = duration.as_nanos().min(u64::MAX as u128) as u64;
    counter.fetch_add(nanos, Ordering::Relaxed);
}

pub(crate) fn record_update(duration: Duration) {
    if enabled() {
        add(&UPDATE_NS, duration);
    }
}

pub(crate) fn record_render(duration: Duration) {
    if enabled() {
        add(&RENDER_NS, duration);
    }
}

pub(crate) fn record_readback(duration: Duration, bytes: usize, width: u32, height: u32) {
    if enabled() {
        add(&READBACK_NS, duration);
        READBACK_BYTES.fetch_add(bytes as u64, Ordering::Relaxed);
        let row = u64::from(width) * BYTES_PER_TEXEL;
        let padded = row.div_ceil(COPY_ROW_ALIGNMENT) * COPY_ROW_ALIGNMENT;
        READBACK_PHYS_BYTES.fetch_add(padded * u64::from(height), Ordering::Relaxed);
        READBACK_WIDTH.store(u64::from(width), Ordering::Relaxed);
        READBACK_HEIGHT.store(u64::from(height), Ordering::Relaxed);
    }
}

pub(crate) fn record_present(duration: Duration) {
    if enabled() {
        add(&PRESENT_NS, duration);
    }
}

/// Call once at the end of every painted frame.
pub(crate) fn frame_done() {
    if !enabled() {
        return;
    }
    let frames = FRAMES.fetch_add(1, Ordering::Relaxed) + 1;
    if frames % REPORT_INTERVAL != 0 {
        return;
    }
    let per_frame_ms = |counter: &AtomicU64| {
        counter.load(Ordering::Relaxed) as f64 / frames as f64 / 1_000_000.0
    };
    let readback_mb =
        READBACK_BYTES.load(Ordering::Relaxed) as f64 / frames as f64 / (1024.0 * 1024.0);
    let readback_phys_mb =
        READBACK_PHYS_BYTES.load(Ordering::Relaxed) as f64 / frames as f64 / (1024.0 * 1024.0);
    let width = READBACK_WIDTH.load(Ordering::Relaxed);
    let height = READBACK_HEIGHT.load(Ordering::Relaxed);
    eprintln!(
        "[FRAMEPROF] frames={frames} update_ms={:.3} render_ms={:.3} readback_ms={:.3} \
         present_ms={:.3} readback_mb={:.3} readback_phys_mb={:.3} readback_size={width}x{height}",
        per_frame_ms(&UPDATE_NS),
        per_frame_ms(&RENDER_NS),
        per_frame_ms(&READBACK_NS),
        per_frame_ms(&PRESENT_NS),
        readback_mb,
        readback_phys_mb,
    );
}
