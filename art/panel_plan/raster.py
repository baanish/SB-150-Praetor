"""Flat pictures of the triangle model: which face is outermost at each pixel, then what is drawn on it."""
import math
import numpy as np
from PIL import Image


def gbuffer(P, ids, right, up, toward, box, px):
    """toward: the way to the eye. box: (right min, right max, up min, up max). Returns the face at each pixel (-1 none), top row first."""
    u0, u1, v0, v1 = box
    W, H = int(round((u1 - u0) * px)), int(round((v1 - v0) * px))
    R, U, T = (np.array(a, np.float32) for a in (right, up, toward))
    X, Y, Z = (P @ R - u0) * px, (v1 - P @ U) * px, P @ T
    zb, fb = np.full(W * H, -1e9, np.float32), np.full(W * H, -1, np.int32)
    lo = np.stack([np.floor(X.min(1) - .5), np.floor(Y.min(1) - .5)], 1).astype(int)
    hi = np.stack([np.ceil(X.max(1) - .5), np.ceil(Y.max(1) - .5)], 1).astype(int)
    lo = np.maximum(lo, 0); hi = np.minimum(hi, [W - 1, H - 1])
    det = (X[:, 1] - X[:, 0]) * (Y[:, 2] - Y[:, 0]) - (X[:, 2] - X[:, 0]) * (Y[:, 1] - Y[:, 0])
    ok = (lo <= hi).all(1) & (np.abs(det) > 1e-7)
    size = (hi - lo + 1).max(1)
    order = np.flatnonzero(ok)
    order = order[np.argsort(size[order], kind="stable")]
    at = 0
    while at < len(order):
        s = size[order[at]]
        top = 2 ** math.ceil(math.log2(max(s, 1)))
        end = np.searchsorted(size[order], top, "right")
        n = max(1, 1500000 // (top * top))
        end = min(end, at + n)
        t = order[at:end]; at = end
        k = int(size[t].max())
        gx, gy = np.meshgrid(np.arange(k), np.arange(k))
        x = lo[t, 0][:, None] + gx.ravel()[None]; y = lo[t, 1][:, None] + gy.ravel()[None]
        inside = (x <= hi[t, 0][:, None]) & (y <= hi[t, 1][:, None])
        a, b, c, d = X[t, 1] - X[t, 0], X[t, 2] - X[t, 0], Y[t, 1] - Y[t, 0], Y[t, 2] - Y[t, 0]
        fx, fy = x + .5 - X[t, 0][:, None], y + .5 - Y[t, 0][:, None]
        w1 = (fx * d[:, None] - fy * b[:, None]) / det[t][:, None]
        w2 = (fy * a[:, None] - fx * c[:, None]) / det[t][:, None]
        e = 1e-3
        inside &= (w1 >= -e) & (w2 >= -e) & (w1 + w2 <= 1 + e)
        z = Z[t, 0][:, None] * (1 - w1 - w2) + Z[t, 1][:, None] * w1 + Z[t, 2][:, None] * w2
        r, q = np.nonzero(inside)
        i = y[r, q] * W + x[r, q]; z = z[r, q].astype(np.float32); f = t[r]
        go = z > zb[i]
        i, z, f = i[go], z[go], f[go]
        so = np.argsort(z, kind="stable")
        zb[i[so]] = z[so]; fb[i[so]] = f[so]
    out = np.where(fb >= 0, ids[np.maximum(fb, 0)] if ids is not None else fb, -1)
    return out.reshape(H, W), (R, U, T, u0, v1, px)


def corners(P, face, frame):
    """Barycentric weights of each covered pixel: (rows, cols, faces, w)."""
    R, U, T, u0, v1, px = frame
    r, c = np.nonzero(face >= 0)
    f = face[r, c]
    X, Y = (P @ R - u0) * px, (v1 - P @ U) * px
    x0, y0 = X[f, 0], Y[f, 0]
    a, b, cc, d = X[f, 1] - x0, X[f, 2] - x0, Y[f, 1] - y0, Y[f, 2] - y0
    det = a * d - b * cc
    fx, fy = c + .5 - x0, r + .5 - y0
    w1, w2 = (fx * d - fy * b) / det, (fy * a - fx * cc) / det
    w = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1).astype(np.float32)
    return r, c, f, w / w.sum(1, keepdims=True)


def bilinear(img, u, v):
    """img[row, col] at pixel positions u (col), v (row)."""
    h, w = img.shape[:2]
    u, v = np.clip(u - .5, 0, w - 1.001), np.clip(v - .5, 0, h - 1.001)
    i, j = u.astype(int), v.astype(int)
    s, t = u - i, v - j
    if img.ndim == 3: s, t = s[:, None], t[:, None]
    return (img[j, i] * (1 - s) + img[j, i + 1] * s) * (1 - t) + (img[j + 1, i] * (1 - s) + img[j + 1, i + 1] * s) * t
