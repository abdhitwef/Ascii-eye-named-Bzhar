"""VIOLET NEON ASCII EYE - Windows 10/11, Python 3.12, pygame + numpy.

ESC beenden | F11 Vollbild | +/- Groesse | Leertaste blinzeln | linke Maustaste: Fenster ziehen
"""
import argparse
import ctypes
import math
import random
from ctypes import wintypes

import numpy as np
import pygame

FPS = 60
# Gleich lange Zeichenrampen: 0 = Haut/Sklera, 1 = Iris, 2 = Wimpern
RAMPS = (" ..::--==+*#%%@@", " .,:;ixoxXZ0#&@@", " .'::||//||HH##M")


# ---------------------------------------------------------------- Windows
class Win32:
    """Globale Mausposition und Fensterposition (auch ausserhalb des Fensters)."""

    def __init__(self):
        try:  # sonst stimmen die Koordinaten bei Bildschirmskalierung nicht
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
        self.u32 = ctypes.WinDLL("user32")
        self.u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self.u32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        self.u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
        self.last = (0, 0)

    def cursor(self):
        p = wintypes.POINT()
        if self.u32.GetCursorPos(ctypes.byref(p)):  # schlaegt z.B. bei Sperrbildschirm fehl
            self.last = (p.x, p.y)
        return self.last

    def origin(self):
        p = wintypes.POINT(0, 0)
        self.u32.ClientToScreen(pygame.display.get_wm_info()["window"], ctypes.byref(p))
        return p.x, p.y

    def move(self, x, y):
        # SWP_NOSIZE | SWP_NOZORDER
        self.u32.SetWindowPos(pygame.display.get_wm_info()["window"], None, int(x), int(y), 0, 0, 0x0005)


# ---------------------------------------------------------------- Verhalten
class Gaze:
    """Kritisch gedaempfte Feder: fluessig, ohne Ueberschwingen."""

    def __init__(self):
        self.pos = np.zeros(2)
        self.vel = np.zeros(2)

    def update(self, dx, dy, dt):
        soft = math.hypot(dx, dy) + 320.0
        target = np.array([0.40 * dx / soft, 0.17 * dy / soft])
        w = 16.0
        self.vel += (w * w * (target - self.pos) - 2 * w * self.vel) * dt
        self.pos += self.vel * dt
        return self.pos


class Blink:
    DURATION = 0.24

    def __init__(self):
        self.start = -10.0
        self.next = 2.0

    def openness(self, t):
        if t >= self.next:
            self.start = t
            double = random.random() < 0.15
            self.next = t + (0.35 if double else random.uniform(2.5, 6.0))
        p = (t - self.start) / self.DURATION
        if p >= 1.0:
            return 1.0
        x = 1 - p / 0.4 if p < 0.4 else (p - 0.4) / 0.6  # schnell zu, langsamer auf
        return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- Augenmodell
