#!/usr/bin/env python3
"""One Image: Rain Starts the Second the Laundry Goes Out -- v4: raindrops queued, cloud on the stopwatch.

Pure standard library: a small scanline rasterizer supersampled 2x and
box-downsampled, plus a hand-rolled PNG encoder (zlib + struct).
Deterministic; writes $MAKEFUN_OUTPUT_DIR/entry.png (default /output),
1024x1024.
"""
import math, os, struct, zlib

W, SS = 1024, 2
S = W * SS
OUT = (38, 44, 66)          # bold ink outline, readable at thumbnail size
SKIN = (255, 205, 160)
HAIR = (84, 52, 36)
DROP = (52, 140, 235)
DROP_L = (150, 210, 255)
CLOUD = (96, 110, 138)
CLOUD_D = (70, 84, 112)
CLOUD_L = (140, 154, 182)
SUN = (255, 205, 60)
GRASS = (92, 186, 92)
GRASS_D = (64, 156, 72)
WHITE = (255, 255, 255)
RED = (235, 84, 84)
TEAL = (40, 190, 190)
YELLOW = (255, 214, 80)
PINK = (250, 150, 180)
PURPLE = (150, 120, 235)
WET = (120, 140, 175)

def lerp(c0, c1, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))

def rot_pt(x, y, cx, cy, ang):
    c, s = math.cos(ang), math.sin(ang)
    dx, dy = x - cx, y - cy
    return (cx + dx * c - dy * s, cy + dx * s + dy * c)

