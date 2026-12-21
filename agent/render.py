"""Step 4: draw the animated video (cairo) and encode it with the voice (FFmpeg).

Editorial style: paper / ink / one signal red, Anton headlines, red diagonal wipe between scenes,
short zoom "punch-ins" on hook keywords, word-by-word captions.
"""
import math
import random
import re
import subprocess

import cairocffi as cairo

import words_to_captions as wtc

PAPER = (0.925, 0.906, 0.863); INK = (0.08, 0.08, 0.085); RED = (0.898, 0.196, 0.176)
GREY = (0.60, 0.585, 0.55); DARKGREY = (0.30, 0.30, 0.31); WHITE = (1, 1, 1)
DISPLAY, SANS, MONO = "Anton", "Inter", "DejaVu Sans Mono"
DARK_KINDS = {"date", "stat", "quote", "question"}


def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def lin(t, a, b): return clamp((t - a) / (b - a)) if b > a else float(t >= a)
def eout(x): x = clamp(x); return 1 - (1 - x) ** 3
def einout(x): x = clamp(x); return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
def back(x): x = clamp(x); c = 1.9; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def norm(w): return re.sub(r"[^\w]", "", w.lower())


class D:
    def __init__(s, ctx, W, H): s.c, s.W, s.H = ctx, W, H
    def bg(s, col): s.c.set_source_rgb(*col); s.c.paint()
    def rect(s, x, y, w, h, col, a=1.0, r=0):
        c = s.c; c.set_source_rgba(*col, a)
        if r:
            c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()
        else:
            c.rectangle(x, y, w, h)
        c.fill()
    def circle(s, x, y, r, col, a=1.0, stroke=0):
        s.c.set_source_rgba(*col, a); s.c.arc(x, y, r, 0, 2 * math.pi)
        if stroke: s.c.set_line_width(stroke); s.c.stroke()
        else: s.c.fill()
    def font(s, face, size, bold=False):
        s.c.select_font_face(face, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        s.c.set_font_size(size)
    def tw(s, txt, face, size, bold=False):
        s.font(face, size, bold); return s.c.text_extents(txt)[4]
    def text(s, txt, x, y, size, col=INK, face=SANS, bold=False, align="l", a=1.0):
        if a <= 0 or not txt: return
        s.font(face, size, bold); w = s.c.text_extents(txt)[4]
        if align == "c": x -= w / 2
        elif align == "r": x -= w
        s.c.set_source_rgba(*col, a); s.c.move_to(x, y); s.c.show_text(txt)
    def fit(s, txt, face, max_w, max_size, max_lines=3, bold=False, min_size=36):
        """Largest size (<= max_size) at which txt wraps into <= max_lines lines of max_w."""
        size = max_size
        while True:
            lines, cur = [], ""
            for word in txt.split():
                trial = (cur + " " + word).strip()
                if s.tw(trial, face, size, bold) <= max_w or not cur: cur = trial
                else: lines.append(cur); cur = word
            if cur: lines.append(cur)
            widest = max(s.tw(l, face, size, bold) for l in lines) if lines else 0
            if (len(lines) <= max_lines and widest <= max_w) or size <= min_size:
                return size, lines
            size = int(size * 0.92)
    def zoom(s, k): s.c.translate(s.W / 2, s.H / 2); s.c.scale(k, k); s.c.translate(-s.W / 2, -s.H / 2)


class Video:
    def __init__(self, episode, timings, cfg):
        v = cfg["video"]
        self.W, self.H, self.FPS = v["width"], v["height"], v["fps"]
        self.ep, self.tm = episode, timings
        self.dur = timings["duration"]
        self.words = timings["words"]
        sc = timings["scenes"]
        # visual scene i runs from just before its narration starts until the next scene's visual start
        self.bounds = [0.0] + [max(0.0, s["start"] - 0.25) for s in sc[1:]] + [self.dur + 1]
        self.hooks = {norm(k) for k in episode.get("hook_keywords", [])}
        self.punches = [w["start"] for w in self.words if norm(w["word"]) in self.hooks]
        cw = [{"word": w["word"], "start": w["start"], "end": w["end"]} for w in self.words]
        self.cues = wtc.group(cw, 38, 2, 5.0, 12, 0.6)
        self.ctimes = wtc.timings(self.cues, 0.8, 0.15)
        self.emph = self.hooks | {norm(w["word"]) for w in self.words if re.search(r"\d", w["word"])}
        rnd = random.Random(1)
        self.grain = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W // 2, self.H // 2)
        buf = bytearray(self.W // 2 * self.H // 2 * 4)
        for i in range(0, len(buf), 4):
            v = rnd.randint(0, 255) * 18 // 255
            buf[i] = buf[i + 1] = buf[i + 2] = v; buf[i + 3] = 18
        self.grain.get_data()[:] = bytes(buf); self.grain.mark_dirty()

    # ---------------------------------------------------------------- helpers
    def scene_words(self, i): return [w for w in self.words if w["scene"] == i]

    def when(self, i, text, default):
        """Time the first significant word of `text` is spoken in scene i (else default)."""
        keys = [norm(x) for x in text.split() if len(norm(x)) > 3] or [norm(x) for x in text.split()]
        for w in self.scene_words(i):
            if keys and norm(w["word"]) in keys[:2]:
                return w["start"]
        return default

    # ---------------------------------------------------------------- scenes
    def draw_scene(self, d, i, T):
        s = self.ep["scenes"][i]; k = s["kind"]
        t0 = self.bounds[i]; u = T - t0; dur = self.bounds[i + 1] - t0
        W, H = self.W, self.H
        d.bg(INK if k in DARK_KINDS else PAPER)
        fg = PAPER if k in DARK_KINDS else INK
        heading = s.get("heading", "")
        if heading and k not in ("date", "quote", "question"):
            d.text(heading.upper(), 120, 170, 40, RED, SANS, True, a=eout(lin(u, .1, .5)))
        if k == "date":
            size, lines = d.fit(s.get("big", ""), DISPLAY, W - 300, 260, 1)
            d.c.save(); d.c.translate(W / 2, 520); d.c.scale(1 + 0.03 * u / max(dur, 1), 1 + 0.03 * u / max(dur, 1)); d.c.translate(-W / 2, -520)
            d.text(lines[0], W / 2, 560, size, PAPER, DISPLAY, align="c", a=eout(lin(u, .1, .6))); d.c.restore()
            d.text(heading.upper(), W / 2, 560 - size * 0.95, 40, GREY, SANS, True, "c", a=eout(lin(u, .4, .8)))
            d.text(s.get("small", "").upper(), W / 2, 680, 46, RED, SANS, True, "c", a=eout(lin(u, .9, 1.3)))
        elif k == "headline":
            size, lines = d.fit(s.get("big", ""), DISPLAY, W - 260, 150, 3)
            y = 200 + size
            for li, line in enumerate(lines):
                a = eout(lin(u, .2 + li * .35, .55 + li * .35))
                d.text(line, 120, y + 40 * (1 - a), size, INK, DISPLAY, a=a); y += size * 1.12
            d.text(s.get("small", ""), 120, y + 40, 46, DARKGREY, SANS, True, a=eout(lin(u, .3 + len(lines) * .35, .7 + len(lines) * .35)))
        elif k == "stat":
            big = s.get("big", "")
            m = re.search(r"[\d][\d,.\s]*", big)
            ts = self.when(i, big, t0 + .4) - t0
            if m:
                raw = m.group(0).strip(); num = float(raw.replace(",", "").replace(" ", "") or 0)
                dec = len(raw.split(".")[1]) if "." in raw else 0
                kk = eout(lin(u, ts - .2, ts + 1.2))
                val = f"{num * kk:,.{dec}f}" if "," in raw else f"{num * kk:.{dec}f}"
                shown = big[:m.start()] + val + (" " if raw.endswith(" ") else "") + big[m.end():]
            else:
                shown = big
            size, lines = d.fit(big, DISPLAY, W - 300, 260, 2)
            y = 520 if len(lines) == 1 else 430
            for li, line in enumerate(lines if not m else [shown] if len(lines) == 1 else lines):
                d.text(line, W / 2, y + li * size * 1.05, size, PAPER, DISPLAY, align="c", a=eout(lin(u, ts - .3, ts)))
            d.text(s.get("small", "").upper(), W / 2, y + (len(lines) - 1) * size * 1.05 + 110, 46, RED, SANS, True, "c", a=eout(lin(u, ts + .4, ts + .8)))
        elif k == "list":
            items = s.get("items", [])[:5]
            span = max(1.0, dur * 0.7)
            for j, it in enumerate(items):
                default = t0 + .4 + j * span / max(1, len(items))
                ts = min(self.when(i, it, default), default + 1.5) - t0
                a = back(lin(u, ts - .15, ts + .25)); y = 290 + j * 125
                if lin(u, ts - .15, ts + .25) <= 0: continue
                d.c.save(); d.c.translate(160, y); d.c.scale(max(.01, a), max(.01, a))
                d.circle(0, 0, 40, RED); d.text(str(j + 1), 0, 17, 46, WHITE, DISPLAY, align="c"); d.c.restore()
                size, lines = d.fit(it, SANS, W - 420, 52, 1, True, 30)
                d.text(lines[0], 230, y + size * .35, size, INK, SANS, True, a=clamp(a))
        elif k == "contrast":
            for j, (txt, col) in enumerate(((s.get("left", ""), INK), (s.get("right", ""), RED))):
                ts = (0.3 if j == 0 else self.when(i, txt, t0 + dur * 0.45) - t0)
                a = eout(lin(u, ts - .2, ts + .2)); x = 120 + j * 920
                d.rect(x, 270 + 40 * (1 - a), 760, 480, col, a, 16)
                size, lines = d.fit(txt, DISPLAY, 660, 110, 3)
                yy = 270 + 240 - (len(lines) - 1) * size * 0.55 + size * 0.35
                for li, line in enumerate(lines):
                    d.text(line, x + 380, yy + li * size * 1.1 + 40 * (1 - a), size, PAPER, DISPLAY, align="c", a=a)
            d.text("VS", W / 2, 532, 56, GREY, DISPLAY, align="c", a=eout(lin(u, dur * .4, dur * .5)))
        elif k == "quote":
            d.text("\u201c", 140, 420, 360, RED, DISPLAY, a=eout(lin(u, .1, .4)))
            size, lines = d.fit(s.get("big", ""), DISPLAY, W - 520, 120, 3)
            y = 330
            for li, line in enumerate(lines):
                d.text(line, 380, y + li * size * 1.12, size, PAPER, DISPLAY, a=eout(lin(u, .3 + li * .3, .6 + li * .3)))
            d.text(s.get("small", ""), 380, y + len(lines) * size * 1.12 + 30, 40, GREY, SANS, True, a=eout(lin(u, 1, 1.4)))
        elif k == "question":
            rnd = random.Random(5)
            for _ in range(70):
                x, y, ph = rnd.uniform(60, W - 60), rnd.uniform(60, H - 260), rnd.random() * 6
                d.circle(x, y, 5, RED, 0.12 + 0.6 * max(0, math.sin(T * 1.5 + ph)) ** 8)
            size, lines = d.fit(s.get("big", ""), DISPLAY, W - 300, 120, 3)
            y = 300 + size * 0.8
            for li, line in enumerate(lines):
                d.text(line, W / 2, y + li * size * 1.12, size, PAPER if li < len(lines) - 1 else RED, DISPLAY, align="c", a=eout(lin(u, .2 + li * .3, .5 + li * .3)))
            sw = self.scene_words(i)
            last = sw[-1]["start"] if sw else t0 + dur * .7
            a = eout(lin(T, last - .2, last + .3))
            d.rect(W / 2 - 260, y + len(lines) * size * 1.12 + 10, 520, 100, PAPER, a, 50)
            d.text("COMMENTS  \u2193", W / 2, y + len(lines) * size * 1.12 + 80, 56, INK, DISPLAY, align="c", a=a)
        return k

    # ---------------------------------------------------------------- overlay layers
    def captions(self, d, T):
        W, H = self.W, self.H
        for c, (s, e) in zip(self.cues, self.ctimes):
            if s - 0.05 <= T < e:
                lines = wtc.split_lines(c, 38, 2, "en")
                sz, lh = 44, 58
                widths = [d.tw(wtc.join_words(l, "en"), SANS, sz, True) for l in lines]
                bw, bh = max(widths) + 60, lh * len(lines) + 30
                y0 = H - 70 - bh
                d.rect(W / 2 - bw / 2, y0, bw, bh, INK, 0.82, 12)
                for li, l in enumerate(lines):
                    x = W / 2 - widths[li] / 2; y = y0 + 15 + lh * (li + 1) - 14
                    for w in l:
                        spoken = T >= w["start"]
                        col = RED if (spoken and norm(w["word"]) in self.emph) else (WHITE if spoken else (0.62, 0.62, 0.62))
                        d.text(w["word"], x, y, sz, col, SANS, True)
                        x += d.tw(w["word"] + " ", SANS, sz, True)
                return

    def frame(self, ctx, T):
        d = D(ctx, self.W, self.H)
        i = max(j for j in range(len(self.ep["scenes"])) if self.bounds[j] <= T + 1e-6)
        p = max([0.0] + [0.035 * (1 - lin(T, x, x + 0.35)) for x in self.punches if x <= T])
        ctx.save()
        if p: d.zoom(1 + p)
        self.draw_scene(d, i, T)
        ctx.restore()
        ctx.save(); ctx.scale(2, 2); ctx.set_source_surface(self.grain, 0, 0); ctx.paint(); ctx.restore()
        self.captions(d, T)
        for b in self.bounds[1:-1]:          # red wipe across each scene change
            if abs(T - b) < 0.24:
                x = -self.W * 0.25 + self.W * 1.5 * einout((T - b + 0.24) / 0.48)
                c = ctx; c.save(); c.set_source_rgb(*RED)
                c.move_to(x - 700, 0); c.line_to(x + 250, 0); c.line_to(x + 50, self.H); c.line_to(x - 900, self.H); c.close_path(); c.fill()
                c.set_source_rgb(*INK); c.move_to(x + 250, 0); c.line_to(x + 300, 0); c.line_to(x + 100, self.H); c.line_to(x + 50, self.H); c.close_path(); c.fill()
                c.restore()
        ctx.set_source_rgba(*RED, 0.9); ctx.rectangle(0, self.H - 6, self.W * T / self.dur, 6); ctx.fill()

    def still(self, T, path):
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, self.W, self.H)
        self.frame(cairo.Context(surf), T); surf.write_to_png(str(path))

    def render(self, voice_wav, out_mp4):
        n = int(math.ceil(self.dur * self.FPS))
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{self.W}x{self.H}",
               "-r", str(self.FPS), "-i", "-", "-i", str(voice_wav),
               "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
               "-movflags", "+faststart", str(out_mp4)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.W, self.H); ctx = cairo.Context(surf)
        for f in range(n):
            ctx.set_operator(cairo.OPERATOR_SOURCE); ctx.set_source_rgb(0, 0, 0); ctx.paint(); ctx.set_operator(cairo.OPERATOR_OVER)
            self.frame(ctx, f / self.FPS)
            surf.flush(); p.stdin.write(bytes(surf.get_data()))
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the video")