class EyeModel:
    """Berechnet pro Zelle Helligkeit, Material (Zeichensatz) und Palette."""

    def __init__(self, cols, rows, cw, ch):
        w, h = cols * cw, rows * ch
        self.a = min(w * 0.42, h * 0.57)  # halbe Augenbreite in Pixeln
        x = (np.arange(cols) + 0.5) * cw - w / 2
        y = (np.arange(rows) + 0.5) * ch - h * 0.54
        self.u, self.v = np.meshgrid((x / self.a).astype(np.float32), (y / self.a).astype(np.float32))
        u = self.u
        core = np.clip(1 - u * u, 0, None)
        self.yt0 = -0.46 * core ** 0.85 - 0.02 * u
        self.yb0 = 0.38 * core - 0.02 * u
        self.yc = 0.18 * core - 0.02 * u  # hier treffen sich die Lider
        rng = np.random.default_rng(7)
        self.grain = rng.random(u.shape, dtype=np.float32) - 0.5
        self.particles = rng.random((160, 4))
        self.ring_r = np.hypot(u, self.v * 1.35)
        self.ring_a = np.arctan2(self.v * 1.35, u)

    def frame(self, t, gaze, op):
        u, v = self.u, self.v
        gx, gy = float(gaze[0]), float(gaze[1])
        au = np.abs(u)
        val = np.zeros(u.shape, np.float32)
        mat = np.zeros(u.shape, np.int8)
        pal = np.zeros(u.shape, np.int8)

        def layer(new, material=0, palette=0):
            m = new > np.maximum(val, 0.08)
            val[m] = new[m]
            mat[m] = material
            pal[m] = palette

        # HUD-Ringe
        for radius, speed, n, level in ((1.19, 0.6, 24, 0.34), (1.30, -0.35, 9, 0.24)):
            ring = (np.abs(self.ring_r - radius) < 0.012) & (np.sin(self.ring_a * n + t * speed * 8) > 0)
            layer(ring * level, palette=1)

        # Augenbraue, Lidfalte, Haut
        brow_y = -0.80 + 0.24 * (u + 0.1) ** 2
        thick = 0.05 * np.clip(1 - (u / 1.1) ** 2, 0, 1) + 0.004
        hair = 0.65 + 0.35 * np.sin(u * 70 - v * 110)
        layer(0.6 * np.exp(-((v - brow_y) / thick) ** 2) * (au < 1.05) * hair)
        layer(0.45 * np.exp(-((v - self.yt0 * 1.35 + 0.05) / 0.016) ** 2) * (au < 0.95))
        layer((0.17 + 0.1 * self.grain) * np.exp(-((v - self.yt0 * 1.15) / 0.11) ** 2) * (au < 1))

        yt = self.yc + (self.yt0 - self.yc) * op
        yb = self.yc + (self.yb0 - self.yc) * op
        eye = (au < 1) & (v > yt) & (v < yb)

        # Sklera mit feinen Adern und blickabhaengigem Licht
        light = np.clip(1 + 1.1 * u * gx + 2.4 * v * gy, 0.6, 1.5)
        veins = (np.abs(np.sin(v * 38 + np.sin(u * 13) * 3 + u * 9)) < 0.09) * au * 0.2
        lidshade = np.clip((v - yt) / 0.14, 0.25, 1)
        sclera = np.clip((0.44 - 0.28 * u * u + 0.12 * self.grain + veins) * light * lidshade, 0.1, 0.8)

        # Iris
        ri = 0.36
        cx, cy = gx, gy - 0.02
        dx = (u - cx) / (1 - 0.6 * gx * gx)  # perspektivische Stauchung
        dy = v - cy
        r = np.hypot(dx, dy) / ri
        ang = np.arctan2(dy, dx)
        fibers = (0.5 + 0.28 * np.sin(ang * 34 + 4 * np.sin(ang * 7) + r * 5)
                  + 0.22 * np.sin(ang * 83 - r * 13 + t * 1.5))
        pulse = 1 + 0.12 * math.sin(t * 2.4)
        iris = (0.14 + 0.55 * fibers * (1.15 - 0.45 * r)
                + 0.36 * np.exp(-((r - 0.55) / 0.07) ** 2)
                + 0.55 * np.exp(-((r - 0.92) / 0.05) ** 2)
                + 0.22 * np.clip(dy / ri, 0, 1)) * pulse
        iris = np.where(r > 0.99, 0.12, iris) * lidshade
        in_iris = eye & (r < 1.06)

        val[eye] = sclera[eye]
        mat[eye] = 0
        pal[eye] = 0
        val[in_iris] = np.clip(iris, 0.09, 1)[in_iris]
        mat[in_iris] = 1
        pal[in_iris & ((np.abs(r - 0.55) < 0.12) | (np.abs(r - 0.92) < 0.07))] = 1

        # Pupille (wandert etwas weiter als die Iris -> Tiefenwirkung)
        pr = 0.135 * (1 + 0.06 * math.sin(t * 1.7))
        pd = np.hypot((u - cx - gx * 0.08) / (1 - 0.6 * gx * gx), v - cy - gy * 0.1)
        rim = in_iris & (np.abs(pd - pr) < 0.02)
        val[rim] = 0.95
        pal[rim] = 1
        val[eye & (pd < pr - 0.012)] = 0

        # Glanzlichter
        for hx, hy, hr in ((gx * 0.6 - 0.11, gy * 0.6 - 0.12, 0.055), (gx * 0.6 + 0.11, gy * 0.6 + 0.09, 0.025)):
            val[eye & (np.hypot(u - hx, (v - hy) * 1.2) < hr)] = 1.0

        # Lidkanten
        layer(0.92 * np.exp(-((v - yt) / 0.022) ** 2) * (au < 1.02), 2)
        layer(0.72 * np.exp(-((v - yb) / 0.015) ** 2) * (au < 1.0), 2, 1)

        # Geschwungene Wimpern oben und unten
        for hgt, length, curve, freq, sharp, level in (
                (yt - v, 0.07 + 0.13 * np.clip(1 - u * u, 0, 1), 1.2, 19, 10, 0.85),
                (v - yb, 0.065, 0.8, 17, 16, 0.55)):
            s = u - u * hgt * curve
            strand = np.abs(np.cos(s * math.pi * freq + np.sin(s * 23))) ** sharp
            fade = 1 - 0.6 * np.clip(hgt / length, 0, 1)
            layer(level * strand * fade * ((hgt > 0) & (hgt < length) & (au < 1.02)), 2)

        # Schimmern, Scanlines, Partikel
        val += np.roll(self.grain, int(t * 14), axis=1) * 0.07 * (val > 0.1)
        val[1::2] *= 0.88
        band = (t * 0.22) % 1.4 - 0.2
        rows, cols = val.shape
        pos = np.arange(rows, dtype=np.float32)[:, None] / rows
        val *= 1 + 0.4 * np.exp(-((pos - band) / 0.03) ** 2)

        px, py, speed, phase = self.particles.T
        ix = ((px * cols + np.sin(t + phase * 6.28) * 2) % cols).astype(int)
        iy = (((py - t * (0.01 + speed * 0.04)) % 1) * rows).astype(int)
        free = val[iy, ix] < 0.1
        val[iy[free], ix[free]] = 0.2 + 0.4 * np.abs(np.sin(t * 2 + phase[free] * 6.28))
        return val, mat, pal


