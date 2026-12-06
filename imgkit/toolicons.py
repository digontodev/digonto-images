"""Tool icons: thin line drawings in the prototype's style (24x24 SVG, round ends), no image files needed."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap

INK = "#F3EAF7"          # normal
ON = "#FFD08A"           # the active tool (amber)

_D = 'stroke-dasharray="3 3"'
SVG = {
    "move": '<path d="M5 3l14 8-6 2-2 6z"/>',
    "select_rect": f'<rect x="4" y="4" width="16" height="16" rx="1" {_D}/>',
    "select": f'<rect x="4" y="4" width="16" height="16" rx="1" {_D}/>',
    "select_ellipse": f'<ellipse cx="12" cy="12" rx="9" ry="7.5" {_D}/>',
    "select_rounded": f'<rect x="4" y="4" width="16" height="16" rx="5" {_D}/>',
    "lasso": f'<path d="M7 17c-3-2-4-5-2-8s7-5 11-4 5 5 2 8-7 4-10 3" {_D}/><path d="M7 17l-1 4"/>',
    "poly": f'<path d="M4 18L7 5l12-1 2 11-9 5z" {_D}/>',
    "wand": '<path d="M4 20L16 8M15 3v3M19 7h3M18 3l-1.5 1.5"/>',
    "quickselect": '<path d="M4 20L16 8M15 3v3M19 7h3M18 3l-1.5 1.5"/>',
    "brush": '<path d="M14 4l6 6-9 9H5v-6z"/>',
    "eraser": '<path d="M4 16l9-9 7 7-6 6H8z"/><path d="M8.5 11.5l5 5"/>',
    "clone": '<path d="M9 3h6v5H9zM11 8v4M5 12h14v4H5zM7 20h10"/>',
    "heal": '<rect x="3" y="8.5" width="18" height="7" rx="3.5" transform="rotate(-45 12 12)"/><path d="M10.5 10.5l3 3"/>',
    "spot": '<rect x="3" y="8.5" width="18" height="7" rx="3.5" transform="rotate(-45 12 12)"/><circle cx="12" cy="12" r="1"/>',
    "smudge": '<path d="M9 21v-6l-3-4V5a1.5 1.5 0 0 1 3 0v5M9 6V3.5a1.5 1.5 0 0 1 3 0V10M12 5a1.5 1.5 0 0 1 3 0v5M15 7a1.5 1.5 0 0 1 3 0v7l-3 3v4"/>',
    "blurbrush": '<path d="M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11z"/><path d="M9 14a3 3 0 0 0 3 3"/>',
    "sharpenbrush": '<path d="M12 3l7 17H5z"/>',
    "dodge": '<circle cx="9" cy="9" r="5"/><path d="M12.5 12.5L20 20"/>',
    "burn": '<path d="M12 21a7 7 0 0 0 7-7c0-3-2-5-3-7-1 2-2 3-4 3 1-3 0-5-2-7 0 4-5 6-5 11a7 7 0 0 0 7 7z"/>',
    "fill": '<path d="M5 11l7-7 8 8-7 7a2 2 0 0 1-3 0l-5-5a2 2 0 0 1 0-3zM5 11h15"/><path d="M20 16s2 2.5 2 4a2 2 0 0 1-4 0c0-1.5 2-4 2-4z"/>',
    "gradient": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 5v14M13 5v14M18 5v14" stroke-opacity="0.5"/>',
    "eyedropper": '<path d="M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11z"/>',
    "pen": '<path d="M12 19l7-7 3 3-7 7zM18 13l-1.5-7.5L2 2l3.5 14.5L13 18zM2 2l7.6 7.6"/><circle cx="11" cy="11" r="2"/>',
    "text": '<path d="M5 5h14M12 5v14"/>',
    "shape_rect": '<rect x="4" y="5" width="16" height="14" rx="1"/>',
    "shape_rounded": '<rect x="4" y="5" width="16" height="14" rx="4"/>',
    "shape_ellipse": '<ellipse cx="12" cy="12" rx="8.5" ry="7"/>',
    "shape_line": '<path d="M5 19L19 5"/>',
    "crop": '<path d="M6 2v14h16M2 6h14v16"/>',
    "transform": '<rect x="5" y="5" width="14" height="14"/><path d="M3 3h4v4H3zM17 3h4v4h-4zM3 17h4v4H3zM17 17h4v4h-4z"/>',
    "hand": '<path d="M18 11V6a2 2 0 0 0-4 0v5M14 10V4a2 2 0 0 0-4 0v6M10 10.5V6a2 2 0 0 0-4 0v8"/>'
            '<path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.9-6-2.4l-3.6-3.6a2 2 0 0 1 2.8-2.8L7 15"/>',
    "zoom": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4M11 8v6M8 11h6"/>',
}


def svg_icon(body, size=18, color=INK, width=2.0):
    from PySide6.QtSvg import QSvgRenderer
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def icon(key, size=18):
    """normal = light line, checked (active tool) = amber line"""
    body = SVG.get(key, SVG["move"])
    ic = QIcon()
    ic.addPixmap(svg_icon(body, size, INK), QIcon.Normal, QIcon.Off)
    ic.addPixmap(svg_icon(body, size, ON), QIcon.Normal, QIcon.On)
    ic.addPixmap(svg_icon(body, size, "#7E6F98"), QIcon.Disabled, QIcon.Off)
    return ic
