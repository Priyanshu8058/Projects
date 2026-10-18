"""Hop Hop - a Doodle Jump style game (pygame).

Menu:     Left/Right (or A/D) choose a skin, Space/Enter/click to play
Playing:  Left/Right or A/D = move     Space / Up / W / mouse click = shoot
          P or Esc = pause    M = music on/off    S = sound effects on/off
          N = next music track    F11 = fullscreen    Q = quit
Run:      python game.py            (needs sprite_sheet.png next to this file)
Self-test: python game.py --selftest   (headless autopilot, prints stats)
"""
import json
import math
import os
import random
import sys
from array import array

import pygame

W, H, FPS = 480, 800, 60
HERE = os.path.dirname(os.path.abspath(__file__))

CELL, BASE = 240, 0.4                  # sheet cell size (px) and base sprite scale
GRAVITY, JUMP, SPRING, TRAMP = 0.45, -14.5, -25.0, -20.0
MOVE_SPEED = 6.5
SCROLL_LINE = H * 0.42                 # player never rises above this screen y
BW, BH = round(103 * BASE * 2), 17     # platform collision bar size
MAX_LIVES, SHOT_CD, BULLET_SPEED = 3, 14, 11.0

INK = (43, 43, 43)
NAMES = [
    ["idle", "jump", "fall", "hat", "jetpack", "star"],
    ["plat", "plat_move", "plat_break", "plat_broken", "cloud", "spring"],
    ["tramp", "blob", "ufo", "spiky", "blackhole", "coin"],
    ["bat1", "bat2", "bullet", "magnet", "heart", None],
    ["s1_idle", "s1_jump", "s1_fall", "s2_idle", "s2_jump", "s2_fall"],
    ["s3_idle", "s3_jump", "s3_fall", "s4_idle", "s4_jump", "s4_fall"],
]
EXTRA = {"hat": .6, "star": .55, "coin": .6, "jetpack": .6, "blob": .9, "ufo": .9, "spiky": .75,
         "blackhole": .8, "tramp": .8, "spring": .9, "bat1": .85, "bat2": .85, "bullet": .5,
         "magnet": .55, "heart": .55}
KIND_SPRITE = {"normal": "plat", "move": "plat_move", "break": "plat_break", "cloud": "cloud"}
ENEMY_COL = {"blob": [(181, 123, 255), (140, 90, 220)], "ufo": [(154, 164, 178), (191, 243, 255)],
             "spiky": [(255, 138, 61), (255, 200, 90)], "bat": [(107, 74, 160), (138, 99, 201)],
             "blackhole": [(122, 92, 255), (200, 184, 255)]}
SKY = [(0, (251, 247, 232)), (800, (255, 225, 196)), (1800, (176, 160, 222)),
       (3200, (38, 42, 88)), (5200, (12, 14, 36))]
ZONES = [(800, "Sunset"), (1800, "Twilight"), (3200, "Night Sky"), (5200, "Deep Space")]
POWER_ICON = {"fly_hat": "hat", "fly_jet": "jetpack", "shield": "star", "magnet": "magnet"}


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


def sky_color(score):
    if score <= SKY[0][0]:
        return SKY[0][1]
    for (s0, c0), (s1, c1) in zip(SKY, SKY[1:]):
        if score < s1:
            return mix(c0, c1, (score - s0) / (s1 - s0))
    return SKY[-1][1]


def night_factor(score):
    return max(0.0, min(1.0, (score - 1900) / 1500))