# ---------------------------------------------------------------- Rendering
def build_palette(stops):
    xs = np.linspace(0, 1, len(stops))
    lv = np.linspace(0, 1, 32)
    return np.stack([np.interp(lv, xs, [s[i] for s in stops]) for i in range(3)], axis=1).astype(np.uint8)


class AsciiRenderer:
    VIOLET = ((35, 0, 70), (90, 10, 170), (145, 35, 240), (190, 100, 255), (245, 225, 255))
    MAGENTA = ((55, 0, 60), (140, 0, 140), (225, 20, 205), (255, 90, 235), (255, 230, 250))

    def __init__(self, width, height):
        self.ch = max(9, height // 68)
        font = pygame.font.SysFont("consolas", self.ch + 2, bold=True)
        self.cw = max(5, font.size("M")[0])
        self.cols, self.rows = width // self.cw, height // self.ch
        self.offset = ((width - self.cols * self.cw) // 2, (height - self.rows * self.ch) // 2)
        self.lut = np.concatenate([build_palette(self.VIOLET), build_palette(self.MAGENTA)])

        glyphs = sorted(set("".join(RAMPS)))
        self.ramps = np.array([[glyphs.index(c) for c in ramp] for ramp in RAMPS])
        white = []
        for g in glyphs:  # jedes Zeichen nur einmal rendern, dann einfaerben
            cell = pygame.Surface((self.cw, self.ch))
            img = font.render(g, True, (255, 255, 255))
            cell.blit(img, img.get_rect(center=(self.cw / 2, self.ch / 2)))
            white.append(cell)
        self.atlas = []
        for color in self.lut.tolist():
            tinted = []
            for cell in white:
                s = cell.copy()
                s.fill(color, special_flags=pygame.BLEND_RGB_MULT)
                tinted.append(s.convert())
            self.atlas.append(tinted)

    def draw(self, screen, val, mat, pal, t):
        val = np.clip(val, 0, 1)
        level = (val * 31).astype(np.int16)
        chars = self.ramps[mat, level // 2]
        color = pal.astype(np.int16) * 32 + level
        visible = val > 0.08
        ys, xs = np.nonzero(visible)
        ox, oy = self.offset
        atlas = self.atlas
        screen.fill((0, 0, 0))
        screen.blits([(atlas[c][g], (x, y)) for c, g, x, y in zip(
            color[ys, xs].tolist(), chars[ys, xs].tolist(),
            (xs * self.cw + ox).tolist(), (ys * self.ch + oy).tolist())], doreturn=False)

        # Pulsierender Glow: Farbraster verkleinern, weich hochskalieren, addieren
        strength = 0.34 + 0.13 * math.sin(t * 2.4)
        rgb = (self.lut[color] * (val * visible * strength)[..., None]).astype(np.uint8)
        low = pygame.surfarray.make_surface(rgb.swapaxes(0, 1))
        low = pygame.transform.smoothscale(low, (self.cols // 2, self.rows // 2))
        glow = pygame.transform.smoothscale(low, (self.cols * self.cw, self.rows * self.ch))
        screen.blit(glow, self.offset, special_flags=pygame.BLEND_RGB_ADD)


# ---------------------------------------------------------------- Anwendung
class App:
    def __init__(self, width, height, fullscreen):
        self.win = Win32()
        pygame.init()
        pygame.display.set_caption("Violet Neon ASCII Eye")
        self.desktop = pygame.display.get_desktop_sizes()[0]
        self.size = (width, height)
        self.fullscreen = fullscreen
        self.rebuild()

    def rebuild(self):
        dw, dh = self.desktop
        w, h = self.desktop if self.fullscreen else (
            max(500, min(self.size[0], dw)), max(350, min(self.size[1], dh)))
        self.size_now = (w, h)
        self.screen = pygame.display.set_mode((w, h), pygame.NOFRAME)
        self.win.move((dw - w) // 2, (dh - h) // 2)
        pygame.mouse.set_visible(False)
        self.renderer = AsciiRenderer(w, h)
        r = self.renderer
        self.model = EyeModel(r.cols, r.rows, r.cw, r.ch)

    def run(self):
        clock = pygame.time.Clock()
        gaze, blink = Gaze(), Blink()
        t, glitch_end, bands, drag = 0.0, 0.0, [], None
        while True:
            dt = min(clock.tick(FPS) / 1000, 0.04)
            t += dt
            for e in pygame.event.get():
                if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                    pygame.quit()
                    return
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_SPACE:
                        blink.start = t
                    elif e.key == pygame.K_F11:
                        self.fullscreen = not self.fullscreen
                        self.rebuild()
                    elif e.key in (pygame.K_PLUS, pygame.K_KP_PLUS, pygame.K_MINUS, pygame.K_KP_MINUS):
                        f = 1.1 if e.key in (pygame.K_PLUS, pygame.K_KP_PLUS) else 1 / 1.1
                        if not self.fullscreen:
                            self.size = (round(self.size_now[0] * f), round(self.size_now[1] * f))
                            self.rebuild()
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and not self.fullscreen:
                    (mx, my), (wx, wy) = self.win.cursor(), self.win.origin()
                    drag = (mx - wx, my - wy)
                elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                    drag = None

            mx, my = self.win.cursor()
            if drag:
                self.win.move(mx - drag[0], my - drag[1])
            wx, wy = self.win.origin()
            w, h = self.size_now
            look = gaze.update(mx - (wx + w / 2), my - (wy + h * 0.54), dt)
            val, mat, pal = self.model.frame(t, look, blink.openness(t))

            # Gelegentlicher Glitch: einige Zeilenbaender verschieben
            if t > glitch_end and random.random() < 0.35 * dt:
                glitch_end = t + 0.12
                bands = [(random.randrange(self.renderer.rows - 4), random.randint(1, 3),
                          random.choice((-5, -3, 3, 5))) for _ in range(4)]
            if t < glitch_end:
                for row, height, shift in bands:
                    for arr in (val, mat, pal):
                        arr[row:row + height] = np.roll(arr[row:row + height], shift, axis=1)
                    pal[row:row + height] = 1

            self.renderer.draw(self.screen, val, mat, pal, t)
            pygame.display.flip()


def main():
    ap = argparse.ArgumentParser(description="Violet Neon ASCII Eye")
    ap.add_argument("--width", type=int, default=1100)
    ap.add_argument("--height", type=int, default=750)
    ap.add_argument("--fullscreen", action="store_true")
    args = ap.parse_args()
    App(args.width, args.height, args.fullscreen).run()


if __name__ == "__main__":
    main()
