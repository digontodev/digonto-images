"""Photoshop extras without big libraries (NumPy + Qt only):

content-aware fill (fills a selection from what is around it), select subject / remove background (colours and
edges, no AI), Liquify (forward warp, bloat, pucker, restore), Perspective and Warp transform, RAW photos (the
full-size picture the camera stores inside the RAW file), CMYK JPEG export, Batch processing, Channels."""
try:
    from digonto_i18n import tr as _t
except ImportError:  # pragma: no cover
    def _t(s):
        return s

import math
import os
import struct

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox, QProgressDialog, QPushButton, QSlider, QSpinBox,
                               QVBoxLayout, QWidget, QApplication)

from . import arr
from .select import Selection, blur


# ============================================================ helpers
def _down(a, f):
    """average f×f blocks (a float array h, w, c)"""
    h, w = a.shape[:2]
    H, W = max(1, h // f), max(1, w // f)
    return a[:H * f, :W * f].reshape(H, f, W, f, *a.shape[2:]).mean(axis=(1, 3))


def _up(a, h, w):
    """bilinear resize of (H, W, c) to (h, w, c)"""
    H, W = a.shape[:2]
    ys = np.linspace(0, H - 1, h)
    xs = np.linspace(0, W - 1, w)
    y0 = np.floor(ys).astype(int); y1 = np.minimum(y0 + 1, H - 1); ky = (ys - y0)[:, None, None]
    x0 = np.floor(xs).astype(int); x1 = np.minimum(x0 + 1, W - 1); kx = (xs - x0)[None, :, None]
    top = a[y0][:, x0] * (1 - kx) + a[y0][:, x1] * kx
    bot = a[y1][:, x0] * (1 - kx) + a[y1][:, x1] * kx
    return top * (1 - ky) + bot * ky


def sample(a, mx, my):
    """bilinear sampling of a (h, w, c) at float coordinates mx, my (h2, w2) – edges repeat"""
    h, w = a.shape[:2]
    mx = np.clip(mx, 0, w - 1.001)
    my = np.clip(my, 0, h - 1.001)
    x0 = mx.astype(np.int32); y0 = my.astype(np.int32)
    kx = (mx - x0)[..., None]; ky = (my - y0)[..., None]
    af = a.astype(np.float32)
    out = (af[y0, x0] * (1 - kx) + af[y0, x0 + 1] * kx) * (1 - ky) + (af[y0 + 1, x0] * (1 - kx) + af[y0 + 1, x0 + 1] * kx) * ky
    return out


# ============================================================ content-aware fill
def content_fill(a, mask, seed=1):
    """fill where mask > 0 from the surroundings: smooth colours from coarse to fine, plus grain that copies the
    texture next to the hole (so it doesn't look painted). Good for skies, walls, skin, small objects."""
    hole = mask > 127
    if not hole.any():
        return a
    src = a.astype(np.float32)
    rgb = src[..., :3].copy()
    known = (~hole).astype(np.float32)
    # pyramid: fill the smallest level by averaging, then go up and use the level below where the hole is
    levels = []
    cur_rgb, cur_k = rgb * known[..., None], known.copy()
    while min(cur_k.shape) > 8:
        levels.append((cur_rgb, cur_k))
        f = 2
        cur_rgb = _down(cur_rgb, f) if cur_rgb.shape[0] >= 2 and cur_rgb.shape[1] >= 2 else cur_rgb
        cur_k = _down(cur_k[..., None], f)[..., 0] if cur_k.shape[0] >= 2 and cur_k.shape[1] >= 2 else cur_k
    est = cur_rgb / np.maximum(cur_k[..., None], 1e-4)
    if (cur_k <= 1e-4).any():
        est[cur_k <= 1e-4] = (cur_rgb.sum((0, 1)) / max(1e-4, cur_k.sum()))
    for lrgb, lk in reversed(levels):
        h, w = lk.shape
        upv = _up(est, h, w)
        mean = lrgb / np.maximum(lk[..., None], 1e-4)
        k = np.clip(lk, 0, 1)[..., None]
        est = mean * k + upv * (1 - k)
        # a few smoothing steps inside the hole at this level
        holek = (lk < 0.999)
        for _ in range(4):
            sm = blur(est, 1.5, 1)
            est[holek] = sm[holek]
    out = src.copy()
    out[..., :3][hole] = est[hole]
    # grain: copy the high-frequency detail from a ring around the hole, shifted into it
    detail = rgb - blur(rgb, 3.0, 2)
    ring = blur(hole.astype(np.float32), 18, 1) > 0.02
    ring &= ~hole
    if ring.any():
        rng = np.random.default_rng(seed)
        ys, xs = np.nonzero(hole)
        ry, rx = np.nonzero(ring)
        pick = rng.integers(0, len(ry), len(ys))
        # keep neighbouring pixels together: use blocks of 8×8 from the same source offset
        by, bx = ys // 8, xs // 8
        key = by * 100003 + bx
        _, inv = np.unique(key, return_inverse=True)
        base = rng.integers(0, len(ry), inv.max() + 1)
        sy = np.clip(ry[base[inv]] + (ys % 8), 0, a.shape[0] - 1)
        sx = np.clip(rx[base[inv]] + (xs % 8), 0, a.shape[1] - 1)
        g = detail[sy, sx]
        g[~ring[sy, sx] & hole[sy, sx]] *= 0
        out[..., :3][ys, xs] += g * 0.9
    soft = blur(hole.astype(np.float32), 1.2, 1)[..., None]
    soft = np.maximum(soft, hole[..., None].astype(np.float32))
    res = src * (1 - soft) + out * soft
    res[..., 3] = src[..., 3]
    res[..., 3][hole] = 255
    return np.clip(res + 0.5, 0, 255).astype(np.uint8)


# ============================================================ select subject / remove background
def subject_mask(a, feather=1.5):
    """guess the main subject: colours like the picture's border = background. Works best with a plain or
    blurred background (product photos, portraits on a wall, logos on paper)."""
    h, w = a.shape[:2]
    s = max(1, int(max(h, w) / 480))
    small = a[::s, ::s, :3].astype(np.float32)
    al = a[::s, ::s, 3]
    sh, sw = small.shape[:2]
    lab = small @ np.array([[0.299, 0.596, 0.211], [0.587, -0.274, -0.523], [0.114, -0.322, 0.312]], np.float32)  # YIQ
    b = max(2, min(sh, sw) // 25)
    border = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    # a few background colours (k-means on the border)
    rng = np.random.default_rng(3)
    k = 5
    cent = border[rng.choice(len(border), k, replace=False)]
    for _ in range(10):
        d = ((border[:, None, :] - cent[None]) ** 2).sum(-1)
        lbl = d.argmin(1)
        for i in range(k):
            pts = border[lbl == i]
            if len(pts):
                cent[i] = pts.mean(0)
    spread = np.sqrt(max(1.0, float(((border - cent[((border[:, None, :] - cent[None]) ** 2).sum(-1).argmin(1)]) ** 2).sum(-1).mean())))
    dist = np.sqrt(((lab[:, :, None, :] - cent[None, None]) ** 2).sum(-1).min(-1))
    # edges help: strong edges are often the subject's outline
    gy, gx = np.gradient(lab[..., 0])
    edge = np.sqrt(gx * gx + gy * gy)
    score = dist / (spread * 2.5 + 6) + np.clip(edge / 40, 0, 0.6)
    score = blur(score, 1.5, 1)
    # Otsu threshold
    hist, edges = np.histogram(score, 64)
    p = hist / max(1, hist.sum())
    om = np.cumsum(p); mu = np.cumsum(p * edges[:-1]); mt = mu[-1]
    sb = (mt * om - mu) ** 2 / np.maximum(om * (1 - om), 1e-9)
    thr = edges[int(np.argmax(sb))]
    fg = score > max(thr, 0.35)
    if al.min() < 250:                                   # a picture that already has transparency
        fg &= al > 20
    # keep the big connected pieces, fill holes inside them
    fg = _keep_big(fg)
    fg = _fill_holes(fg)
    m = (fg * 255).astype(np.uint8)
    big = _up(m[..., None].astype(np.float32), h, w)[..., 0]
    big = blur(big, max(0.8, feather), 1)
    return np.clip((big - 127) * 2.2 + 127, 0, 255).astype(np.uint8)


def _label(fg):
    """connected pieces (4-neighbours), small pictures only"""
    h, w = fg.shape
    lbl = np.zeros((h, w), np.int32)
    cur = 0
    sizes = [0]
    for y in range(h):
        row = fg[y]
        for x in np.flatnonzero(row & (lbl[y] == 0)):
            if lbl[y, x]:
                continue
            cur += 1
            stack = [(y, x)]
            lbl[y, x] = cur
            n = 0
            while stack:
                cy, cx = stack.pop()
                n += 1
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not lbl[ny, nx]:
                        lbl[ny, nx] = cur
                        stack.append((ny, nx))
            sizes.append(n)
    return lbl, sizes


def _keep_big(fg):
    lbl, sizes = _label(fg)
    if len(sizes) <= 1:
        return fg
    big = max(sizes[1:])
    keep = np.array([False] + [s >= max(30, big * 0.08) for s in sizes[1:]])
    return keep[lbl]


def _fill_holes(fg):
    bg = ~fg
    lbl, sizes = _label(bg)
    if len(sizes) <= 1:
        return fg
    edge_ids = set(np.unique(np.concatenate([lbl[0], lbl[-1], lbl[:, 0], lbl[:, -1]]))) - {0}
    outside = np.isin(lbl, list(edge_ids))
    return ~outside


# ============================================================ RAW photos
RAW_EXT = (".cr2", ".cr3", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng", ".orf", ".rw2", ".raf", ".pef", ".srw", ".x3f", ".3fr", ".iiq", ".rwl")


def raw_picture(path):
    """the biggest JPEG the camera stored inside the RAW file (usually the full size picture, as the camera developed it)"""
    with open(path, "rb") as f:
        data = f.read()
    best = None
    i = 0
    while True:
        i = data.find(b"\xff\xd8\xff", i)
        if i < 0:
            break
        j = data.find(b"\xff\xd9", i + 3)
        # walk to the real end (skip markers inside): try successive EOIs until the image decodes
        tries = 0
        while j > 0 and tries < 40:
            chunk = data[i:j + 2]
            if len(chunk) > 20000:
                img = QImage.fromData(chunk, "JPG")
                if not img.isNull():
                    if best is None or img.width() * img.height() > best.width() * best.height():
                        best = img
                    break
            j = data.find(b"\xff\xd9", j + 2)
            tries += 1
        i += 3
    if best is None:
        raise ValueError("This RAW file has no full picture inside that can be read here.")
    # turn it as the camera said (EXIF orientation of the RAW / TIFF header)
    o = _tiff_orientation(data)
    if o in (3, 6, 8):
        best = best.transformed(QTransform().rotate({3: 180, 6: 90, 8: -90}[o]))
    return best


def _tiff_orientation(data):
    try:
        if data[:2] not in (b"II", b"MM"):
            return 1
        e = "<" if data[:2] == b"II" else ">"
        off = struct.unpack(e + "I", data[4:8])[0]
        n = struct.unpack(e + "H", data[off:off + 2])[0]
        for k in range(n):
            tag, typ, cnt, val = struct.unpack(e + "HHII", data[off + 2 + 12 * k: off + 14 + 12 * k])
            if tag == 0x0112:
                return (val & 0xFFFF) if e == "<" else (val >> 16)
    except Exception:
        pass
    return 1


# ============================================================ CMYK JPEG
def save_cmyk_jpeg(doc, path, quality=95):
    flat = doc.flat_image("#FFFFFF").convertToFormat(QImage.Format_RGB32)
    c = flat.convertToFormat(QImage.Format_CMYK8888)
    if c.isNull() or not c.save(path, "JPG", int(quality)):
        raise ValueError("could not write the CMYK file")


# ============================================================ Liquify
class LiquifyView(QWidget):
    changed = Signal()

    def __init__(self, img):
        super().__init__()
        self.setMinimumSize(640, 460)
        self.setMouseTracking(True)
        self.src = img                                     # preview size, straight RGBA array
        h, w = img.shape[:2]
        self.dx = np.zeros((h, w), np.float32)             # where each pixel takes its colour from (offset)
        self.dy = np.zeros((h, w), np.float32)
        self.tool, self.size, self.pressure = "push", 60, 50
        self.last = None
        self.mouse = None
        self._img = None
        self._render()

    def _render(self):
        h, w = self.src.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        out = sample(self.src, xx + self.dx, yy + self.dy)
        self._img = arr.from_array(np.clip(out + 0.5, 0, 255).astype(np.uint8))
        self.update()

    def _geo(self):
        h, w = self.src.shape[:2]
        k = min(self.width() / w, self.height() / h)
        return k, (self.width() - w * k) / 2, (self.height() - h * k) / 2

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#2A2440"))
        k, ox, oy = self._geo()
        h, w = self.src.shape[:2]
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(ox, oy, w * k, h * k), self._img)
        if self.mouse is not None:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(255, 255, 255, 200), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(self.mouse, self.size * k / 2, self.size * k / 2)

    def _pt(self, e):
        k, ox, oy = self._geo()
        return (e.position().x() - ox) / k, (e.position().y() - oy) / k

    def mousePressEvent(self, e):
        self.last = self._pt(e)
        if self.tool != "push":
            self._apply(self.last, self.last)

    def mouseMoveEvent(self, e):
        self.mouse = e.position()
        if self.last is not None and e.buttons() & Qt.LeftButton:
            cur = self._pt(e)
            self._apply(self.last, cur)
            self.last = cur
        self.update()

    def mouseReleaseEvent(self, e):
        self.last = None
        self.changed.emit()

    def leaveEvent(self, _):
        self.mouse = None
        self.update()

    def _apply(self, a, b):
        h, w = self.src.shape[:2]
        r = self.size / 2
        cx, cy = b
        x0, x1 = int(max(0, cx - r - 1)), int(min(w, cx + r + 2))
        y0, y1 = int(max(0, cy - r - 1)), int(min(h, cy + r + 2))
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
        fall = np.clip(1 - d, 0, 1) ** 2 * (self.pressure / 100.0)
        sdx, sdy = self.dx[y0:y1, x0:x1], self.dy[y0:y1, x0:x1]
        if self.tool == "push":
            mx, my = b[0] - a[0], b[1] - a[1]
            sdx -= mx * fall
            sdy -= my * fall
        elif self.tool in ("bloat", "pucker"):
            s = 0.12 if self.tool == "pucker" else -0.12
            sdx += (xx - cx) * fall * s
            sdy += (yy - cy) * fall * s
        elif self.tool == "twirl":
            ang = 0.15 * fall
            ux, uy = xx - cx, yy - cy
            sdx += ux * np.cos(ang) - uy * np.sin(ang) - ux
            sdy += ux * np.sin(ang) + uy * np.cos(ang) - uy
        elif self.tool == "restore":
            sdx *= (1 - fall)
            sdy *= (1 - fall)
        self._render_part(x0, y0, x1, y1)

    def _render_part(self, x0, y0, x1, y1):
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        part = sample(self.src, xx + self.dx[y0:y1, x0:x1], yy + self.dy[y0:y1, x0:x1])
        a = arr.to_array(self._img)
        a[y0:y1, x0:x1] = np.clip(part + 0.5, 0, 255).astype(np.uint8)
        self._img = arr.from_array(a)
        self.update()

    def reset(self):
        self.dx[:] = 0
        self.dy[:] = 0
        self._render()


class LiquifyDialog(QDialog):
    """Filter > Liquify: push pixels around, make parts bigger or smaller, twirl, or paint them back"""

    def __init__(self, parent, layer):
        super().__init__(parent)
        self.setWindowTitle(_t("Liquify"))
        self.layer = layer
        full = arr.to_array(layer.image)
        self.full = full
        h, w = full.shape[:2]
        self.k = min(1.0, 900 / max(w, h))
        pv = layer.image.scaled(max(1, int(w * self.k)), max(1, int(h * self.k)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.view = LiquifyView(arr.to_array(pv))
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        self.tool = QComboBox()
        for t, key in (("Forward warp (push)", "push"), ("Bloat (bigger)", "bloat"), ("Pucker (smaller)", "pucker"),
                       ("Twirl", "twirl"), ("Restore (paint back)", "restore")):
            self.tool.addItem(t, key)
        self.tool.currentIndexChanged.connect(lambda _: setattr(self.view, "tool", self.tool.currentData()))
        self.size = QSpinBox(); self.size.setRange(4, 800); self.size.setValue(60); self.size.setSuffix(" px")
        self.size.valueChanged.connect(lambda x: setattr(self.view, "size", x))
        self.press = QSpinBox(); self.press.setRange(1, 100); self.press.setValue(50); self.press.setSuffix(" %")
        self.press.valueChanged.connect(lambda x: setattr(self.view, "pressure", x))
        rs = QPushButton(_t("Reset all")); rs.clicked.connect(self.view.reset)
        for wdg in (QLabel(_t("Tool")), self.tool, QLabel(_t("Size")), self.size, QLabel(_t("Strength")), self.press, rs):
            row.addWidget(wdg)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(self.view, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.resize(1000, 720)

    def result_array(self):
        """the same warp on the full-size layer"""
        h, w = self.full.shape[:2]
        k = self.k
        dx = _up(self.view.dx[..., None], h, w)[..., 0] / k
        dy = _up(self.view.dy[..., None], h, w)[..., 0] / k
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        return np.clip(sample(self.full, xx + dx, yy + dy) + 0.5, 0, 255).astype(np.uint8)


# ============================================================ Perspective / Warp transform
class GridView(QWidget):
    """the layer with handles: 4 corners (perspective) or a 4×4 grid (warp)"""

    def __init__(self, img, mode):
        super().__init__()
        self.setMinimumSize(640, 460)
        self.img = img
        self.mode = mode
        self.drag = None
        self.reset()

    def reset(self):
        w, h = self.img.width(), self.img.height()
        n = 2 if self.mode == "perspective" else 4
        self.n = n
        self.pts = [[QPointF(w * c / (n - 1), h * r / (n - 1)) for c in range(n)] for r in range(n)]
        self.update()

    def _geo(self):
        w, h = self.img.width(), self.img.height()
        k = min((self.width() - 80) / w, (self.height() - 80) / h)
        return k, (self.width() - w * k) / 2, (self.height() - h * k) / 2

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#2A2440"))
        k, ox, oy = self._geo()
        p.translate(ox, oy)
        p.scale(k, k)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        render_grid(p, self.img, self.pts)
        p.resetTransform()
        p.setPen(QPen(QColor("#FFB347"), 1.2))
        for r in range(self.n):
            for c in range(self.n):
                q = self.pts[r][c]
                if c + 1 < self.n:
                    a, b = self.pts[r][c], self.pts[r][c + 1]
                    p.drawLine(QPointF(ox + a.x() * k, oy + a.y() * k), QPointF(ox + b.x() * k, oy + b.y() * k))
                if r + 1 < self.n:
                    a, b = self.pts[r][c], self.pts[r + 1][c]
                    p.drawLine(QPointF(ox + a.x() * k, oy + a.y() * k), QPointF(ox + b.x() * k, oy + b.y() * k))
        p.setBrush(QColor("#FFFFFF"))
        for r in range(self.n):
            for c in range(self.n):
                q = self.pts[r][c]
                p.drawEllipse(QPointF(ox + q.x() * k, oy + q.y() * k), 5, 5)

    def mousePressEvent(self, e):
        k, ox, oy = self._geo()
        best = None
        for r in range(self.n):
            for c in range(self.n):
                q = self.pts[r][c]
                d = math.hypot(ox + q.x() * k - e.position().x(), oy + q.y() * k - e.position().y())
                if d < 14 and (best is None or d < best[0]):
                    best = (d, r, c)
        self.drag = best[1:] if best else None

    def mouseMoveEvent(self, e):
        if self.drag is None:
            return
        k, ox, oy = self._geo()
        r, c = self.drag
        self.pts[r][c] = QPointF((e.position().x() - ox) / k, (e.position().y() - oy) / k)
        self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None


def _grid_at(pts, u, v):
    """a point inside the handle grid (smooth: bicubic for the warp grid, bilinear for 4 corners)"""
    n = len(pts)
    if n == 2:
        a, b, c, d = pts[0][0], pts[0][1], pts[1][0], pts[1][1]
        top = a * (1 - u) + b * u
        bot = c * (1 - u) + d * u
        return top * (1 - v) + bot * v
    # Bezier patch through a 4×4 control grid
    def bern(t):
        return [(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3]
    bu, bv = bern(u), bern(v)
    x = y = 0.0
    for r in range(4):
        for c in range(4):
            wgt = bv[r] * bu[c]
            x += pts[r][c].x() * wgt
            y += pts[r][c].y() * wgt
    return QPointF(x, y)


def render_grid(p, img, pts, cells=None):
    """draw img bent to the grid, as many small pieces (each piece = a perspective-mapped rectangle)"""
    w, h = img.width(), img.height()
    n = cells or (1 if len(pts) == 2 else 16)
    if len(pts) == 2:
        src = QPolygonF([QPointF(0, 0), QPointF(w, 0), QPointF(w, h), QPointF(0, h)])
        dst = QPolygonF([pts[0][0], pts[0][1], pts[1][1], pts[1][0]])
        t = QTransform()
        if QTransform.quadToQuad(src, dst, t):
            p.save()
            p.setTransform(t, True)
            p.drawImage(0, 0, img)
            p.restore()
        return
    for r in range(n):
        for c in range(n):
            u0, u1, v0, v1 = c / n, (c + 1) / n, r / n, (r + 1) / n
            src = QPolygonF([QPointF(u0 * w, v0 * h), QPointF(u1 * w, v0 * h), QPointF(u1 * w, v1 * h), QPointF(u0 * w, v1 * h)])
            dst = QPolygonF([_grid_at(pts, u0, v0), _grid_at(pts, u1, v0), _grid_at(pts, u1, v1), _grid_at(pts, u0, v1)])
            t = QTransform()
            if not QTransform.quadToQuad(src, dst, t):
                continue
            p.save()
            # a hair bigger than the piece so no seams show
            cen = dst.boundingRect().center()
            grow = QTransform().translate(cen.x(), cen.y()).scale(1.004, 1.004).translate(-cen.x(), -cen.y())
            path = QPainterPath()
            path.addPolygon(grow.map(dst))
            p.setClipPath(path)
            p.setTransform(t, True)
            p.drawImage(QRectF(u0 * w - 1, v0 * h - 1, (u1 - u0) * w + 2, (v1 - v0) * h + 2), img,
                        QRectF(u0 * w - 1, v0 * h - 1, (u1 - u0) * w + 2, (v1 - v0) * h + 2))
            p.restore()


class GridTransformDialog(QDialog):
    def __init__(self, parent, layer, mode):
        super().__init__(parent)
        self.setWindowTitle(_t("Perspective") if mode == "perspective" else "Warp")
        self.layer = layer
        self.view = GridView(layer.image, mode)
        v = QVBoxLayout(self)
        tip = QLabel(_t("Drag the corners to change the perspective.") if mode == "perspective" else
                     "Drag the points to bend the layer (like Edit > Transform > Warp in Photoshop).")
        tip.setStyleSheet("/*dg-keep*/color:#C9B6DA;")
        v.addWidget(tip)
        v.addWidget(self.view, 1)
        row = QHBoxLayout()
        rs = QPushButton(_t("Reset")); rs.clicked.connect(self.view.reset)
        row.addWidget(rs)
        row.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        row.addWidget(bb)
        v.addLayout(row)
        self.resize(1000, 720)

    def result(self):
        """-> (new image, dx, dy): the bent layer and where its top-left corner moves"""
        pts = self.view.pts
        allp = [q for row in pts for q in row]
        if len(pts) > 2:
            allp = [_grid_at(pts, i / 20, j / 20) for i in range(21) for j in range(21)]
        r = QPolygonF(allp).boundingRect().toAlignedRect().adjusted(-2, -2, 2, 2)
        out = arr.new_image(r.width(), r.height())
        p = QPainter(out)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(-r.left(), -r.top())
        render_grid(p, self.layer.image, pts)
        p.end()
        return out, r.left(), r.top()


# ============================================================ Batch
BATCH_STEPS = [("Resize (longest side)", "resize"), ("Auto levels", "autolevels"), ("Auto contrast", "autocontrast"),
               ("Sharpen", "sharpen"), ("Black and white", "bw"), ("Rotate 90° right", "rot90"), ("Remove background", "nobg")]


class BatchDialog(QDialog):
    """File > Batch: the same steps on every picture of a folder, saved to another folder"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(_t("Batch process"))
        f = QFormLayout(self)
        self.src_b = QPushButton(_t("Choose…")); self.src_b.clicked.connect(lambda: self._pick("src"))
        self.dst_b = QPushButton(_t("Choose…")); self.dst_b.clicked.connect(lambda: self._pick("dst"))
        self.src = self.dst = ""
        f.addRow("Pictures from", self.src_b)
        f.addRow("Save into", self.dst_b)
        self.steps = QListWidget()
        for t, key in BATCH_STEPS:
            it = QListWidgetItem(t)
            it.setData(Qt.UserRole, key)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.steps.addItem(it)
        self.steps.setMinimumHeight(170)
        f.addRow("Steps", self.steps)
        self.size = QSpinBox(); self.size.setRange(16, 20000); self.size.setValue(1920); self.size.setSuffix(" px")
        f.addRow("Longest side", self.size)
        self.fmt = QComboBox(); self.fmt.addItems(["JPG", "PNG", "WebP", "JPG (CMYK, print)"])
        f.addRow("Save as", self.fmt)
        self.q = QSpinBox(); self.q.setRange(10, 100); self.q.setValue(90)
        f.addRow("Quality", self.q)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(_t("Start"))
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _pick(self, which):
        d = QFileDialog.getExistingDirectory(self, _t("Folder"))
        if d:
            setattr(self, which, d)
            (self.src_b if which == "src" else self.dst_b).setText(os.path.basename(d) or d)

    def chosen(self):
        return [self.steps.item(i).data(Qt.UserRole) for i in range(self.steps.count()) if self.steps.item(i).checkState() == Qt.Checked]


def run_batch(parent, d):
    from . import adjust, filters
    from .doc import Document
    exts = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff") + RAW_EXT
    files = sorted(f for f in os.listdir(d.src) if f.lower().endswith(exts))
    if not files:
        QMessageBox.information(parent, _t("Batch"), "No pictures in that folder.")
        return 0
    steps = d.chosen()
    prog = QProgressDialog("Working…", "Stop", 0, len(files), parent)
    prog.setWindowModality(Qt.WindowModal)
    done = 0
    for k, name in enumerate(files):
        prog.setValue(k)
        QApplication.processEvents()
        if prog.wasCanceled():
            break
        p = os.path.join(d.src, name)
        try:
            img = raw_picture(p) if name.lower().endswith(RAW_EXT) else QImage(p)
            if img.isNull():
                continue
            a = arr.to_array(img.convertToFormat(arr.PM))
            for s in steps:
                if s == "resize":
                    q = arr.from_array(a)
                    q = q.scaled(d.size.value(), d.size.value(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    a = arr.to_array(q)
                elif s == "autolevels":
                    a = adjust.auto_levels(a) if hasattr(adjust, "auto_levels") else a
                elif s == "autocontrast":
                    a = adjust.auto_contrast(a) if hasattr(adjust, "auto_contrast") else a
                elif s == "sharpen":
                    a = filters.sharpen(a, 60, 1.0) if hasattr(filters, "sharpen") else a
                elif s == "bw":
                    a = adjust.desaturate(a) if hasattr(adjust, "desaturate") else a
                elif s == "rot90":
                    a = np.ascontiguousarray(np.rot90(a, -1))
                elif s == "nobg":
                    m = subject_mask(a)
                    a = a.copy()
                    a[..., 3] = (a[..., 3].astype(np.uint16) * m // 255).astype(np.uint8)
            out = arr.from_array(a)
            base = os.path.splitext(name)[0]
            fmt = d.fmt.currentText()
            if fmt.startswith("JPG (CMYK"):
                doc = Document(out.width(), out.height(), None)
                doc.layers[0].image = out
                save_cmyk_jpeg(doc, os.path.join(d.dst, base + ".jpg"), d.q.value())
            else:
                ext = {"JPG": "jpg", "PNG": "png", "WebP": "webp"}[fmt]
                if ext == "jpg":
                    flat = arr.new_image(out.width(), out.height(), "#FFFFFF")
                    pp = QPainter(flat); pp.drawImage(0, 0, out); pp.end()
                    out = flat.convertToFormat(QImage.Format_RGB32)
                out.save(os.path.join(d.dst, base + "." + ext), None, d.q.value())
            done += 1
        except Exception:
            continue
    prog.setValue(len(files))
    return done


# ============================================================ Channels
class ChannelsPanel(QWidget):
    """Red, Green, Blue and Alpha of the picture: look at one alone, or turn one into a selection"""

    def __init__(self, get_doc, canvas):
        super().__init__()
        self.get_doc, self.canvas = get_doc, canvas
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 4)
        self.list = QListWidget()
        self.list.setIconSize(QSize(48, 32))
        self.list.setMinimumHeight(150)
        for t in ("RGB (all)", "Red", "Green", "Blue", "Transparency (alpha)"):
            self.list.addItem(QListWidgetItem(t))
        self.list.setCurrentRow(0)
        self.list.currentRowChanged.connect(self._show)
        v.addWidget(self.list)
        b = QPushButton(_t("Load as selection"))
        b.setToolTip(_t("The light parts of the chosen channel become selected (Ctrl+click on a channel in Photoshop)"))
        b.clicked.connect(self.to_selection)
        v.addWidget(b)

    def refresh(self):
        d = self.get_doc()
        if d is None:
            return
        from PySide6.QtGui import QIcon, QPixmap
        img = d.merged()
        sm = img.scaled(96, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        a = arr.to_array(sm)
        for i in range(5):
            if i == 0:
                pm = QPixmap.fromImage(sm)
            else:
                ch = a[..., i - 1]
                pm = QPixmap.fromImage(arr.from_mask(ch))
            self.list.item(i).setIcon(QIcon(pm))

    def _show(self, row):
        self.canvas.channel_view = None if row <= 0 else row - 1
        self.canvas.update()

    def to_selection(self):
        d = self.get_doc()
        row = self.list.currentRow()
        if d is None or row <= 0:
            return
        a = arr.to_array(d.merged())
        d.set_selection(Selection(a[..., row - 1].copy()))
        d.changed()
        self.canvas.update()