def luminance(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def rescale(img, f):
    return pygame.transform.smoothscale(
        img, (max(1, round(img.get_width() * f)), max(1, round(img.get_height() * f))))


def load_sprites():
    path = os.path.join(HERE, "sprite_sheet.png")
    if not os.path.exists(path):
        sys.exit("sprite_sheet.png not found next to game.py")
    sheet = pygame.image.load(path).convert_alpha()
    spr, raw = {}, {}
    for r, row in enumerate(NAMES):
        for c, name in enumerate(row):
            if name is None:
                continue
            cell = sheet.subsurface(pygame.Rect(c * CELL, r * CELL, CELL, CELL))
            raw[name] = cell.subsurface(cell.get_bounding_rect()).copy()
            spr[name] = rescale(raw[name], BASE * EXTRA.get(name, 1))
    spr["jetpack_worn"] = rescale(raw["jetpack"], BASE * 1.15)
    spr["cloud_raw"] = raw["cloud"]      # background clouds are scaled down from the full-size art
    return spr


def skin_images(spr):
    skins = [{p: spr[p] for p in ("idle", "jump", "fall")}]
    for i in range(1, 5):
        skins.append({p: spr[f"s{i}_{p}"] for p in ("idle", "jump", "fall")})
    return skins


# ---------------------------------------------------------------- settings
SET_PATH = os.path.join(HERE, "settings.json")


def load_settings():
    d = {"hi": 0, "skin": 0, "music": True, "sfx": True}
    try:
        with open(SET_PATH) as f:
            saved = json.load(f)
        d.update(saved)
        if saved.get("muted") and "music" not in saved:      # settings file from an older version
            d["music"] = d["sfx"] = False
    except Exception:
        pass
    return d


def save_settings(d):
    try:
        with open(SET_PATH, "w") as f:
            json.dump(d, f)
    except Exception:
        pass


# ---------------------------------------------------------------- audio
RATE = 22050
PENTA = [0, 2, 4, 7, 9]


def pent(i):
    """i-th note of a major pentatonic scale, as a semitone offset."""
    return PENTA[i % 5] + 12 * (i // 5)


def freq_of(semi, base=261.63):
    return base * 2 ** (semi / 12)


def to_sound(samples, vol):
    buf = array("h", (int(max(-1.0, min(1.0, v * vol)) * 32767) for v in samples))
    return pygame.mixer.Sound(buffer=buf.tobytes())


def tone(f0, f1, ms, attack=0.008, decay=3.0, harm=0.25, noise=0.0, rng=random):
    """A soft glide from f0 to f1 with a smooth attack (no clicks) and exponential decay."""
    n = int(RATE * ms / 1000)
    a = max(1, int(RATE * attack))
    out, ph, lp = [], 0.0, 0.0
    for i in range(n):
        t = i / n
        ph += 2 * math.pi * (f0 + (f1 - f0) * t) / RATE
        v = math.sin(ph) + harm * math.sin(2 * ph)
        if noise:
            lp += (rng.uniform(-1, 1) - lp) * 0.25
            v = v * (1 - noise) + lp * noise * 2.2
        out.append(v * min(1.0, i / a) * math.exp(-t * decay))
    return out


def build_sfx():
    """Several variants per effect so repeated actions never sound identical."""
    rng = random.Random(3)
    snd = {}
    # jump: a pentatonic scale - the game walks up and down it, so bouncing sounds like a melody
    snd["jump"] = [to_sound(tone(freq_of(pent(i), 330) * .98, freq_of(pent(i), 330) * 1.04, 130,
                                 .010, 4.5, .3), .11) for i in range(10)]
    snd["coin"] = [to_sound(tone(f, f, 190, .004, 4.5, .5), .11)
                   for f in (freq_of(pent(5 + i), 349) for i in range(7))]
    snd["spring"] = [to_sound(tone(240 + 25 * k, 880 + 90 * k, 260, .01, 2.2, .2), .12) for k in range(3)]
    snd["break"] = [to_sound(tone(190 - 12 * k, 70, 150 + 35 * k, .004, 3.0, 0, .8, rng), .17) for k in range(3)]
    snd["stomp"] = [to_sound(tone(540 + 70 * k, 170, 150, .005, 4.5, .2), .15) for k in range(3)]
    snd["shoot"] = [to_sound(tone(1150 - 90 * k, 620 - 40 * k, 70, .004, 5, .1), .06) for k in range(3)]
    snd["pick"] = [to_sound(sum((tone(f, f, 80, .004, 3.0, .4) for f in
                                 (freq_of(pent(a + s), 440) for s in (0, 2, 4))), []), .12) for a in (0, 1, 2)]
    snd["heart"] = [to_sound(tone(freq_of(pent(5), 440), freq_of(pent(5), 440), 120, .005, 3, .4) +
                             tone(freq_of(pent(8), 440), freq_of(pent(8), 440), 260, .005, 3, .4), .13)]
    snd["hurt"] = [to_sound(tone(300 - 30 * k, 90, 260, .005, 2.0, .2, .4, rng), .17) for k in range(2)]
    snd["die"] = [to_sound(tone(480 - 50 * k, 70, 650 + 60 * k, .01, 1.6, .3), .15) for k in range(2)]
    return snd


_wave_cache = {}


def note_wave(freq, dur, kind):
    key = (round(freq, 1), round(dur, 3), kind)
    w = _wave_cache.get(key)
    if w is None:
        n = int(RATE * dur)
        w = []
        for i in range(n):
            t = i / n
            x = 2 * math.pi * freq * i / RATE
            if kind == "pluck":
                v = (math.sin(x) + .3 * math.sin(2 * x) + .1 * math.sin(3 * x)) * min(1.0, i / 60) * math.exp(-t * 4.2)
            elif kind == "bell":
                v = (math.sin(x) + .45 * math.sin(2.76 * x) * math.exp(-t * 3) +
                     .2 * math.sin(5.4 * x) * math.exp(-t * 6)) * min(1.0, i / 40) * math.exp(-t * 3.2)
            else:   # soft pad
                v = (math.sin(x) + .18 * math.sin(2 * x)) * min(1.0, i / (RATE * .06)) * math.exp(-t * 2.5)
            w.append(v)
        _wave_cache[key] = w
    return w


TRACKS = [
    {"name": "Paper Day", "step": .19, "kind": "pluck", "pattern": [0, 1, 2, 3, 2, 1, 0, 1],
     "chords": [(0, (0, 4, 7)), (-3, (0, 3, 7)), (-7, (0, 4, 7)), (-5, (0, 4, 7))]},
    {"name": "Sunset Drive", "step": .22, "kind": "pluck", "pattern": [0, 2, 1, 3, 2, 1, 3, 2], "amp": .9,
     "chords": [(-3, (0, 3, 7)), (-7, (0, 4, 7)), (0, (0, 4, 7)), (-5, (0, 4, 7))]},
    {"name": "Twilight", "step": .27, "kind": "bell", "pattern": [0, 2, 3, 2, 1, 2, 3, 1], "rest": .15,
     "chords": [(2, (0, 3, 7)), (-2, (0, 4, 7)), (-7, (0, 4, 7)), (0, (0, 4, 7))]},
    {"name": "Night Sky", "step": .32, "kind": "bell", "pattern": [0, 3, 1, 2, 3, 1, 2, 0], "rest": .3,
     "chords": [(4, (0, 3, 7)), (0, (0, 4, 7)), (-5, (0, 4, 7)), (2, (0, 4, 7))]},
    {"name": "Deep Space", "step": .42, "kind": "soft", "pattern": [0, 2, 4, 1, 3, 2, 0, 3], "rest": .35,
     "amp": .8, "chords": [(0, (0, 4, 7, 11)), (-4, (0, 4, 7, 11)), (-7, (0, 4, 7, 11)), (-2, (0, 3, 7, 10))]},
]


def build_track(p, seed):
    """An arpeggiated loop: the 4-chord progression is played twice (second time reversed/lifted)."""
    rng = random.Random(seed)
    step = int(RATE * p["step"])
    total = step * 8 * len(p["chords"]) * 2
    tail = step * 3
    buf = [0.0] * (total + tail)
    ring, amp, pos = p["step"] * 2.6, p.get("amp", 1.0), 0
    for rep in range(2):
        pat = p["pattern"] if rep == 0 else p["pattern"][::-1]
        for root, tones in p["chords"]:
            notes = list(tones) + [tones[0] + 12]
            for k in range(8):
                if rng.random() < p.get("rest", 0):
                    continue
                semi = root + notes[pat[k] % len(notes)] + (12 if rep == 1 and k % 4 == 3 else 0)
                w = note_wave(freq_of(semi), ring, p["kind"])
                off = pos + k * step
                buf[off:off + len(w)] = [a + b * amp for a, b in zip(buf[off:off + len(w)], w)]
            bw = note_wave(freq_of(root - 12), p["step"] * 8, "soft")
            buf[pos:pos + len(bw)] = [a + b * .55 for a, b in zip(buf[pos:pos + len(bw)], bw)]
            pos += step * 8
    for i in range(tail):                      # wrap the tail so the loop is seamless
        buf[i] += buf[total + i]
    buf = buf[:total]
    peak = max(abs(v) for v in buf) or 1.0
    return to_sound(buf, 0.5 / peak)


class Audio:
    def __init__(self, music_on=True, sfx_on=True):
        self.ok, self.music_on, self.sfx_on = False, music_on, sfx_on
        self.snd, self.ch, self.tracks = {}, None, []
        self.track, self.jump_i, self.coin_i, self.last_coin = 0, 4, 0, -9999
        try:
            self.snd = build_sfx()
            self.tracks = [build_track(p, i) for i, p in enumerate(TRACKS)]
            pygame.mixer.set_reserved(1)
            self.ch = pygame.mixer.Channel(0)
            self.ok = True
        except Exception:
            pass

    @property
    def track_name(self):
        return TRACKS[self.track % len(TRACKS)]["name"]

    def play(self, name):
        if not self.ok or not self.sfx_on:
            return
        if name == "jump":
            self.jump_i = max(0, min(9, self.jump_i + random.choice((-2, -1, 1, 2))))
            snd = self.snd["jump"][self.jump_i]
        elif name == "coin":
            now = pygame.time.get_ticks()
            self.coin_i = min(self.coin_i + 1, 6) if now - self.last_coin < 900 else 0
            self.last_coin = now
            snd = self.snd["coin"][self.coin_i]
        else:
            variants = self.snd.get(name)
            if not variants:
                return
            snd = random.choice(variants)
        snd.play()

    def set_track(self, i, fade=800):
        if not self.ok:
            return
        i %= len(self.tracks)
        if i == self.track and self.ch.get_busy():
            return
        self.track = i
        self.ch.play(self.tracks[i], loops=-1, fade_ms=fade)
        self.apply()

    def next_track(self):
        self.set_track(self.track + 1, 400)

    def apply(self):
        if self.ok:
            self.ch.set_volume(0.2 if self.music_on else 0.0)

    def toggle_music(self):
        self.music_on = not self.music_on
        self.apply()

    def toggle_sfx(self):
        self.sfx_on = not self.sfx_on
        self.play("pick")            # a short blip confirms they are back on


# ---------------------------------------------------------------- world objects
class Player:
    w, h = 34, 48

    def __init__(self, x, y):
        self.x, self.y, self.vx, self.vy = x, y, 0.0, JUMP   # (x, y) = midbottom

    @property
    def rect(self):
        return pygame.Rect(round(self.x - self.w / 2), round(self.y - self.h), self.w, self.h)


class Platform:
    def __init__(self, kind, cx, top, spr):
        self.kind, self.spr = kind, spr
        w = round(spr["cloud"].get_width() * 0.9) if kind == "cloud" else BW
        self.rect = pygame.Rect(0, 0, w, BH)
        self.rect.midtop = (cx, top)
        self.x, self.y = float(self.rect.x), float(self.rect.y)
        self.vx = random.choice((-1, 1)) * random.uniform(1.2, 2.4) if kind == "move" else 0
        self.vy, self.broken, self.fade, self.dead = 0.0, False, None, False

    def update(self):
        if self.broken:
            self.vy += 0.5
            self.y += self.vy
        elif self.kind == "move":
            self.x += self.vx
            if self.x < 0 or self.x + self.rect.w > W:
                self.vx = -self.vx
                self.x = max(0, min(W - self.rect.w, self.x))
        if self.fade is not None:
            self.fade -= 1
            if self.fade <= 0:
                self.dead = True
        self.rect.topleft = (round(self.x), round(self.y))

    def draw(self, surf):
        img = self.spr["plat_broken" if self.broken else KIND_SPRITE[self.kind]]
        if self.fade is not None:
            img = img.copy()
            img.set_alpha(int(255 * max(0, self.fade) / 18))
        surf.blit(img, img.get_rect(midbottom=self.rect.midbottom))


class Item:
    def __init__(self, kind, plat, offx, spr):
        self.kind, self.plat, self.offx, self.img = kind, plat, offx, spr[kind]
        self.t, self.pop, self.free = random.random() * 6, 0, False
        self.fx = self.fy = 0.0
        self.rect = self.img.get_rect()
        self.update(None, False)

    def update(self, target, magnet):
        self.t += 0.08
        if self.pop:
            self.pop -= 1
        if self.kind == "coin" and magnet and not self.free and target:
            if abs(self.rect.centerx - target[0]) < 240 and abs(self.rect.centery - target[1]) < 240:
                self.free, self.fx, self.fy = True, float(self.rect.centerx), float(self.rect.centery)
        if self.free and target:
            dx, dy = target[0] - self.fx, target[1] - self.fy
            d = math.hypot(dx, dy) or 1.0
            self.fx += dx / d * 11
            self.fy += dy / d * 11
            self.rect.center = (round(self.fx), round(self.fy))
            return
        r = self.plat.rect
        cx = r.centerx + self.offx
        if self.kind in ("spring", "tramp"):
            self.rect.midbottom = (cx, r.top + 3)
        elif self.kind == "coin":
            self.rect.midbottom = (cx, r.top - 18 + math.sin(self.t) * 4)
        else:
            self.rect.midbottom = (cx, r.top - 8 + math.sin(self.t) * 3)

    def draw(self, surf):
        img = self.img
        if self.pop:
            img = pygame.transform.scale(img, (img.get_width(), int(img.get_height() * 0.65)))
        surf.blit(img, img.get_rect(midbottom=self.rect.midbottom))


class Enemy:
    def __init__(self, kind, cx, cy, spr):
        self.kind = kind
        self.imgs = [spr["bat1"], spr["bat2"]] if kind == "bat" else [spr[kind]]
        self.x, self.y, self.by = float(cx), float(cy), float(cy)
        speed = {"blob": 1.4, "ufo": 1.0, "bat": 2.2}.get(kind, 0)
        self.vx = random.choice((-1, 1)) * speed
        self.t, self.n, self.dying, self.vy, self.ang = random.random() * 6, 0, False, 0.0, 0
        w, h = self.imgs[0].get_size()
        self.hw, self.hh = int(w * .62), int(h * .62)
        self.oy = -int(h * .1) if kind == "ufo" else 0

    @property
    def rect(self):
        r = pygame.Rect(0, 0, self.hw, self.hh)
        r.center = (self.x, self.y + self.oy)
        return r

    def kill(self):
        self.dying, self.vy = True, -6.0

    def update(self):
        self.n += 1
        if self.dying:
            self.vy += 0.6
            self.y += self.vy
            self.ang += 9
            return
        self.t += 0.05
        self.ang += 2
        if self.kind in ("blob", "ufo", "bat"):
            self.x += self.vx
            if self.x < 40 or self.x > W - 40:
                self.vx = -self.vx
        amp = {"blob": 4, "ufo": 12, "bat": 30}.get(self.kind, 0)
        rate = {"ufo": 2, "bat": 2.5}.get(self.kind, 3)
        self.y = self.by + math.sin(self.t * rate) * amp

    def draw(self, surf):
        img = self.imgs[(self.n // 6) % len(self.imgs)]
        if self.dying:
            img = pygame.transform.rotate(img, self.ang)
        elif self.kind == "blackhole":
            img = pygame.transform.rotozoom(img, self.ang * 3, 1)
        surf.blit(img, img.get_rect(center=(round(self.x), round(self.y))))


class Bullet:
    def __init__(self, x, y, vx, vy):
        self.x, self.y, self.vx, self.vy, self.life = x, y, vx, vy, 80

    @property
    def rect(self):
        return pygame.Rect(round(self.x) - 7, round(self.y) - 7, 14, 14)

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.life -= 1


class Particles:
    CAP = 500

    def __init__(self):
        self.p = []

    def add(self, x, y, vx, vy, life, color, size, grav=0.0):
        if len(self.p) < self.CAP:
            self.p.append([x, y, vx, vy, life, life, color, size, grav])

    def burst(self, x, y, n, colors, speed=3.0, life=(14, 30), size=(2, 5), grav=0.12):
        for _ in range(n):
            a, sp = random.uniform(0, math.tau), random.uniform(0.3, 1.0) * speed
            self.add(x, y, math.cos(a) * sp, math.sin(a) * sp, random.randint(*life),
                     random.choice(colors), random.uniform(*size), grav)

    def shift(self, dy):
        for q in self.p:
            q[1] += dy

    def update(self):
        for q in self.p:
            q[0] += q[2]
            q[1] += q[3]
            q[3] += q[8]
            q[4] -= 1
        self.p = [q for q in self.p if q[4] > 0]

    def draw(self, surf):
        for x, y, _, _, life, mx, color, size, _ in self.p:
            r = max(1, int(size * life / mx))
            pygame.draw.circle(surf, color, (int(x), int(y)), r)


# ---------------------------------------------------------------- the game
class Game:
    def __init__(self, screen, spr, audio, settings, auto=False):
        self.screen, self.spr, self.audio, self.set, self.auto = screen, spr, audio, settings, auto
        self.canvas = pygame.Surface((W, H)).convert()
        self.skins = skin_images(spr)
        self.thumbs = [{k: rescale(v, 0.62) for k, v in sk.items()} for sk in self.skins]
        self.skin = max(0, min(len(self.skins) - 1, int(settings.get("skin", 0))))
        names = "comicsansms,chalkboardse,markerfelt,trebuchetms,arial"
        self.fonts = {}
        for size in (20, 22, 28, 36, 52, 84):
            self.fonts[size] = pygame.font.SysFont(names, size, bold=True)
        self.text_cache = {}
        self.aura = pygame.Surface((112, 112), pygame.SRCALPHA)
        pygame.draw.circle(self.aura, (255, 214, 64, 60), (56, 56), 53)
        pygame.draw.circle(self.aura, (255, 190, 30, 210), (56, 56), 53, 3)
        self.icons = {k: rescale(spr[v], 22 / spr[v].get_height()) for k, v in POWER_ICON.items()}
        self.cloud_imgs = [rescale(spr["cloud_raw"], f) for f in (0.5, 0.7, 0.95)]
        self.clouds = [[random.uniform(0, W), random.uniform(0, H), random.randrange(3),
                        random.uniform(0.15, 0.45)] for _ in range(7)]
        self.stars = [[random.uniform(0, W), random.uniform(0, H), random.choice((1, 1, 2, 2, 3)),
                       random.uniform(0, 6)] for _ in range(80)]
        self.state, self.t, self.paused, self.shake = "menu", 0, False, 0
        self.pending_score = 0
        self.reset()

    # ---------- setup ----------
    def reset(self):
        self.platforms, self.items, self.enemies, self.bullets, self.popups = [], [], [], [], []
        self.particles = Particles()
        self.score, self.bonus, self.scroll = 0.0, 0, 0.0
        self.fly_t, self.fly_v, self.fly_kind = 0, 0.0, ""
        self.shield, self.magnet, self.inv, self.shot_cd = 0, 0, 0, 0
        self.lives, self.combo, self.combo_t, self.max_combo = 1, 0, 0, 0
        self.coins, self.kills, self.squash, self.zone = 0, 0, 0.0, 0
        self.toast, self.toast_t = "", 0
        self.dead = self.over = self.new_best = False
        self.frame, self.shake = 0, 0
        start_top = H - 70
        self.p = Player(W / 2, start_top)
        self.platforms.append(Platform("normal", W // 2, start_top, self.spr))
        self.top_y = float(start_top)
        while self.top_y > -80:
            self.spawn_row()

    def start(self):
        self.reset()
        self.state, self.paused = "play", False
        self.audio.set_track(0)

    @property
    def total(self):
        return int(self.score) + self.bonus

    def play(self, name):
        self.audio.play(name)

    # ---------- world generation ----------
    def spawn_row(self):
        lvl = min(1.0, self.score / 1500)
        gap = random.uniform(60, 75 + 110 * lvl)
        old = self.top_y
        self.top_y -= gap
        r = random.random()
        kind = "normal"
        if r < 0.10 + 0.18 * lvl:
            kind = "move"
        elif r < 0.18 + 0.28 * lvl:
            kind = "cloud"
        cx = random.randint(BW // 2 + 6, W - BW // 2 - 6)
        pl = Platform(kind, cx, self.top_y, self.spr)
        self.platforms.append(pl)
        if random.random() < 0.12 + 0.2 * lvl:          # decoy breakable platform
            for _ in range(6):
                bx = random.randint(BW // 2 + 6, W - BW // 2 - 6)
                if abs(bx - cx) > BW + 10:
                    self.platforms.append(Platform("break", bx, self.top_y + random.randint(-40, 40), self.spr))
                    break
        if kind in ("normal", "move"):
            x, off = random.random(), random.randint(-18, 18)
            for kname, p in (("spring", .07), ("tramp", .10), ("hat", .125), ("jetpack", .145),
                             ("star", .16), ("magnet", .175), ("heart", .187)):
                if x < p:
                    self.items.append(Item(kname, pl, off, self.spr))
                    break
        if kind != "cloud" and random.random() < 0.15:
            self.items.append(Item("coin", pl, random.randint(-25, 25), self.spr))
        chance = min(0.22, 0.03 + self.score / 10000)
        if gap >= 110 and self.score > 200 and random.random() < chance:
            kinds = ["blob"] + (["bat"] if self.score > 700 else []) + (["ufo"] if self.score > 500 else []) \
                    + (["spiky"] if self.score > 900 else []) + (["blackhole"] if self.score > 1400 else [])
            self.enemies.append(Enemy(random.choice(kinds), random.randint(50, W - 50),
                                      (old + self.top_y) / 2, self.spr))

    def shift(self, dy):
        for pl in self.platforms:
            pl.y += dy
        for e in self.enemies:
            e.y += dy
            e.by += dy
        for it in self.items:
            it.fy += dy
        for b in self.bullets:
            b.y += dy
        for pop in self.popups:
            pop[1] += dy
        self.particles.shift(dy)
        self.top_y += dy
        self.scroll += dy
        for c in self.clouds:
            c[1] += dy * 0.35
            if c[1] > H + 80:
                c[0], c[1], c[2] = random.uniform(0, W), -80, random.randrange(3)
        for st in self.stars:
            st[1] += dy * 0.12
            if st[1] > H:
                st[0], st[1] = random.uniform(0, W), 0

    # ---------- feedback helpers ----------
    def popup(self, x, y, text, color=(255, 255, 255)):
        self.popups.append([x, y, text, 50, color])

    def award(self, base, x, y):
        self.combo = self.combo + 1 if self.combo_t > 0 else 1
        self.combo_t = 120
        self.max_combo = max(self.max_combo, self.combo)
        pts = base * self.combo
        self.bonus += pts
        self.popup(x, y, f"+{pts}" + (f" x{self.combo}" if self.combo > 1 else ""),
                   (255, 214, 64) if self.combo > 1 else (255, 255, 255))

    def enemy_poof(self, e):
        self.particles.burst(e.x, e.y, 16, ENEMY_COL.get(e.kind, [(255, 255, 255)]), speed=4.5, size=(2, 6))
        self.kills += 1

    # ---------- input ----------
    def axis(self):
        if self.auto:
            return self.ai_axis()
        k = pygame.key.get_pressed()
        return (k[pygame.K_RIGHT] or k[pygame.K_d]) - (k[pygame.K_LEFT] or k[pygame.K_a])

    def wants_shoot(self):
        if self.auto:
            p = self.p
            return any(not e.dying and e.kind != "blackhole" and e.y < p.y - 40 and p.y - e.y < 380
                       and abs(e.x - p.x) < 38 for e in self.enemies)
        k = pygame.key.get_pressed()
        return k[pygame.K_SPACE] or k[pygame.K_UP] or k[pygame.K_w]

    def shoot(self, aim=None):
        if self.dead or self.shot_cd > 0 or self.state != "play" or self.paused:
            return
        cx, cy = self.p.x, self.p.y - self.p.h * 0.8
        vx, vy = 0.0, -BULLET_SPEED
        if aim:
            dx, dy = aim[0] - cx, aim[1] - cy
            if dy < -30:
                n = math.hypot(dx, dy)
                vx, vy = dx / n * BULLET_SPEED, dy / n * BULLET_SPEED
        self.bullets.append(Bullet(cx, cy, vx, vy))
        self.shot_cd = SHOT_CD
        self.play("shoot")
        self.particles.burst(cx, cy, 4, [(255, 255, 255), (255, 230, 120)], speed=2, life=(6, 12), grav=0)

    def ai_axis(self):
        p, best = self.p, None
        apex = p.y - (p.vy ** 2 / (2 * GRAVITY) if p.vy < 0 else 0)
        for pl in self.platforms:
            t = pl.rect.top
            if pl.broken or pl.fade is not None or pl.kind == "break" or t > H:
                continue
            if t < apex + 8 or (p.vy > 0 and t < p.y - 2):
                continue
            dx = pl.rect.centerx - p.x
            key = t + abs(dx) * 0.25
            if best is None or key < best[0]:
                best = (key, dx)
        return 0 if best is None else max(-1, min(1, best[1] / 30))

    def handle(self, ev):
        """Returns False when the game should quit."""
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.WINDOWFOCUSLOST and self.state == "play":
            self.paused = True
        if ev.type == pygame.KEYDOWN:
            k = ev.key
            if k == pygame.K_q:
                return False
            if k == pygame.K_m:
                self.audio.toggle_music()
                self.set["music"] = self.audio.music_on
                save_settings(self.set)
            if k == pygame.K_s:
                self.audio.toggle_sfx()
                self.set["sfx"] = self.audio.sfx_on
                save_settings(self.set)
            if k == pygame.K_n:
                self.audio.next_track()
            if k == pygame.K_F11:
                pygame.display.toggle_fullscreen()
            if self.state == "menu":
                if k in (pygame.K_LEFT, pygame.K_a):
                    self.pick_skin(-1)
                elif k in (pygame.K_RIGHT, pygame.K_d):
                    self.pick_skin(1)
                elif k in (pygame.K_SPACE, pygame.K_RETURN):
                    self.start()
                elif k == pygame.K_ESCAPE:
                    return False
            elif self.state == "play":
                if k in (pygame.K_p, pygame.K_ESCAPE):
                    self.paused = not self.paused
            elif self.state == "over":
                if k in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_r):
                    self.start()
                elif k == pygame.K_ESCAPE:
                    self.state = "menu"
                    self.reset()
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.state == "menu":
                for i in range(len(self.skins)):
                    if self.thumb_rect(i).collidepoint(ev.pos):
                        self.skin = i
                        self.set["skin"] = i
                        save_settings(self.set)
                        return True
                self.start()
            elif self.state == "over":
                self.start()
            elif self.state == "play":
                if self.paused:
                    self.paused = False
                else:
                    self.shoot(ev.pos)
        return True

    def pick_skin(self, d):
        self.skin = (self.skin + d) % len(self.skins)
        self.set["skin"] = self.skin
        save_settings(self.set)

    def thumb_rect(self, i):
        n = len(self.skins)
        return pygame.Rect(W // 2 - n * 40 + i * 80, 566, 76, 84)

    # ---------- update ----------
    def die(self):
        if self.dead:
            return
        self.dead = True
        self.p.vx = 0
        self.shake = 14
        self.play("die")
        self.particles.burst(self.p.x, self.p.y - 24, 24, [(255, 255, 255), (110, 198, 255), (255, 122, 138)],
                             speed=5, size=(2, 6))

    def hurt(self):
        if self.inv > 0:
            return
        if self.lives > 1:
            self.lives -= 1
            self.inv, self.p.vy, self.shake, self.combo = 100, JUMP * 0.8, 10, 0
            self.play("hurt")
            self.popup(self.p.x, self.p.y - 60, "-1 life", (255, 110, 130))
            self.particles.burst(self.p.x, self.p.y - 24, 14, [(255, 92, 122)], speed=4)
        else:
            self.die()

    def update(self):
        self.t += 1
        if self.state == "menu":
            for c in self.clouds:
                c[0] = (c[0] + c[3]) % (W + 200)
            return
        if self.paused:
            return
        if self.state == "over":
            self.particles.update()
            self.shake = max(0, self.shake - 1)
            return
        self.update_play()

    def update_play(self):
        self.frame += 1
        p = self.p
        for pl in self.platforms:
            pl.update()
        for e in self.enemies:
            e.update()
        target = (p.x, p.y - p.h / 2)
        for it in self.items:
            it.update(target, self.magnet > 0)
        for c in self.clouds:
            c[0] = (c[0] + c[3]) % (W + 200)
        for name in ("shot_cd", "inv", "shield", "magnet"):
            if getattr(self, name) > 0:
                setattr(self, name, getattr(self, name) - 1)
        if self.combo_t > 0:
            self.combo_t -= 1
            if self.combo_t == 0:
                self.combo = 0
        self.squash = max(0.0, self.squash - 0.12)
        self.shake = max(0, self.shake - 1)
        if self.toast_t > 0:
            self.toast_t -= 1

        if not self.dead and self.wants_shoot():
            self.shoot()

        prev_bottom = p.y
        if not self.dead:
            target_vx = self.axis() * MOVE_SPEED
            p.vx += (target_vx - p.vx) * 0.3
            p.x += p.vx
            if p.x < -p.w / 2:
                p.x = W + p.w / 2
            elif p.x > W + p.w / 2:
                p.x = -p.w / 2
        if self.fly_t > 0 and not self.dead:
            p.vy = self.fly_v
            self.fly_t -= 1
            if self.fly_kind == "jet":
                for sx in (-9, 9):
                    self.particles.add(p.x + sx, p.y + 8, random.uniform(-.6, .6), random.uniform(2, 4),
                                       random.randint(10, 18), random.choice([(255, 176, 46), (255, 243, 160)]),
                                       random.uniform(3, 5))
            if self.fly_t == 0:
                p.vy = -6
        else:
            p.vy = min(p.vy + GRAVITY, 20)
        p.y += p.vy
        if self.shield > 0 and self.frame % 6 == 0:
            a = random.uniform(0, math.tau)
            self.particles.add(p.x + math.cos(a) * 50, p.y - 24 + math.sin(a) * 50, 0, -0.4, 16,
                               (255, 214, 64), 2.5)

        if not self.dead:
            self.collide(prev_bottom)
            if p.y - p.h > H:
                self.die()

        self.update_bullets()
        self.particles.update()
        for pop in self.popups:
            pop[1] -= 0.8
            pop[3] -= 1
        self.popups = [q for q in self.popups if q[3] > 0]

        if not self.dead and p.y < SCROLL_LINE:
            dy = SCROLL_LINE - p.y
            p.y = SCROLL_LINE
            self.shift(dy)
            self.score += dy * 0.1
            if self.zone < len(ZONES) and self.score >= ZONES[self.zone][0]:
                self.toast, self.toast_t = ZONES[self.zone][1], 150
                self.zone += 1
                self.audio.set_track(self.zone)
        while self.top_y > -60:
            self.spawn_row()

        self.platforms = [pl for pl in self.platforms if pl.y < H + 30 and not pl.dead]
        alive = set(map(id, self.platforms))
        self.items = [i for i in self.items if i.kind != "gone" and i.rect.top < H + 60
                      and (i.free or id(i.plat) in alive)]
        self.enemies = [e for e in self.enemies if e.y < H + 150]

        if self.dead and p.y > H + 200:
            self.state = "over"
            self.new_best = self.total > self.set["hi"]
            if self.new_best:
                self.set["hi"] = self.total
                save_settings(self.set)

    def update_bullets(self):
        for b in self.bullets:
            b.update()
            br = b.rect
            for e in self.enemies:
                if e.dying or not br.colliderect(e.rect):
                    continue
                b.life = 0
                if e.kind == "blackhole":
                    self.particles.burst(b.x, b.y, 5, [(200, 184, 255)], speed=2)
                else:
                    e.kill()
                    self.enemy_poof(e)
                    self.award(15, e.x, e.y)
                    self.play("stomp")
                break
        self.bullets = [b for b in self.bullets if b.life > 0 and -20 < b.y < H and -20 < b.x < W + 20]

    def collide(self, prev_bottom):
        p = self.p
        rect = p.rect
        flying = self.fly_t > 0
        invincible = flying or self.shield > 0
        handled = False
        for it in self.items:
            if not rect.colliderect(it.rect):
                continue
            cx, cy = it.rect.center
            if it.kind in ("spring", "tramp"):
                if p.vy > 0 and prev_bottom <= it.rect.top + 14 and not flying:
                    p.vy = SPRING if it.kind == "spring" else TRAMP
                    p.y = it.rect.top
                    it.pop, handled, self.squash = 12, True, 1.0
                    self.shake = max(self.shake, 4)
                    self.play("spring")
                    self.particles.burst(p.x, p.y, 10, [(255, 255, 255), (255, 210, 63)], speed=3)
                continue
            if it.kind == "hat":
                self.fly_t, self.fly_v, self.fly_kind = 130, -8.5, "hat"
                self.popup(cx, cy, "Propeller!")
            elif it.kind == "jetpack":
                self.fly_t, self.fly_v, self.fly_kind = 150, -13.0, "jet"
                self.popup(cx, cy, "Jetpack!")
            elif it.kind == "star":
                self.shield = 420
                self.bonus += 50
                self.popup(cx, cy, "Shield +50", (255, 214, 64))
            elif it.kind == "magnet":
                self.magnet = 600
                self.popup(cx, cy, "Magnet!")
            elif it.kind == "heart":
                if self.lives < MAX_LIVES:
                    self.lives += 1
                    self.popup(cx, cy, "+1 life", (255, 110, 130))
                else:
                    self.bonus += 50
                    self.popup(cx, cy, "+50", (255, 110, 130))
                self.play("heart")
            else:
                self.bonus += 25
                self.coins += 1
                self.popup(cx, cy, "+25", (255, 214, 64))
            if it.kind != "coin":
                self.play("pick")
            else:
                self.play("coin")
            self.particles.burst(cx, cy, 12, [(255, 214, 64), (255, 255, 255), (255, 140, 80)], speed=3.5)
            it.kind = "gone"
        if not handled and p.vy > 0 and not flying:
            for pl in self.platforms:
                if pl.broken or pl.fade is not None:
                    continue
                r = pl.rect
                if prev_bottom <= r.top + 4 and p.y >= r.top and p.x + 12 > r.left and p.x - 12 < r.right:
                    p.y = r.top
                    if pl.kind == "break":
                        pl.broken, pl.vy = True, 0.0
                        self.play("break")
                        self.particles.burst(r.centerx, r.centery, 10, [(184, 123, 75), (140, 90, 50)],
                                             speed=3, grav=0.3)
                    else:
                        p.vy = JUMP
                        self.squash = 1.0
                        self.play("jump")
                        self.particles.burst(p.x, p.y, 6, [(255, 255, 255), (225, 218, 190)], speed=2,
                                             life=(10, 20), size=(2, 4), grav=0.02)
                        if pl.kind == "cloud":
                            pl.fade = 18
                    break
        rect = p.rect
        for e in self.enemies:
            if e.dying:
                continue
            if e.kind == "blackhole" and not invincible and self.inv == 0:
                dx, dy = e.x - p.x, e.y - (p.y - 24)
                d = math.hypot(dx, dy)
                if 0 < d < 150:
                    p.x += dx / d * 1.6
                    if self.frame % 3 == 0:
                        a = random.uniform(0, math.tau)
                        self.particles.add(e.x + math.cos(a) * 60, e.y + math.sin(a) * 60,
                                           -math.cos(a) * 2, -math.sin(a) * 2, 18, (200, 184, 255), 2.5)
            if not rect.colliderect(e.rect):
                continue
            if e.kind == "blackhole":
                if not invincible and self.inv == 0:
                    self.die()
                continue
            if invincible:
                e.kill()
                self.enemy_poof(e)
                self.award(20, e.x, e.y)
                self.play("stomp")
            elif p.vy > 0 and prev_bottom <= e.rect.centery and e.kind in ("blob", "ufo", "bat"):
                e.kill()
                self.enemy_poof(e)
                p.vy, self.squash = JUMP * 0.9, 1.0
                self.award(30, e.x, e.y)
                self.play("stomp")
            else:
                self.hurt()

    # ---------- drawing ----------
    def text(self, txt, size, color=(255, 255, 255), outline=INK):
        key = (txt, size, color, outline)
        img = self.text_cache.get(key)
        if img is None:
            if len(self.text_cache) > 300:
                self.text_cache.clear()
            f = self.fonts[size]
            base = f.render(txt, True, color)
            if outline:
                w, h = base.get_size()
                img = pygame.Surface((w + 6, h + 6), pygame.SRCALPHA)
                o = f.render(txt, True, outline)
                for dx in (0, 3, 6):
                    for dy in (0, 3, 6):
                        if (dx, dy) != (3, 3):
                            img.blit(o, (dx, dy))
                img.blit(base, (3, 3))
            else:
                img = base
            self.text_cache[key] = img
        return img

    def center_text(self, c, txt, size, y, color=(255, 255, 255), outline=INK):
        img = self.text(txt, size, color, outline)
        c.blit(img, img.get_rect(center=(W // 2, y)))

    def blit_wrap(self, c, img, midbottom):
        r = img.get_rect(midbottom=(round(midbottom[0]), round(midbottom[1])))
        for ox in (-W, 0, W):
            if r.right + ox > 0 and r.left + ox < W:
                c.blit(img, r.move(ox, 0))

    def draw_background(self, c, altitude):
        bg = sky_color(altitude)
        night = night_factor(altitude)
        c.fill(bg)
        if night > 0.01:
            moon = mix(bg, (245, 240, 212), night)
            pygame.draw.circle(c, moon, (W - 92, 150), 36)
            for dx, dy, r in ((-10, -8, 7), (9, 8, 5), (-4, 14, 4)):
                pygame.draw.circle(c, mix(bg, (222, 214, 180), night), (W - 92 + dx, 150 + dy), r)
            for x, y, sz, ph in self.stars:
                tw = 0.55 + 0.45 * math.sin(self.t * 0.07 + ph)
                col = mix(bg, (255, 255, 240), night * tw)
                pygame.draw.rect(c, col, (int(x), int(y), sz, sz))
        alpha = int(90 * (1 - night * 0.9))
        if alpha > 8:
            for x, y, idx, _ in self.clouds:
                img = self.cloud_imgs[idx]
                img.set_alpha(alpha)
                c.blit(img, (int(x) - 100, int(y)))
                if x > W:
                    c.blit(img, (int(x) - 100 - (W + 200), int(y)))
        grid = mix(bg, (255, 255, 255), 0.10) if luminance(bg) < 110 else mix(bg, (0, 0, 0), 0.07)
        for x in range(0, W, 32):
            pygame.draw.line(c, grid, (x, 0), (x, H))
        off = int(self.scroll) % 32
        for y in range(off - 32, H, 32):
            pygame.draw.line(c, grid, (0, y), (W, y))
        return bg

    def draw_player(self, c):
        p, sp = self.p, self.spr
        pose = "idle"
        if self.fly_t > 0 or p.vy < -3:
            pose = "jump"
        elif p.vy > 7:
            pose = "fall"
        body = self.skins[self.skin][pose]
        img = body
        if self.squash > 0.01:
            w, h = body.get_size()
            img = pygame.transform.smoothscale(body, (int(w * (1 + 0.2 * self.squash)),
                                                      int(h * (1 - 0.22 * self.squash))))
        ang = -p.vx * 1.5
        if abs(ang) > 1:
            img = pygame.transform.rotate(img, ang)
        blink = self.inv > 0 and (self.inv // 4) % 2 == 0
        if self.fly_t > 0 and self.fly_kind == "jet":
            self.blit_wrap(c, sp["jetpack_worn"], (p.x, p.y + 20 + random.randint(-2, 2)))
        if not blink:
            self.blit_wrap(c, img, (p.x, p.y))
        if self.fly_t > 0 and self.fly_kind == "hat":
            hat = sp["hat"]
            wob = 0.8 + 0.2 * abs(math.sin(self.frame * 0.9))
            hat = pygame.transform.scale(hat, (int(hat.get_width() * wob), hat.get_height()))
            self.blit_wrap(c, hat, (p.x, p.y - body.get_height() + 0.34 * body.get_height()))
        if self.shield > 0 and (self.shield > 90 or self.frame // 5 % 2):
            cy = p.y - p.h / 2
            for ox in (-W, 0, W):
                c.blit(self.aura, self.aura.get_rect(center=(round(p.x) + ox, round(cy))))

    def draw_world(self, c):
        bg = self.draw_background(c, self.score)
        if self.fly_t > 0 or self.p.vy < -18:
            streak = mix(bg, (255, 255, 255), 0.55) if luminance(bg) > 110 else mix(bg, (255, 255, 255), 0.25)
            for _ in range(9):
                x, y = random.randint(0, W), random.randint(0, H)
                pygame.draw.line(c, streak, (x, y), (x, y + random.randint(30, 80)), 2)
        for pl in self.platforms:
            pl.draw(c)
        for it in self.items:
            it.draw(c)
        for e in self.enemies:
            e.draw(c)
        for b in self.bullets:
            c.blit(self.spr["bullet"], self.spr["bullet"].get_rect(center=(round(b.x), round(b.y))))
        self.particles.draw(c)
        self.draw_player(c)
        for x, y, txt, life, color in self.popups:
            img = self.text(txt, 22, color)
            img.set_alpha(min(255, life * 12))
            c.blit(img, img.get_rect(center=(int(x), int(y))))
        return bg

    def draw_hud(self, c, bg):
        light = luminance(bg) > 120
        col = INK if light else (240, 240, 255)
        bar = pygame.Surface((W, 44), pygame.SRCALPHA)
        bar.fill((255, 255, 255, 170) if light else (10, 12, 30, 170))
        c.blit(bar, (0, 0))
        pygame.draw.line(c, col, (0, 44), (W, 44), 2)
        c.blit(self.fonts[36].render(f"{self.total}", True, col), (12, 8))
        best = self.fonts[28].render(f"Best {max(self.set['hi'], self.total)}", True, col)
        c.blit(best, best.get_rect(topright=(W - 12, 11)))
        for i in range(self.lives):
            c.blit(self.spr["heart"], (10 + i * 30, 52))
        rows = [("fly_hat" if self.fly_kind == "hat" else "fly_jet", self.fly_t / (130 if self.fly_kind == "hat" else 150)),
                ("shield", self.shield / 420), ("magnet", self.magnet / 600)]
        y = 54
        for key, frac in rows:
            if frac <= 0:
                continue
            c.blit(self.icons[key], (W - 150, y - 4))
            pygame.draw.rect(c, col, (W - 120, y + 2, 104, 10), 2, border_radius=5)
            pygame.draw.rect(c, (255, 214, 64), (W - 118, y + 4, int(100 * min(1, frac)), 6), border_radius=3)
            y += 26
        if self.combo > 1 and self.combo_t > 0:
            self.center_text(c, f"COMBO x{self.combo}", 28, 78, (255, 214, 64))
        if self.toast_t > 0:
            img = self.text(self.toast, 52, (255, 255, 255))
            img.set_alpha(min(255, self.toast_t * 8))
            c.blit(img, img.get_rect(center=(W // 2, 150)))

    def keycaps(self, c, items, y, label_col=INK):
        f = self.fonts[20]
        parts, gap = [], 20
        for keys, label in items:
            ks = [f.render(k, True, INK) for k in keys]
            lab = f.render(label, True, label_col)
            parts.append((ks, lab, sum(k.get_width() + 19 for k in ks) + 4 + lab.get_width()))
        x = (W - (sum(p[2] for p in parts) + gap * (len(parts) - 1))) // 2
        for ks, lab, _ in parts:
            for k in ks:
                r = pygame.Rect(x, y - 12, k.get_width() + 14, 24)
                pygame.draw.rect(c, (255, 255, 255), r, border_radius=6)
                pygame.draw.rect(c, INK, r, 2, border_radius=6)
                c.blit(k, k.get_rect(center=r.center))
                x += r.w + 5
            x += 4
            c.blit(lab, lab.get_rect(midleft=(x, y)))
            x += lab.get_width() + gap

    def music_label(self):
        return "Music on" if self.audio.music_on else "Music off"

    def sfx_label(self):
        return "Sounds on" if self.audio.sfx_on else "Sounds off"

    def menu_keys(self, c):
        self.keycaps(c, [(["A", "D"], "Move"), (["Space"], "Shoot"), (["P"], "Pause")], 716)
        self.keycaps(c, [(["M"], self.music_label()), (["S"], self.sfx_label()), (["Q"], "Quit")], 746)
        self.keycaps(c, [(["N"], "Track: " + self.audio.track_name), (["F11"], "Fullscreen")], 776)

    def draw_menu(self, c):
        self.draw_background(c, 0)
        pl_img = self.spr["plat"]
        base_y = 520
        c.blit(pl_img, pl_img.get_rect(midbottom=(W // 2, base_y + 17)))
        ph = (self.t % 70) / 70
        h = math.sin(ph * math.pi) * 150
        vy = math.cos(ph * math.pi)
        pose = "jump" if vy > 0.4 else ("fall" if vy < -0.4 else "idle")
        img = self.skins[self.skin][pose]
        if ph < 0.06:
            w0, h0 = img.get_size()
            img = pygame.transform.smoothscale(img, (int(w0 * 1.15), int(h0 * 0.82)))
        c.blit(img, img.get_rect(midbottom=(W // 2, base_y - h)))
        shadow = pygame.Surface((70, 12), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, int(50 - h / 4)), shadow.get_rect())
        c.blit(shadow, shadow.get_rect(center=(W // 2, base_y + 24)))
        self.center_text(c, "HOP HOP", 84, 170 + int(math.sin(self.t * 0.05) * 5), (255, 255, 255))
        self.center_text(c, "jump as high as you can!", 28, 235, (255, 255, 255))
        self.center_text(c, "choose your hopper", 22, 548, INK, None)
        for i, sk in enumerate(self.thumbs):
            r = self.thumb_rect(i)
            if i == self.skin:
                pygame.draw.rect(c, (255, 255, 255), r, border_radius=14)
                pygame.draw.rect(c, INK, r, 3, border_radius=14)
            im = sk["idle"]
            c.blit(im, im.get_rect(midbottom=(r.centerx, r.bottom - 8)))
        if (self.t // 30) % 2 == 0:
            self.center_text(c, "press SPACE or click to play", 28, 678, INK, None)
        self.center_text(c, f"Best {self.set['hi']}", 36, 20 + 18, INK, None)
        self.menu_keys(c)

    def draw_over(self, c):
        shade = pygame.Surface((W, H), pygame.SRCALPHA)
        shade.fill((10, 12, 30, 150))
        c.blit(shade, (0, 0))
        panel = pygame.Rect(0, 0, 380, 440)
        panel.center = (W // 2, H // 2)
        pygame.draw.rect(c, (251, 247, 232), panel, border_radius=22)
        pygame.draw.rect(c, INK, panel, 4, border_radius=22)
        top = panel.top
        self.center_text(c, "Game Over", 52, top + 50, (255, 122, 138))
        self.center_text(c, f"{self.total}", 84, top + 125, (255, 255, 255))
        if self.new_best:
            col = (255, 214, 64) if (self.t // 10) % 2 else (255, 150, 60)
            self.center_text(c, "NEW BEST!", 36, top + 185, col)
        else:
            self.center_text(c, f"Best {self.set['hi']}", 28, top + 185, INK, None)
        secs = self.frame // FPS
        stats = [("Coins", self.coins), ("Enemies", self.kills), ("Best combo", f"x{max(1, self.max_combo)}"),
                 ("Time", f"{secs // 60}:{secs % 60:02d}")]
        for i, (k, v) in enumerate(stats):
            y = top + 235 + i * 34
            c.blit(self.fonts[28].render(k, True, INK), (panel.left + 50, y))
            vv = self.fonts[28].render(str(v), True, INK)
            c.blit(vv, vv.get_rect(topright=(panel.right - 50, y)))
        if (self.t // 30) % 2 == 0:
            self.center_text(c, "Space / click: play again", 22, top + 392, INK, None)
        self.center_text(c, "Esc: menu", 22, top + 418, (110, 105, 90), None)

    def draw(self):
        c = self.canvas
        if self.state == "menu":
            self.draw_menu(c)
        else:
            bg = self.draw_world(c)
            self.draw_hud(c, bg)
            if self.paused:
                shade = pygame.Surface((W, H), pygame.SRCALPHA)
                shade.fill((10, 12, 30, 175))
                c.blit(shade, (0, 0))
                self.center_text(c, "Paused", 84, H // 2 - 30)
                self.center_text(c, "P / Esc / click to resume", 28, H // 2 + 40)
                white = (255, 255, 255)
                self.keycaps(c, [(["P"], "Resume"), (["M"], self.music_label()), (["S"], self.sfx_label())], H // 2 + 100, white)
                self.keycaps(c, [(["N"], "Track: " + self.audio.track_name)], H // 2 + 134, white)
            elif self.state == "over":
                self.draw_over(c)
        ox = oy = 0
        if self.shake > 0:
            ox, oy = random.randint(-self.shake, self.shake), random.randint(-self.shake, self.shake)
        self.screen.fill((0, 0, 0))
        self.screen.blit(c, (ox, oy))


# ---------------------------------------------------------------- main
def selftest(screen, spr, audio, settings):
    import time
    snap = {"menu": None, "play": 900, "over": None}
    for seed in (1, 2, 3):
        random.seed(seed)
        g = Game(screen, spr, audio, dict(settings, hi=0), auto=True)
        for _ in range(30):
            g.update()
            g.draw()
        if seed == 1:
            pygame.image.save(screen, os.path.join(HERE, "shot_menu.png"))
        g.start()
        t0, frames = time.perf_counter(), 0
        for f in range(9000):
            g.update()
            g.draw()
            frames += 1
            if seed == 1 and f == snap["play"]:
                pygame.image.save(screen, os.path.join(HERE, "shot_play.png"))
            if g.state == "over":
                break
        ms = (time.perf_counter() - t0) / max(1, frames) * 1000
        if seed == 1:
            for _ in range(20):
                g.update()
                g.draw()
            pygame.image.save(screen, os.path.join(HERE, "shot_over.png"))
        print(f"seed {seed}: score {g.total}  state={g.state}  frames={frames}  coins={g.coins} "
              f"kills={g.kills} maxcombo={g.max_combo}  avg {ms:.2f} ms/frame")


ICO_PATH = os.path.join(HERE, "game_icon.ico")
PNG_ICON = os.path.join(HERE, "game_icon.png")


def load_icon():
    """Icon for the window's top-left corner: game_icon.png, or drawn from the sprite sheet if missing."""
    try:
        return pygame.image.load(PNG_ICON)
    except Exception:
        pass
    try:
        sheet = pygame.image.load(os.path.join(HERE, "sprite_sheet.png"))
        cell = sheet.subsurface(pygame.Rect(0, 0, CELL, CELL))
        img = cell.subsurface(cell.get_bounding_rect())
        icon = pygame.Surface((64, 64), pygame.SRCALPHA)
        pygame.draw.rect(icon, (111, 199, 255), icon.get_rect(), border_radius=14)
        k = 52 / img.get_height()
        img = pygame.transform.smoothscale(img, (max(1, int(img.get_width() * k)), 52))
        icon.blit(img, img.get_rect(midbottom=(32, 60)))
        return icon
    except Exception:
        return None


def apply_windows_icon(path):
    """Windows only: give the window the real multi-size .ico (sharp title-bar and taskbar icons)."""
    if sys.platform != "win32" or not os.path.exists(path):
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user32.SendMessageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
        hwnd = pygame.display.get_wm_info()["window"]
        for which, metric in ((0, 49), (1, 11)):          # ICON_SMALL / SM_CXSMICON, ICON_BIG / SM_CXICON
            size = user32.GetSystemMetrics(metric)
            handle = user32.LoadImageW(None, path, 1, size, size, 0x10)     # IMAGE_ICON, LR_LOADFROMFILE
            if handle:
                user32.SendMessageW(hwnd, 0x0080, which, handle)            # WM_SETICON
    except Exception:
        pass


def present(window, frame):
    """Scale the 480x800 game frame to fit the window (letterboxed). Returns (scale, offx, offy)."""
    ww, wh = window.get_size()
    sc = min(ww / W, wh / H)
    dw, dh = max(1, int(W * sc)), max(1, int(H * sc))
    ox, oy = (ww - dw) // 2, (wh - dh) // 2
    window.fill((24, 24, 32))
    window.blit(frame if (dw, dh) == (W, H) else pygame.transform.smoothscale(frame, (dw, dh)), (ox, oy))
    return sc, ox, oy


def main():
    is_test = "--selftest" in sys.argv
    if is_test:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
    if sys.platform == "win32":                 # own taskbar identity, so it shows our icon, not python's
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HopHop.Game.1")
        except Exception:
            pass
    pygame.mixer.pre_init(RATE, -16, 1, 512)
    pygame.init()
    icon = None if is_test else load_icon()
    if icon is not None:
        pygame.display.set_icon(icon)           # must be set before the window is created
    if is_test:
        window = pygame.display.set_mode((W, H))
    else:
        try:                                    # size the window to the desktop so nothing is cut off
            dw, dh = pygame.display.get_desktop_sizes()[0]
        except Exception:
            dw, dh = 1366, 768
        sc = max(0.5, min(1.25, (dh - 130) / H, (dw - 40) / W))
        window = pygame.display.set_mode((int(W * sc), int(H * sc)), pygame.RESIZABLE)
    pygame.display.set_caption("Hop Hop")
    if not is_test:
        apply_windows_icon(ICO_PATH)
    window.fill((251, 247, 232))                 # show something while sprites and sounds are prepared
    font = pygame.font.SysFont("comicsansms,chalkboardse,markerfelt,trebuchetms,arial", 40, bold=True)
    msg = font.render("Hop Hop - loading...", True, INK)
    window.blit(msg, msg.get_rect(center=(window.get_width() // 2, window.get_height() // 2)))
    pygame.display.flip()
    spr = load_sprites()
    settings = load_settings()
    audio = Audio(settings["music"], settings["sfx"])
    if is_test:
        selftest(window, spr, audio, settings)
        return
    frame = pygame.Surface((W, H)).convert()
    game = Game(frame, spr, audio, settings)
    audio.set_track(0)
    clock = pygame.time.Clock()
    sc, ox, oy = 1.0, 0, 0
    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
                ev = pygame.event.Event(ev.type, {**ev.dict, "pos": ((ev.pos[0] - ox) / sc, (ev.pos[1] - oy) / sc)})
            if not game.handle(ev):
                running = False
        game.update()
        game.draw()
        sc, ox, oy = present(pygame.display.get_surface(), frame)
        pygame.display.flip()
        clock.tick(FPS)
    pygame.quit()


if __name__ == "__main__":
    main()