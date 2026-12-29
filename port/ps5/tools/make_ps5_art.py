#!/usr/bin/env python3
"""The PS5 home screen's pictures for the app, from the pictures in port/ps5/art:

    icon.jpg      -> sce_sys/icon0.png   the tile: 512x512 PNG
    backdrop.jpg  -> sce_sys/pic0.dds    the picture behind the selected tile, and
                     sce_sys/pic1.dds    the one shown while the app starts: 3840x2160, BC7, no mipmaps

    python make_ps5_art.py          (needs Pillow and numpy)

The DDS files are packed here, with BC7's mode 6 only (one pair of end colours a 4x4 block, 16 steps between them):
plenty for a photograph at this size, and no other tool is needed. package.sh copies the three files into the app."""
import os
import struct

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "..", "art")
SYS = os.path.join(HERE, "..", "sce_sys")
WEIGHTS = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], np.float32)


def fit(image, w, h):
    """Scaled to cover w x h, centred, cropped."""
    scale = max(w / image.width, h / image.height)
    scaled = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
    x, y = (scaled.width - w) // 2, (scaled.height - h) // 2
    return scaled.crop((x, y, x + w, y + h))


def bc7_mode6(rgb):
    """rgb: h x w x 3 uint8, both sizes multiples of 4. Returns the blocks' bytes (opaque: alpha 255)."""
    h, w, _ = rgb.shape
    px = rgb.reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3).astype(np.float32)
    mean = px.mean(1, keepdims=True)
    d = px - mean
    # the direction the block's colours spread along: a few rounds of power iteration on their covariance
    cov = np.einsum("bpi,bpj->bij", d, d)
    axis = np.tile(np.array([0.577, 0.577, 0.577], np.float32), (len(px), 1)) + d[:, 0, :] * 0.01
    for _ in range(6):
        axis = np.einsum("bij,bj->bi", cov, axis)
        axis /= np.maximum(np.linalg.norm(axis, axis=1, keepdims=True), 1e-6)
    t = np.einsum("bpi,bi->bp", d, axis)
    lo = mean[:, 0, :] + axis * t.min(1, keepdims=True)
    hi = mean[:, 0, :] + axis * t.max(1, keepdims=True)
    # end colours: 7 bits and a shared low bit, which is 1 so that alpha (127, 1) is exactly 255
    q0 = np.clip(np.rint((lo - 1) / 2), 0, 127).astype(np.int64)
    q1 = np.clip(np.rint((hi - 1) / 2), 0, 127).astype(np.int64)
    e0 = (q0 * 2 + 1).astype(np.float32)
    e1 = (q1 * 2 + 1).astype(np.float32)
    # each pixel's step: where it falls between the two end colours as they will be decoded
    span = e1 - e0
    length = np.maximum((span * span).sum(1, keepdims=True), 1e-6)
    f = np.einsum("bpi,bi->bp", px - e0[:, None, :], span) / length          # 0 at e0, 1 at e1
    idx = np.abs(f[:, :, None] * 64 - WEIGHTS[None, None, :]).argmin(2).astype(np.int64)
    # the first pixel's step is stored in 3 bits: under 8, or the ends swap
    swap = idx[:, 0] >= 8
    idx[swap] = 15 - idx[swap]
    q0[swap], q1[swap] = q1[swap].copy(), q0[swap].copy()
    u = np.uint64
    lo64 = np.full(len(px), 1 << 6, np.uint64)
    for k, v in enumerate((q0[:, 0], q1[:, 0], q0[:, 1], q1[:, 1], q0[:, 2], q1[:, 2])):
        lo64 |= v.astype(np.uint64) << u(7 + 7 * k)
    lo64 |= u(127) << u(49)
    lo64 |= u(127) << u(56)
    lo64 |= u(1) << u(63)                                                      # the first end's low bit
    hi64 = np.full(len(px), 1, np.uint64)                                      # the second's
    hi64 |= idx[:, 0].astype(np.uint64) << u(1)
    for k in range(1, 16):
        hi64 |= idx[:, k].astype(np.uint64) << u(4 * k)
    return np.stack([lo64, hi64], 1).astype("<u8").tobytes()


def dds_bc7(image):
    w, h = image.size
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000      # caps, height, width, pixel format, mipmaps, linear size
    linear = w // 4 * (h // 4) * 16
    head = struct.pack("<4sIIIIIII", b"DDS ", 124, flags, h, w, linear, 1, 1) + b"\0" * 44
    head += struct.pack("<II4sIIIII", 32, 0x4, b"DX10", 0, 0, 0, 0, 0)
    head += struct.pack("<IIIII", 0x1000, 0, 0, 0, 0)
    head += struct.pack("<IIIII", 98, 3, 0, 1, 1)             # BC7_UNORM, 2D, one picture, straight alpha
    assert len(head) == 148
    blocks = bc7_mode6(np.asarray(image.convert("RGB")))
    assert len(blocks) == linear
    return head + blocks


def main():
    os.makedirs(SYS, exist_ok=True)
    icon = fit(Image.open(os.path.join(ART, "icon.jpg")).convert("RGB"), 512, 512)
    icon.save(os.path.join(SYS, "icon0.png"), optimize=True)
    back = fit(Image.open(os.path.join(ART, "backdrop.jpg")).convert("RGB"), 3840, 2160)
    data = dds_bc7(back)
    for name in ("pic0.dds", "pic1.dds"):
        open(os.path.join(SYS, name), "wb").write(data)
    print("wrote sce_sys/icon0.png (512x512), pic0.dds and pic1.dds (3840x2160 BC7, %d bytes each)" % len(data))


if __name__ == "__main__":
    main()
