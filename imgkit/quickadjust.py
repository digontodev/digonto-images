"""ADJUST in the side panel (prototype): Brightness, Contrast, Saturation, Warmth as live sliders on the active layer.

The picture changes while you drag. Each letting go is kept in the history; moving the sliders again right after
(nothing else changed in between) updates that same history step, so one round of adjusting = one Undo."""
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from . import adjust, arr, ops

SLIDERS = [("brightness", "Brightness"), ("contrast", "Contrast"), ("saturation", "Saturation"), ("warmth", "Warmth")]

SLIDER_QSS = ("/*dg-keep*/QSlider{min-height:18px;} QSlider::groove:horizontal{height:4px; border-radius:2px;"
              " background:rgba(255,255,255,0.15);} QSlider::sub-page:horizontal{height:4px; border-radius:2px; background:#FFB347;}"
              " QSlider::add-page:horizontal{height:4px; border-radius:2px; background:rgba(255,255,255,0.15);}"
              " QSlider::handle:horizontal{width:14px; height:14px; margin:-5px 0; border-radius:7px; background:#FFFFFF; border:none;}"
              " QSlider::handle:horizontal:hover{background:#FFE2B8;}"
              " QSlider::sub-page:horizontal:disabled{background:rgba(255,255,255,0.25);}"
              " QSlider::handle:horizontal:disabled{background:#7E6F98;}")


def combined(a, brightness=0, contrast=0, saturation=0, warmth=0):
    """straight RGBA uint8 -> straight RGBA uint8"""
    out = a
    if brightness or contrast:
        out = adjust.brightness_contrast(out, brightness, contrast)
    if saturation:
        rgb = out[..., :3].astype(np.float32)
        lum = (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114)[..., None]
        k = 1 + saturation / 100.0 * (1.0 if saturation < 0 else 1.5)
        o = out.copy()
        o[..., :3] = np.clip(lum + (rgb - lum) * k + 0.5, 0, 255).astype(np.uint8)
        out = o
    if warmth:
        out = adjust.temperature(out, warmth, 0)
    return out


class QuickAdjust(QWidget):
    def __init__(self, get_doc):
        super().__init__()
        self.get_doc = get_doc
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.sl, self.val = {}, {}
        for key, label in SLIDERS:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            n = QLabel(label)
            n.setStyleSheet("/*dg-keep*/font-size:12px; color:#F3EAF7;")
            num = QLabel("0")
            num.setStyleSheet("/*dg-keep*/font-size:12px; color:#BBA6CF;")
            row.addWidget(n)
            row.addStretch(1)
            row.addWidget(num)
            v.addLayout(row)
            s = QSlider(Qt.Horizontal)
            s.setRange(-100, 100)
            s.setValue(0)
            s.setStyleSheet(SLIDER_QSS)
            s.setFocusPolicy(Qt.StrongFocus)
            s.setToolTip(f"{label} of the active layer (inside the selection, if there is one). Double-click = 0")
            s.valueChanged.connect(lambda val, k=key: self._moved(k, val))
            s.sliderReleased.connect(self._commit)
            s.mouseDoubleClickEvent = lambda e, s=s: s.setValue(0)
            v.addWidget(s)
            self.sl[key], self.val[key] = s, num
        self._busy = False
        self._sess = None            # dict(doc, layer, orig_image, base, entry, image)
        self.prev = QTimer(self)
        self.prev.setSingleShot(True)
        self.prev.timeout.connect(self._preview)
        self.idle = QTimer(self)         # keyboard / wheel changes: kept when you stop for a moment
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(self._commit)

    # ---- values
    def values(self):
        return {k: s.value() for k, s in self.sl.items()}

    def _show(self, k, v):
        self.val[k].setText(f"+{v}" if v > 0 else str(v))

    def _set_all(self, vals):
        self._busy = True
        for k, s in self.sl.items():
            s.setValue(vals.get(k, 0))
            self._show(k, s.value())
        self._busy = False

    # ---- session: the layer as it was before this round of adjusting
    def _valid(self):
        st = self._sess
        if st is None:
            return False
        d = self.get_doc()
        if d is not st["doc"] or d.layer() is not st["layer"]:
            return False
        if st["entry"] is None:              # dragging, not kept yet
            return st["layer"]._image is st.get("image") or st.get("image") is None
        return (d.pos > 0 and d.history[d.pos - 1] is st["entry"] and d.pos == len(d.history)
                and st["layer"]._image is st["image"])

    def _start(self):
        d = self.get_doc()
        L = d.layer() if d is not None else None
        if L is None or L.locked or L.adj or getattr(L, "is_group", False):
            return False
        self._sess = {"doc": d, "layer": L, "orig": L.image, "base": arr.to_array(L.image), "entry": None, "image": None}
        return True

    def refresh(self):
        """the picture changed elsewhere (another tool, undo, other layer, other picture): start from 0 again"""
        if self._busy:
            return
        if not self._valid():
            self._sess = None
            if any(self.values().values()):
                self._set_all({})
        d = self.get_doc()
        L = d.layer() if d is not None else None
        ok = L is not None and not L.locked and not L.adj and not getattr(L, "is_group", False)
        for s in self.sl.values():
            s.setEnabled(ok)

    # ---- live
    def _moved(self, k, v):
        self._show(k, v)
        if self._busy:
            return
        if not self._valid() and not self._start():
            return
        self.prev.start(30)
        if not self.sl[k].isSliderDown():
            self.idle.start(500)

    def _result(self):
        st = self._sess
        d, L = st["doc"], st["layer"]
        return arr.from_array(ops.masked(d, L, st["base"], combined(st["base"], **self.values())))

    def _preview(self):
        if self._sess is None or not self._valid():
            return
        st = self._sess
        self._busy = True
        try:
            img = self._result()
            st["layer"].image = img
            st["image"] = st["layer"]._image
            st["doc"].invalidate()
            st["doc"].changed(None)
        finally:
            self._busy = False

    def _commit(self):
        if any(s.isSliderDown() for s in self.sl.values()):
            return
        self.prev.stop()
        self.idle.stop()
        if self._sess is None or not self._valid():
            return
        st = self._sess
        d, L = st["doc"], st["layer"]
        self._busy = True
        try:
            img = self._result()
            if st["entry"] is None:
                L.image = st["orig"]              # the history step starts from the untouched layer
                with d.edit("Adjust", [L]):
                    L.image = img
                    L.text = None if L.text else L.text
                st["entry"] = d.history[d.pos - 1]
            else:
                L.image = img                     # same round: the same history step, new result
                d.invalidate()
                d.dirty = True
                d.changed()
            st["image"] = L._image
        finally:
            self._busy = False