class Canvas:
    def __init__(self):
        self.buf = bytearray(S * S * 3)
    def span(self, y, x0, x1, col):
        if y < 0 or y >= S:
            return
        x0, x1 = max(0, x0), min(S - 1, x1)
        if x1 < x0:
            return
        i = (y * S + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
    def rect(self, x0, y0, x1, y1, col):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self.span(y, int(x0 * SS), int(x1 * SS), col)
    def vgrad(self, y0, y1, c0, c1):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = min(1.0, max(0.0, (y / SS - y0) / max(1.0, y1 - y0)))
            self.span(y, 0, S - 1, lerp(c0, c1, t))
    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        c, s = math.cos(rot), math.sin(rot)
        ey = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
        a = (c / rx) ** 2 + (s / ry) ** 2
        for y in range(int(cy - ey), int(cy + ey) + 1):
            dy = y + 0.5 - cy
            b = 2 * dy * c * s * (1 / rx ** 2 - 1 / ry ** 2)
            k = dy * dy * ((s / rx) ** 2 + (c / ry) ** 2) - 1
            disc = b * b - 4 * a * k
            if disc < 0:
                continue
            root = math.sqrt(disc)
            self.span(y, int(cx + (-b - root) / (2 * a)),
                      int(cx + (-b + root) / (2 * a)), col)
    def poly(self, pts, col):
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            yc = y + 0.5
            xs = []
            for i in range(len(p)):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % len(p)]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i]), int(xs[i + 1]), col)
    def line(self, x1, y1, x2, y2, r, col):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
        self.ellipse(x1, y1, r, r, col)
        self.ellipse(x2, y2, r, r, col)
    def path(self, pts, r, col):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, col)
    def arc(self, cx, cy, rx, ry, a0, a1, r, col, rot=0.0):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append(rot_pt(cx + rx * math.cos(a), cy + ry * math.sin(a), cx, cy, rot))
        self.path(pts, r, col)
    def blob(self, cx, cy, rx, ry, col, wobble=0.14, phase=0.0):
        pts = []
        for i in range(72):
            a = i / 72 * 2 * math.pi
            m = 1 + wobble * math.sin(3 * a + phase) + wobble * 0.6 * math.sin(5 * a + phase * 2)
            pts.append((cx + rx * m * math.cos(a), cy + ry * m * math.sin(a)))
        self.poly(pts, col)
    def drop(self, cx, cy, r, col=DROP, tilt=0.0, face=False):
        pts = []
        for i in range(40):
            a = i / 40 * 2 * math.pi
            x = r * 0.72 * math.sin(a)
            y = -r * math.cos(a) - r * 0.55 * math.cos(a) ** 3
            pts.append(rot_pt(cx + x, cy + y, cx, cy, tilt))
        big = [(cx + (x - cx) * 1.14, cy + (y - cy) * 1.1) for x, y in pts]
        self.poly(big, OUT)
        self.poly(pts, col)
        self.ellipse(cx - r * 0.25, cy + r * 0.35, r * 0.18, r * 0.3, (230, 248, 255), rot=tilt)
        if face:
            self.ellipse(cx - r * 0.22, cy + r * 0.18, r * 0.09, r * 0.12, OUT)
            self.ellipse(cx + r * 0.22, cy + r * 0.18, r * 0.09, r * 0.12, OUT)
            self.arc(cx, cy + r * 0.28, r * 0.3, r * 0.22, math.pi * 0.15, math.pi * 0.85, max(3, r * 0.08), OUT)
    def save(self, path):
        raw = bytearray()
        buf = self.buf
        for y in range(W):
            raw.append(0)
            r0 = (2 * y) * S * 3
            r1 = r0 + S * 3
            for x in range(W):
                i, j = r0 + x * 6, r1 + x * 6
                raw.append((buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2)
                raw.append((buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2)
                raw.append((buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2)
        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as f:
            f.write(png)
        os.chmod(path, 0o644)

def oe(cv, cx, cy, rx, ry, col, rot=0.0, w=6):
    cv.ellipse(cx, cy, rx + w, ry + w, OUT, rot)
    cv.ellipse(cx, cy, rx, ry, col, rot)

def sky(cv, top=(120, 200, 250), bot=(205, 238, 255), ground=830):
    cv.vgrad(0, ground, top, bot)
    cv.rect(0, ground, W, W, GRASS)
    cv.rect(0, ground, W, ground + 26, GRASS_D)
    for x in range(30, 1000, 90):
        cv.line(x, ground + 70, x - 12, ground + 34, 6, GRASS_D)
        cv.line(x + 22, ground + 74, x + 34, ground + 38, 6, GRASS_D)

def sun(cv, cx, cy, r, fleeing=False):
    for i in range(12):
        a = i / 12 * 2 * math.pi
        cv.line(cx + (r + 14) * math.cos(a), cy + (r + 14) * math.sin(a),
                cx + (r + 44) * math.cos(a), cy + (r + 44) * math.sin(a), 9, SUN)
    oe(cv, cx, cy, r, r, SUN, w=7)
    if fleeing:
        cv.ellipse(cx - r * 0.32, cy - r * 0.1, r * 0.1, r * 0.14, OUT)
        cv.ellipse(cx + r * 0.32, cy - r * 0.1, r * 0.1, r * 0.14, OUT)
        cv.arc(cx, cy + r * 0.55, r * 0.34, r * 0.26, math.pi * 1.15, math.pi * 1.85, 7, OUT)
        cv.drop(cx + r * 0.85, cy - r * 0.55, r * 0.34, DROP_L, tilt=0.7)
    else:
        cv.arc(cx - r * 0.34, cy - r * 0.12, r * 0.2, r * 0.16, math.pi * 1.05, math.pi * 1.95, 7, OUT)
        cv.arc(cx + r * 0.34, cy - r * 0.12, r * 0.2, r * 0.16, math.pi * 1.05, math.pi * 1.95, 7, OUT)
        cv.arc(cx, cy + r * 0.08, r * 0.42, r * 0.34, math.pi * 0.12, math.pi * 0.88, 8, OUT)

def cloud(cv, cx, cy, rx, ry, expr="smug", look=(-0.6, 0.7)):
    # puffy storm cloud with a face: the sky that waited
    puffs = [(-0.72, 0.18, 0.52), (-0.34, -0.3, 0.62), (0.12, -0.42, 0.7),
             (0.58, -0.18, 0.58), (0.82, 0.22, 0.44), (0.0, 0.3, 0.78)]
    for dx, dy, k in puffs:
        cv.ellipse(cx + dx * rx, cy + dy * ry, rx * k + 8, ry * k + 8, OUT)
    for dx, dy, k in puffs:
        cv.ellipse(cx + dx * rx, cy + dy * ry, rx * k, ry * k, CLOUD)
    cv.ellipse(cx - rx * 0.2, cy - ry * 0.45, rx * 0.42, ry * 0.34, CLOUD_L)
    cv.rect(cx - rx * 0.92, cy + ry * 0.28, cx + rx * 0.92, cy + ry * 0.62, CLOUD)
    ex, ey = rx * 0.34, cy - ry * 0.05
    if expr == "hold":      # cheeks puffed, holding back the laugh and the rain
        oe(cv, cx - rx * 0.52, cy + ry * 0.3, rx * 0.3, ry * 0.34, CLOUD_L, w=6)
        oe(cv, cx + rx * 0.52, cy + ry * 0.3, rx * 0.3, ry * 0.34, CLOUD_L, w=6)
        for s in (-1, 1):
            cv.arc(cx + s * ex, ey, rx * 0.17, ry * 0.2, math.pi * 1.05, math.pi * 1.95, 9, OUT)
            cv.line(cx + s * ex - rx * 0.16, ey - ry * 0.34, cx + s * ex + rx * 0.16, ey - ry * 0.42, 8, OUT)
        pts = [(cx - rx * 0.2 + i * rx * 0.08, cy + ry * 0.34 + (10 if i % 2 else -10)) for i in range(6)]
        cv.path(pts, 7, OUT)
    elif expr == "wink":
        cv.arc(cx - ex, ey, rx * 0.17, ry * 0.18, math.pi * 0.05, math.pi * 0.95, 9, OUT)
        oe(cv, cx + ex, ey, rx * 0.15, ry * 0.2, WHITE, w=6)
        cv.ellipse(cx + ex + look[0] * rx * 0.06, ey + look[1] * ry * 0.09, rx * 0.07, ry * 0.1, OUT)
        cv.arc(cx, cy + ry * 0.18, rx * 0.36, ry * 0.34, math.pi * 0.1, math.pi * 0.62, 9, OUT)
    elif expr == "watch":   # eyes glued to a stopwatch, drops queued behind
        for s in (-1, 1):
            oe(cv, cx + s * ex, ey, rx * 0.16, ry * 0.22, WHITE, w=6)
            cv.ellipse(cx + s * ex + look[0] * rx * 0.07, ey + look[1] * ry * 0.11, rx * 0.075, ry * 0.11, OUT)
        oe(cv, cx, cy + ry * 0.42, rx * 0.13, ry * 0.14, OUT, w=4)
    else:                   # smug: half-lidded, looking down at the laundry
        for s in (-1, 1):
            oe(cv, cx + s * ex, ey, rx * 0.16, ry * 0.2, WHITE, w=6)
            cv.ellipse(cx + s * ex + look[0] * rx * 0.07, ey + look[1] * ry * 0.09, rx * 0.075, ry * 0.1, OUT)
            cv.line(cx + s * ex - rx * 0.17, ey - ry * 0.16, cx + s * ex + rx * 0.17, ey - ry * 0.2, 9, OUT)
        cv.arc(cx - rx * 0.05, cy + ry * 0.22, rx * 0.34, ry * 0.3, math.pi * 0.08, math.pi * 0.6, 9, OUT)

def pin(cv, x, y, col=YELLOW):
    cv.rect(x - 9, y - 6, x + 9, y + 34, OUT)
    cv.rect(x - 6, y - 3, x + 6, y + 31, col)
    cv.line(x, y + 4, x, y + 30, 3, OUT)

def shirt(cv, x, y, w, h, col, wet=0.0, sag=0.0):
    # x,y = top-left of body; sleeves stick out; wet darkens from the top
    body = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    big = [(x - 8, y - 8), (x + w + 8, y - 8), (x + w + 8, y + h + 8), (x - 8, y + h + 8)]
    for s, sx in ((-1, x), (1, x + w)):
        sl = [(sx, y + 6), (sx + s * w * 0.42, y + h * 0.3), (sx + s * w * 0.3, y + h * 0.52), (sx, y + h * 0.42)]
        cv.poly([(px + (px - x - w / 2) * 0.06, py - 6) for px, py in sl], OUT)
        cv.poly(sl, col)
    cv.poly(big, OUT)
    cv.poly(body, col)
    cv.arc(x + w / 2, y + 2, w * 0.2, h * 0.13, math.pi * 0.05, math.pi * 0.95, 7, OUT)
    if wet > 0:
        wh = h * wet
        cv.poly([(x, y), (x + w, y), (x + w, y + wh),
                 (x + w * 0.7, y + wh + 26), (x + w * 0.45, y + wh - 8),
                 (x + w * 0.2, y + wh + 30), (x, y + wh)], WET)
        for dx in (0.25, 0.55, 0.82):
            cv.line(x + w * dx, y + wh + 18, x + w * dx, y + wh + 58, 6, DROP)
            cv.ellipse(x + w * dx, y + wh + 68, 8, 11, DROP)
    pin(cv, x + w * 0.18, y - 30)
    pin(cv, x + w * 0.82, y - 30)

def pants(cv, x, y, w, h, col, wet=0.0):
    pts = [(x, y), (x + w, y), (x + w * 0.92, y + h), (x + w * 0.56, y + h),
           (x + w * 0.5, y + h * 0.45), (x + w * 0.44, y + h), (x + w * 0.08, y + h)]
    cv.poly([(px + (px - x - w / 2) * 0.08, py - 7) for px, py in pts], OUT)
    cv.poly(pts, col)
    cv.line(x + 4, y + h * 0.14, x + w - 4, y + h * 0.14, 6, OUT)
    if wet > 0:
        cv.rect(x + 3, y + 3, x + w - 3, y + h * wet, WET)
    pin(cv, x + w * 0.2, y - 30)
    pin(cv, x + w * 0.8, y - 30)

def sock(cv, x, y, w, h, col):
    pts = [(x, y), (x + w, y), (x + w, y + h * 0.62), (x + w * 1.55, y + h * 0.8),
           (x + w * 1.55, y + h), (x, y + h)]
    cv.poly([(px - 6, py - 6) for px, py in pts], OUT)
    cv.poly(pts, col)
    cv.rect(x, y, x + w, y + h * 0.16, RED)
    pin(cv, x + w * 0.5, y - 30)

def clothesline(cv, x0, x1, y, sag=26):
    for x in (x0, x1):
        cv.line(x, y - 8, x, 880, 13, OUT)
        cv.line(x, y - 8, x, 880, 7, (150, 105, 70))
        cv.line(x - 44, y + 4, x + 44, y + 4, 10, OUT)
        cv.line(x - 44, y + 4, x + 44, y + 4, 5, (150, 105, 70))
    pts = []
    for i in range(33):
        t = i / 32
        pts.append((x0 + (x1 - x0) * t, y + sag * 4 * t * (1 - t)))
    cv.path(pts, 5, OUT)
    return pts

def line_y(x, x0, x1, y, sag=26):
    t = (x - x0) / max(1.0, x1 - x0)
    return y + sag * 4 * t * (1 - t)

def face(cv, cx, cy, r, expr, look=(0.0, -0.8)):
    oe(cv, cx, cy, r, r * 1.04, SKIN, w=8)
    # hair cap + bun
    cv.arc(cx, cy - r * 0.18, r * 0.98, r * 0.9, math.pi * 1.02, math.pi * 1.98, r * 0.3, HAIR)
    oe(cv, cx + r * 0.72, cy - r * 0.88, r * 0.34, r * 0.34, HAIR, w=6)
    cv.ellipse(cx - r * 0.58, cy + r * 0.34, r * 0.2, r * 0.12, (250, 175, 155))
    cv.ellipse(cx + r * 0.58, cy + r * 0.34, r * 0.2, r * 0.12, (250, 175, 155))
    for s in (-1, 1):
        ex, ey = cx + s * r * 0.36, cy - r * 0.08
        if expr == "happy":
            cv.arc(ex, ey, r * 0.17, r * 0.15, math.pi * 1.05, math.pi * 1.95, max(5, r * 0.07), OUT)
        else:
            oe(cv, ex, ey, r * 0.19, r * 0.24, WHITE, w=6)
            cv.ellipse(ex + look[0] * r * 0.09, ey + look[1] * r * 0.13, r * 0.09, r * 0.13, OUT)
            cv.ellipse(ex + look[0] * r * 0.09 - r * 0.03, ey + look[1] * r * 0.13 - r * 0.05, r * 0.032, r * 0.045, WHITE)
        if expr == "betrayed":
            cv.line(ex - s * r * 0.2, ey - r * 0.46, ex + s * r * 0.2, ey - r * 0.3, max(5, r * 0.08), OUT)
        elif expr == "shock":
            cv.arc(ex, ey - r * 0.34, r * 0.2, r * 0.14, math.pi * 1.1, math.pi * 1.9, max(5, r * 0.07), OUT)
    if expr == "happy":
        cv.arc(cx, cy + r * 0.3, r * 0.4, r * 0.34, math.pi * 0.12, math.pi * 0.88, max(6, r * 0.09), OUT)
    elif expr == "shock":
        oe(cv, cx, cy + r * 0.52, r * 0.2, r * 0.27, (130, 55, 55), w=6)
        cv.ellipse(cx, cy + r * 0.64, r * 0.12, r * 0.1, PINK)
    elif expr == "smug":
        cv.arc(cx, cy + r * 0.34, r * 0.36, r * 0.28, math.pi * 0.15, math.pi * 0.7, max(6, r * 0.09), OUT)
    else:  # betrayed: flat wavy line, the sky waited for this
        pts = [(cx - r * 0.34 + i * r * 0.17, cy + r * 0.52 + (r * 0.07 if i % 2 else -r * 0.07)) for i in range(5)]
        cv.path(pts, max(5, r * 0.08), OUT)

def person(cv, cx, ground, h, expr, arm_l, arm_r, look=(0.0, -0.8), shirt_col=TEAL, pants_col=(70, 90, 180), lean=0.0):
    # arm_l/arm_r: (dx, dy) hand offsets from shoulder, in units of h
    r = h * 0.17
    hip_y = ground - h * 0.42
    sh_y = ground - h * 0.72
    head_cy = sh_y - r * 1.12
    # legs
    cv.line(cx - h * 0.07, hip_y, cx - h * 0.13, ground - 8, h * 0.075, OUT)
    cv.line(cx - h * 0.07, hip_y, cx - h * 0.13, ground - 8, h * 0.052, pants_col)
    cv.line(cx + h * 0.07, hip_y, cx + h * 0.15, ground - 8, h * 0.075, OUT)
    cv.line(cx + h * 0.07, hip_y, cx + h * 0.15, ground - 8, h * 0.052, pants_col)
    for fx in (cx - h * 0.13, cx + h * 0.15):
        cv.ellipse(fx + 14, ground - 6, h * 0.085, h * 0.038, OUT)
        cv.ellipse(fx + 14, ground - 10, h * 0.075, h * 0.032, RED)
    # torso
    torso = [(cx - h * 0.17 + lean, sh_y), (cx + h * 0.17 + lean, sh_y),
             (cx + h * 0.14, hip_y + 14), (cx - h * 0.14, hip_y + 14)]
    cv.poly([(x + (x - cx) * 0.1, y - 6) for x, y in torso], OUT)
    cv.poly(torso, shirt_col)
    # arms (sleeve then skin, big round hands)
    for s, (adx, ady) in ((-1, arm_l), (1, arm_r)):
        sx, sy = cx + s * h * 0.16 + lean, sh_y + h * 0.04
        hx, hy = sx + adx * h, sy + ady * h
        mx, my = sx + adx * h * 0.42, sy + ady * h * 0.42
        cv.line(sx, sy, mx, my, h * 0.082, OUT)
        cv.line(sx, sy, mx, my, h * 0.06, shirt_col)
        cv.line(mx, my, hx, hy, h * 0.07, OUT)
        cv.line(mx, my, hx, hy, h * 0.048, SKIN)
        oe(cv, hx, hy, h * 0.055, h * 0.055, SKIN, w=5)
    face(cv, cx + lean, head_cy, r, expr, look)
    return (cx + lean, head_cy, r)

def basket(cv, cx, cy, w, empty=True):
    h = w * 0.52
    pts = [(cx - w / 2, cy), (cx + w / 2, cy), (cx + w * 0.38, cy + h), (cx - w * 0.38, cy + h)]
    cv.poly([(x + (x - cx) * 0.07, y - 6) for x, y in pts], OUT)
    cv.poly(pts, (240, 200, 120))
    for t in (0.3, 0.55, 0.8):
        cv.line(cx - w / 2 + w * 0.12 * t, cy + h * t, cx + w / 2 - w * 0.12 * t, cy + h * t, 6, (190, 145, 80))
    for dx in (-0.3, -0.1, 0.1, 0.3):
        cv.line(cx + w * dx, cy + 6, cx + w * dx * 0.8, cy + h - 6, 6, (190, 145, 80))
    cv.rect(cx - w / 2 - 8, cy - 16, cx + w / 2 + 8, cy + 8, OUT)
    cv.rect(cx - w / 2 - 2, cy - 11, cx + w / 2 + 2, cy + 3, (250, 215, 140))
    if empty:
        cv.ellipse(cx, cy - 12, w * 0.4, 15, (120, 85, 50))

def rain(cv, x0, x1, y0, y1, n, r=26, seed=7, face=False):
    # deterministic fat first drops, slight slant
    state = seed * 1234567 + 89
    for i in range(n):
        state = (state * 1103515245 + 12345) % 2147483648
        fx = (state % 10000) / 10000
        state = (state * 1103515245 + 12345) % 2147483648
        fy = (state % 10000) / 10000
        x = x0 + fx * (x1 - x0)
        y = y0 + fy * (y1 - y0)
        cv.line(x - r * 0.5, y - r * 1.7, x - r * 0.18, y - r * 0.7, 6, DROP_L)
        cv.drop(x, y, r * (0.8 + 0.45 * ((i * 37) % 10) / 10), DROP, tilt=0.18, face=face and i % 3 == 0)


def scene(cv):
    # The drops have been queuing behind the cloud, stopwatch running,
    # waiting for the last shirt to go up.
    sky(cv)
    sun(cv, 112, 122, 70, fleeing=True)
    cloud(cv, 470, 210, 320, 165, expr="watch", look=(0.85, 0.55))
    # stopwatch in the cloud's puff hand, needle at the top
    cv.line(720, 300, 838, 330, 34, OUT)
    cv.line(720, 300, 838, 330, 24, CLOUD)
    oe(cv, 878, 402, 78, 78, WHITE, w=9)
    cv.rect(858, 300, 898, 328, OUT)
    cv.rect(866, 308, 890, 322, RED)
    for i in range(12):
        a = i / 12 * 2 * math.pi
        cv.line(878 + 54 * math.cos(a), 402 + 54 * math.sin(a),
                878 + 66 * math.cos(a), 402 + 66 * math.sin(a), 7, OUT)
    cv.line(878, 402, 878, 348, 11, RED)
    cv.ellipse(878, 402, 13, 13, OUT)
    # the queue of impatient drops, faces on, lined up behind the cloud
    for i, (x, y, r) in enumerate(((150, 330, 40), (238, 300, 46), (150, 452, 44),
                                   (252, 428, 38), (356, 356, 34))):
        cv.drop(x, y, r, DROP, tilt=0.12, face=True)
    clothesline(cv, 70, 954, 560)
    shirt(cv, 130, line_y(205, 70, 954, 560) + 26, 156, 200, WHITE)
    pants(cv, 360, line_y(430, 70, 954, 560) + 26, 144, 220, TEAL)
    shirt(cv, 580, line_y(655, 70, 954, 560) + 26, 156, 200, PINK)
    # owner just pinning the last sock, back half-turned, unaware
    person(cv, 796, 966, 440, "happy", (0.1, -0.52), (0.3, -0.46),
           shirt_col=PURPLE, pants_col=(70, 90, 180))
    sock(cv, 892, line_y(920, 70, 954, 560) + 26, 52, 112, YELLOW)
    basket(cv, 640, 886, 180)
    # first three drops released, diving for the shirts
    for x, y in ((300, 520), (500, 500), (700, 528)):
        cv.line(x - 26, y - 74, x - 8, y - 30, 8, DROP_L)
        cv.drop(x, y, 34, DROP, tilt=0.2, face=True)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = Canvas()
    scene(cv)
    cv.save(os.path.join(out_dir, "entry.png"))

if __name__ == "__main__":
    main()