def thumbnail(episode, path):
    W, H = 1280, 720
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); ctx = cairo.Context(surf); d = D(ctx, W, H)
    d.bg(INK)
    th = episode.get("thumbnail", {})
    for r in (300, 230, 160, 90):                       # radar rings motif, right side
        d.circle(1010, 330, r, RED, 0.18 + (300 - r) / 500, 10)
    d.circle(1010, 330, 34, RED)
    if th.get("small"):
        d.circle(70, 66, 10, RED); d.text(th["small"].upper(), 92, 78, 32, PAPER, MONO, True)
    hs, hl = d.fit(th.get("highlight", "").upper(), DISPLAY, 1000, 96, 1, min_size=50)
    top_max = 230
    while True:  # shrink the top text until top + red band fit above the bottom margin
        size, lines = d.fit(th.get("top", "").upper(), DISPLAY, 760, top_max, 2, min_size=70)
        if 120 + (len(lines) - 0.15) * size + 34 + hs * 1.25 <= 680 or size <= 70: break
        top_max = int(size * 0.92)
    y = 120 + size * 0.85
    for line in lines:
        d.text(line, 56, y, size, PAPER, DISPLAY); y += size * 1.0
    band_y = y - size + 34                       # just under the last headline line
    hw = d.tw(hl[0], DISPLAY, hs)
    d.rect(56, band_y, hw + 44, hs * 1.25, RED)
    d.text(hl[0], 78, band_y + hs * 1.02, hs, WHITE, DISPLAY)
    surf.write_to_png(str(path))
