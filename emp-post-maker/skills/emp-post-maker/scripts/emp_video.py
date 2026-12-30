"""
EMP video maker: short, seamless loops that follow the same brand rules as emp_post.py. Theo judged every kind of movement
one by one (VIDEO_RULES.md). Only the ones marked allowed exist here.

    from emp_video import make_video, VIDEOS
    path, notes = make_video({'video': 'figures', 'headline': 'Your New Career Starts in 8 Weeks!', 'accent': '8 Weeks'},
                             '/mnt/data/loop.mp4')

Name the file .mp4 (Instagram, Facebook, TikTok) or .gif (texts, email). A check sheet with six frames is saved next to
it as <name>-check.jpg, and the still cover for the Instagram grid as <name>-cover.png. A broken brand rule raises BrandRuleError with the rule in plain words.
"""
import os, re, math, random, shutil, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops
import emp_post as ep
from emp_cut import cut_out, CannotCut
from emp_post import BrandRuleError, Style, _Lab, hexrgb, heart, make, no_emoji, has_emoji, B_

FPS = 30
SIZES = {'feed': (1080, 1350), 'square': (1080, 1080), 'story': (1080, 1920)}
SAFE = {'feed': (72, 72), 'square': (72, 72), 'story': (290, 380)}  # room at the top and bottom (Instagram's own buttons)

# background: text, accent, heart and line, figure, instrument, logo version. The only color sets a video may use.
SETS = {
    'coral': ('white', 'ink', 'white', 'ink', 'white', 'coral'),
    'teal':  ('white', 'ink', 'white', 'ink', 'coral', 'teal-white'),
    'navy':  ('white', 'coral', 'coral', 'coral', 'white', 'navy'),
    'ink':   ('cream', 'coral', 'coral', 'coral', 'white', 'ink'),
    'cream': ('navy', 'coral', 'coral', 'navy', 'coral', 'cream'),
    'sand':  ('navy', 'coral', 'coral', 'navy', 'coral', 'sand'),
    'white': ('navy', 'coral', 'coral', 'navy', 'coral', 'white'),
    'mint':  ('navy', 'teal', 'teal', 'navy', 'teal', 'mint'),
}

# A figure stands whole in the frame, or is a portrait that runs off the bottom only. It never touches the sides.
# The hands are the one exception: their arms come in from the edges.
FIGURES = {'jump': 'whole', 'duo': 'whole', 'curly-hair': 'portrait', 'syringe': 'portrait', 'heart-hands': 'hands'}
FOOT = {'feed': 50, 'square': 50, 'story': 300}  # where a whole figure's feet stop, clear of Instagram's own buttons
GAP = 48  # the least room between a figure and the side of the frame

BANNED = {
    'sway': 'Figures never sway.', 'bounce': 'Figures never squash, stretch or bounce.', 'squash': 'Figures never squash, stretch or bounce.',
    'stretch': 'Figures never squash, stretch or bounce.', 'flip': 'Figures never flip.', 'snap': 'Figures never snap between poses.',
    'punch': 'Videos never cut closer and closer.', 'draw': 'An instrument never draws itself on.', 'bars': 'Color bars are not allowed.',
    'fade-in': 'Words never fade in.', 'pop': 'Words never bounce in.', 'bar': 'No color bar sweeps in behind the words.',
    'pan': 'A photo never drifts sideways.', 'crossfade': 'Photos never fade into each other.', 'shake': 'The frame never shakes.',
    'grain': 'No paper texture.',
}


# ---------- shared pieces ----------
def _set(bg):
    if bg not in SETS:
        raise BrandRuleError(f'"{bg}" is not a video background. Use one of: {", ".join(SETS)}.')
    return SETS[bg]


def _pick(s, key, ok, what):
    v = s.get(key) or ok[0]
    if v not in ok:
        raise BrandRuleError((BANNED.get(v, f'"{v}" is not an allowed {what}.')) + f' Use one of: {", ".join(ok)}.')
    return v


def _two(s, kind):
    """One or two silhouettes in a video, counting its cover."""
    f = s.get('figures') or []; f = {f} if isinstance(f, str) else set(f)
    if s.get('cover_figure'):
        f |= {s['cover_figure']} | ({'jump'} if kind == 'figures' and not f else set())
    if kind == 'hearts' and s.get('style') in ('hands', 'float') and s.get('cover_figure'):
        f.add('heart-hands')
    if len(f) > 2:
        raise BrandRuleError('Use one or two silhouettes in a post, counting the cover, so they stay special. Repeat one, or cut one.')


def _size(s, default='feed'):
    f = s.get('format', default)
    if f not in SIZES:
        raise BrandRuleError('A video is feed (4:5), square or story (9:16, also for Reels and TikTok).')
    return f, SIZES[f]


def _clean(s, notes):
    s = dict(s)
    for k in ('headline', 'sub', 'button'):
        if isinstance(s.get(k), str):
            if has_emoji(s[k], k != 'button'):
                notes.append(f'Emoji were taken out of the {k}: put them in the caption.')
            s[k] = no_emoji(s[k], k != 'button')
    if len(re.findall(r'\S+', s.get('headline') or '')) > 8:
        raise BrandRuleError('A video headline has 8 words or fewer, so people can read it before it loops. Shorten it.')
    if len(re.findall(r'\S+', s.get('sub') or '')) > 14:
        raise BrandRuleError('The supporting line on a video has 14 words or fewer. Move the rest to the caption.')
    a = s.get('accent')
    if isinstance(a, (list, tuple)) and len(a) > (2 if s.get('video') != 'ad' else 6):
        raise BrandRuleError('At most two accent phrases in one headline.')
    return s


def _logo(version, width):
    return ep._logo(dict(logo_version=version, logo_width=width, logo='bare', card_border=False, card_shadow=False))[0]


def _rgb(c):
    return np.array(hexrgb(c)[:3], np.float32)


def _arr(im):
    return np.asarray(im.convert('RGB'))


def _on(base, a, col):
    """Paint a color over a frame through a 0..1 mask."""
    return base * (1 - a) + col * a


def _u8(a):
    return np.clip(a + .5, 0, 255).astype(np.uint8)


def _pump(p):
    """One heartbeat (lub-dub) over p = 0..1. 0 at rest, 1 at the top of the beat."""
    return min(1, math.exp(-((p - .16) / .055) ** 2) + .55 * math.exp(-((p - .38) / .06) ** 2))


def _out(p):
    return 1 - (1 - min(1, max(0, p))) ** 3


def _sine(p):
    return .5 - .5 * math.cos(math.pi * min(1, max(0, p)))


def _solid(name, W, H, logo_w=720):
    """The logo alone, for the last beat of a video."""
    im = Image.new('RGBA', (W, H), hexrgb(name)); lg = _logo(_set(name)[5], logo_w)
    im.alpha_composite(lg, ((W - lg.width) // 2, (H - lg.height) // 2)); return im, lg


def _end_scene(bg, W, H):
    """The logo builds one line at a time, then holds."""
    im, lg = _solid(bg, W, H); x, y = (W - lg.width) // 2, (H - lg.height) // 2
    full, flat = _arr(im), _arr(Image.new('RGB', (W, H), hexrgb(bg)[:3]))
    cuts = [y + int(lg.height * q) for q in (.365, .665, 1)] ; fr = []
    for c in cuts:
        a = flat.copy(); a[:c + (1 if c == cuts[-1] else 0)] = full[:c + (1 if c == cuts[-1] else 0)]; fr.append(a)
    return dict(dur=2.0, draw=lambda t: fr[min(2, max(0, int(t / .22)))], bg=bg)


def _heart_open(W, H, p):
    """The brand heart, opening from the middle until it covers the frame. 0..1 mask."""
    w = max(1.0, 3.35 * max(W, H) * _sine(p))
    # grow from a point deep inside the heart, so the notch at the top clears the frame too
    x, y = W / 2 - w * .49, H / 2 - w * .951 * .52
    m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).polygon(ep.heart_poly(x, y, w), fill=255)
    return np.asarray(m).astype(np.float32)[..., None] / 255


OPENS = ('coral', 'teal', 'cream', 'sand', 'white', 'mint')  # a heart is never dark


def _join(scenes, change, W, H, notes):
    """Scenes in a row, looping. Returns (frame count, frame function)."""
    T = {'cut': 0, 'heart': 1.3, 'wipe': .6, 'fade': .8, 'push': .5, 'stack': .5}[change]
    n = len(scenes); how = []
    for k in range(n):
        a, b = scenes[k]['bg'], scenes[(k + 1) % n]['bg']; h = scenes[k].get('next', change)
        if h == 'heart' and (b not in OPENS or a == b or (b == 'coral' and a in ('teal', 'mint'))):
            h = 'cut' if a == b else 'wipe'
            if a != b:
                notes.append(f'A heart that opens {a} to {b} would break a heart color rule, so that change is a wipe.')
        how.append(h if n > 1 else 'cut')
    plan = []
    for k in range(n):
        plan += [(k, j / FPS, None) for j in range(round(scenes[k]['dur'] * FPS))]
        t = round(({'cut': 0, 'wipe': .6}.get(how[k], T)) * FPS)
        plan += [(k, scenes[k]['dur'] + j / FPS, (j + 1) / (t + 1)) for j in range(t)]
        scenes[(k + 1) % n]['lead'] = t / FPS

    def frame(i):
        k, t, p = plan[i]; A = scenes[k]; a = A['draw'](t)
        if p is None:
            return a
        B = scenes[(k + 1) % n]; b = B['draw']((p - 1) * B['lead']); h = how[k]
        if h == 'heart':
            m = _heart_open(W, H, p); return _u8(a * (1 - m) + b * m)
        if h == 'fade':
            q = _sine(p); return _u8(a * (1 - q) + b.astype(np.float32) * q)
        q = _sine(p); x = int(round(W * q)); y = int(round(H * q))
        if h == 'wipe':
            return np.concatenate([b[:, :x], a[:, x:]], 1)
        if h == 'push':
            return np.concatenate([a[:, x:], b[:, :x]], 1)
        return np.concatenate([a[:H - y], b[:y]], 0)
    return len(plan), frame


def _confetti(frame, n, W, H):
    """Brand-color paper falling over a finished loop, seamless."""
    r = random.Random(8); cols = [_rgb(c) for c in ('white', 'teal', 'cream', 'coral')]
    bits = [(r.random() * W, r.random(), r.choice((1, 1, 2)) if n > 4 * FPS else 1, r.random() * 6.3, r.choice((-2, -1, 1, 2)), cols[k % 4])
            for k in range(54)]

    def fn(i):
        im = Image.fromarray(frame(i)); d = ImageDraw.Draw(im)
        for x, u0, turns, ph, spin, c in bits:
            u = (u0 + turns * i / n) % 1; a = ph + spin * 2 * math.pi * i / n
            cx, cy = x + 30 * math.sin(2 * math.pi * u * 2 + ph), -30 + u * (H + 60); ca, sa = math.cos(a), math.sin(a)
            d.polygon([(cx + px * ca - py * sa, cy + px * sa + py * ca) for px, py in ((-13, -7), (13, -7), (13, 7), (-13, 7))],
                      fill=tuple(int(v) for v in c))
        return np.asarray(im)
    return fn


# ---------- figures ----------
MOVES = ('still', 'float', 'slide', 'trail', 'instrument', 'zoom', 'row')
CHANGES = ('heart', 'cut', 'wipe', 'fade')


# the instrument's second color, where both colors read on the figure and on the background
ALT = {'coral': 'teal', 'teal': 'white', 'cream': 'white', 'sand': 'white', 'white': 'cream', 'mint': 'white'}


def _mask(name):
    if name not in FIGURES:
        raise BrandRuleError(f'Unknown video figure "{name}". Use one of: {", ".join(FIGURES)}. Never draw a new one.')
    return Image.open(os.path.join(ep.HERE, 'figures', name + '.png')).convert('RGB')


def _place(im, W, H, k, x, y):
    """A figure drawn at scale k with its corner at (x, y): figure and instrument masks."""
    q = 1 / k
    a = np.asarray(im.transform((W, H), Image.AFFINE, (q, 0, -x * q, 0, q, -y * q), Image.BICUBIC)).astype(np.float32) / 255
    return a[..., :1], a[..., 1:2]


def _head(s, bg, W, H, f, logo):
    """Logo and headline at the top of a flat background. Returns the frame and where the words end."""
    tc, acc, hc, _, _, lv = _set(bg); L = _Lab('figures', s, W, H, bg); L.bg = bg
    L.post = Image.new('RGBA', (W, H), hexrgb(bg)); y = SAFE[f][0]
    if logo:
        lg = _logo(lv, 308); L.post.alpha_composite(lg, (72, y)); y += lg.height + 44
    if s.get('headline'):
        st = L.fit(s['headline'], 'GoogleSansFlex-680', 104, 1.02, W - 144, 330, accents=L.accents())
        y += L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc) + 36
    L.post.alpha_composite(L.txt)
    return _arr(L.post).astype(np.float32), y


def _figures(s, notes):
    """Silhouettes on flat color. The figure holds its pose, and one thing at a time moves."""
    f, (W, H) = _size(s); move = _pick(s, 'move', MOVES, 'move'); change = _pick(s, 'change', CHANGES, 'change')
    figs = s.get('figures') or ['jump', 'curly-hair']; bgs = s.get('bgs') or s.get('bg') or ['coral', 'teal', 'cream']
    figs = [figs] if isinstance(figs, str) else list(figs); bgs = [bgs] if isinstance(bgs, str) else list(bgs)
    for x in figs:
        _mask(x)
    for b in bgs:
        _set(b)
    logo = s.get('logo') != 'none' and not s.get('end_logo')
    if move == 'instrument' and (set(bgs) - set(ALT) or not set(figs) <= {'jump', 'duo', 'curly-hair', 'syringe'}):
        raise BrandRuleError('The instrument changes color on coral, teal, cream, sand, white or mint, never on navy or ink.')
    if move == 'row':
        return _row(s, f, W, H, figs, bgs[0], logo)
    n = max(len(figs), len(bgs)) if s.get('figures') or s.get('bgs') else 3
    if len(figs) == 1 and len(bgs) == 1:
        n = 1
    if n > 8:
        raise BrandRuleError('At most 8 figures or colors in one loop.')
    same = len(set(figs)) == 1; least = .5 if same and move == 'still' and change == 'cut' else 1.5
    hold = float(s.get('hold') or max(least, 1.5 if move == 'still' else 2.4))
    if hold < least:
        raise BrandRuleError(f'Each {"color" if same else "figure"} holds at least {least} seconds.')
    if move == 'slide' and change != 'cut':
        change = 'cut'
    sc = [_figure_scene(s, f, W, H, figs[k % len(figs)], bgs[k % len(bgs)], move, hold, logo) for k in range(n)]
    if s.get('end_logo'):
        sc.append(_end_scene(s.get('end_bg') or ('cream' if bgs[(n - 1) % len(bgs)] != 'cream' else 'coral'), W, H))
    return _join(sc, change, W, H, notes)


def _figure_scene(s, f, W, H, fig, bg, move, hold, logo):
    base, text_y = _head(s, bg, W, H, f, logo); m = _mask(fig); kind = FIGURES[fig]; _, _, _, fc, gc, _ = _set(bg)
    fcol, gcol = _rgb(fc), _rgb(gc); lift = 80 if move == 'float' else 0; Z = 1.08 if move == 'zoom' else 1
    side = GAP + (130 if move == 'trail' else 0); room = H - text_y
    if kind == 'whole':
        k = min((W - 2 * side) / m.width, (room - 10 - FOOT[f] - lift) / m.height) / Z; x = (W - k * m.width) / 2; y = H - FOOT[f] - k * m.height
    elif kind == 'portrait':
        k = (W - 2 * side) / m.width / Z; x = (W - k * m.width) / 2; y = max(text_y + 10 + lift, H - k * m.height + lift + 4)
        if y + k * m.height < H:
            k = (H - y + 2) / m.height; x = (W - k * m.width) / 2
            if x < GAP:
                y = H - (W - 2 * GAP) / m.width * m.height; k = (W - 2 * GAP) / m.width; x = GAP
    else:
        k = 1.12 * W / m.width; x = (W - k * m.width) / 2; y = max(text_y + 10, H - k * m.height)
        if move not in ('still', 'zoom'):
            raise BrandRuleError('The heart hands hold still or beat. Use the heart video with style "hands" for the beat.')
        Z = 1
    r0, g0 = _place(m, W, H, k, x, y); done = _u8(_on(_on(base, r0, fcol), g0, gcol)); cx = W / 2

    def draw(t):
        if move == 'float':
            dy = -lift * _sine(1 - abs(((t / 2.4) % 1) * 2 - 1)); r, g = _place(m, W, H, k, x, y + dy)
        elif move == 'slide':
            if t >= .7:
                return done
            r, g = _place(m, W, H, k, x - (x + k * m.width) * (1 - _out(t / .7)), y)
        elif move == 'zoom':
            z = k * (1 + (Z - 1) * min(1, max(0, t / (hold + 1)))); r, g = _place(m, W, H, z, cx - z * m.width / 2, y if kind == 'portrait' else y + (k - z) * m.height)
        elif move == 'instrument':
            alt = _rgb(ALT[bg] if fig != 'syringe' or bg in ('coral', 'teal') else 'navy' if bg == 'mint' else 'teal')
            q = _sine(1 - abs(((t / hold) % 1) * 2 - 1)); return _u8(_on(_on(base, r0, fcol), g0, gcol * (1 - q) + alt * q))
        elif move == 'trail':
            d = 62 * math.sin(2 * math.pi * t / 2.4); a = base
            for j, c in ((-2, 'teal' if bg not in ('teal', 'mint') else 'cream'), (-1, 'coral' if bg != 'coral' and fc != 'coral' else 'cream')):
                r, g = _place(m, W, H, k, x + j * d, y); a = _on(a, np.clip(r + g, 0, 1), _rgb(c))
            return _u8(_on(_on(a, r0, fcol), g0, _rgb('white')))
        else:
            return done
        return _u8(_on(_on(base, r, fcol), g, gcol))
    if move in ('float', 'trail'):
        hold = max(2.4, round(hold / 2.4) * 2.4)
    return dict(dur=hold, draw=draw, bg=bg)


def _row(s, f, W, H, figs, bg, logo):
    """A line of whole figures scrolls past at a steady speed."""
    figs = [x for x in figs if FIGURES[x] == 'whole'] or ['jump', 'duo']
    base, ty = _head(s, bg, W, H, f, logo); _, _, _, fc, gc, _ = _set(bg); h = min(H - ty - 40 - FOOT[f], 900); gap = 110
    ims = [m.resize((round(h * m.width / m.height), round(h)), Image.LANCZOS) for m in map(_mask, figs)]
    one = sum(i.width + gap for i in ims); reps = math.ceil((W + one) / one) + 1
    strip = Image.new('RGB', (one * reps, round(h))); x = 0
    for _ in range(reps):
        for i in ims:
            strip.paste(i, (x, 0)); x += i.width + gap
    st = np.asarray(strip).astype(np.float32) / 255; y0 = H - FOOT[f] - st.shape[0]; n = round(one / 330 * FPS)

    def frame(i):
        x = int(round(one * i / n)); a = st[:, x:x + W]; b = base.copy()
        b[y0:y0 + a.shape[0]] = _on(_on(b[y0:y0 + a.shape[0]], a[..., :1], _rgb(fc)), a[..., 1:2], _rgb(gc)); return _u8(b)
    return n, frame


# ---------- words ----------
WORDS = ('word', 'type', 'lines', 'giant', 'swap', 'roll', 'blink', 'rows')


def _static(s, f, W, H, bg, name):
    L = _Lab(name, s, W, H, bg)
    if bg == 'coral' and s.get('button'):
        raise BrandRuleError('The coral button needs another background. Use navy, ink or cream.')
    return L


def _foot(L, s, f, H, align='left'):
    """Logo and button at the bottom. Returns the y where they start."""
    y = H - SAFE[f][1]; W = L.W; lv = _set(L.bg)[5]
    if s.get('logo') != 'none':
        lg = _logo(lv, 308); y -= lg.height
        L.post.alpha_composite(lg, (int((W - lg.width) / 2) if align == 'center' else 72, y)); y -= 50
    if s.get('button'):
        bs = Style('GoogleSansFlex-700', B_, 1)
        pw = min(W - 144, bs.f.getlength(s['button']) + 2.8 * bs.size)
        y = L.button(s['button'], (W - pw) / 2 if align == 'center' else 72, H - y, w=pw) - 50
    return y


def _headline(s, W, size, maxh, bg, what='words'):
    """The headline as a clear layer plus its lines: [(top, bottom, x of each letter's right edge, is word end)]."""
    L = _Lab(what, s, W, 1920, bg); tc, acc, hc, *_ = _set(bg); ac = L.accents()
    st = L.fit(s['headline'], 'GoogleSansFlex-680', size, 1.02, W - 144, maxh, accents=ac)
    h = L.text(s['headline'], st, 72, 60, W - 144, tc, ac, acc, hc=hc)
    lines = []
    for j, ln in enumerate(ep.balanced(ep.tokens(s['headline'], ac)[0], st, W - 144)):
        base = 60 + j * st.line_h() + st.baseline(); x = 72; marks = []
        words = ' '.join(w[0] for w in ln)
        for c in range(1, len(words) + 1):
            if words[c - 1] != ' ':
                marks.append((x + st.wlen(words[:c]) + 3, c == len(words) or words[c] == ' '))
        lines.append((int(base - .8 * st.size), int(base + .235 * st.size), marks))
    return L.txt.crop((0, 0, W, int(h + 120))), lines, h, st


def _words(s, notes):
    """The headline alone, big. The words arrive one allowed way, then hold."""
    f, (W, H) = _size(s); style = _pick(s, 'style', WORDS, 'way for words to arrive'); bg = s.get('bg', 'navy'); _set(bg)
    if not s.get('headline'):
        raise BrandRuleError('This video needs a headline.')
    if style == 'rows':
        return _rows(s, W, H, bg)
    if style == 'giant':
        return _giant(s, W, H, notes)
    s2 = dict(s, logo='none') if s.get('end_logo') else s
    L = _static(s2, f, W, H, bg, 'words'); bot = _foot(L, s2, f, H); top = SAFE[f][0]
    base = _arr(L.post).astype(np.float32); swaps = s.get('swaps') or []
    if style in ('swap', 'roll'):
        if not 2 <= len(swaps) <= 5:
            raise BrandRuleError('Pass swaps=[...], 2 to 5 short endings for the headline.')
        st = Style('GoogleSansFlex-680', 124, 1.02)
        while max(st.f.getlength(w) for w in swaps + [max(re.split(r'\s+', s['headline']), key=len)]) > W - 144:
            st = Style('GoogleSansFlex-680', st.size * .95, 1.02)
        tx, lines, h, st = _headline(dict(s, accent=None), W, st.size, (bot - top) * .7, bg); y = top + (bot - top - h - st.line_h()) / 2
        im = L.post.copy(); im.alpha_composite(tx, (0, int(y) - 60)); held = _arr(im).astype(np.float32)
        lh = int(st.line_h() * 1.1); y1 = int(y + h); ls = st; tiles = []
        for w in swaps:
            t = Image.new('L', (W, lh), 0); ImageDraw.Draw(t).text((72, st.size * .86), w, font=ls.f, fill=255, anchor='ls')
            tiles.append(np.asarray(t).astype(np.float32)[..., None] / 255)
        per = int(1.3 * FPS); mv = 12 if style == 'roll' else 0; n = per * len(swaps); col = _rgb(_set(bg)[1])

        def frame(i):
            k, j = divmod(i, per); a = tiles[k]
            if j >= per - mv:
                q = int(lh * _sine((j - per + mv + 1) / (mv + 1))); a = np.concatenate([a[q:], tiles[(k + 1) % len(tiles)][:q]], 0)
            b = held.copy(); b[y1:y1 + lh] = _on(b[y1:y1 + lh], a, col); return _u8(b)
        return n, frame
    tx, lines, h, st = _headline(s, W, 168, (bot - top) * .9, bg); y0 = int(top + (bot - top - h) / 2) - 60
    full = np.asarray(tx).astype(np.float32); al = full[..., 3:] / 255; rgb = full[..., :3]

    def put(mask):
        b = base.copy(); hh = mask.shape[0]; b[y0:y0 + hh] = _on(b[y0:y0 + hh], mask, rgb[:hh]); return _u8(b)
    if style == 'blink':
        if not s.get('accent'):
            raise BrandRuleError('A blink video needs an accent phrase.')
        off = np.asarray(_headline(dict(s, accent=None), W, st.size, 9999, bg)[0]).astype(np.float32); A = put(al)
        b = base.copy(); hh = min(off.shape[0], H - y0); b[y0:y0 + hh] = _on(b[y0:y0 + hh], off[:hh, :, 3:] / 255, off[:hh, :, :3]); B = _u8(b)
        if off.shape != full.shape:
            raise BrandRuleError('That headline wraps differently without its accent. Shorten it.')
        return FPS, lambda i: A if i < FPS / 2 else B
    if style == 'lines':
        def draw(t):
            a = np.zeros_like(al)
            for j, (y, yb, _) in enumerate(lines):
                q = int((yb - y) * (1 - _out((t - j * .15) / .55)))
                if q < yb - y:
                    a[y + q:yb] = al[y:yb - q]
            return a

        def rgb_at(t):
            c = rgb.copy()
            for j, (y, yb, _) in enumerate(lines):
                q = int((yb - y) * (1 - _out((t - j * .15) / .55)))
                if 0 < q < yb - y:
                    c[y + q:yb] = rgb[y:yb - q]
            return c
        full_f = put(al); n_in = .15 * len(lines) + .55

        def show(t):
            if t >= n_in:
                return full_f
            b = base.copy(); a = draw(max(0, t)); hh = a.shape[0]; b[y0:y0 + hh] = _on(b[y0:y0 + hh], a, rgb_at(max(0, t))); return _u8(b)
    else:
        stops = [(j, x) for j, (_, _, m) in enumerate(lines) for x, end in m if end or style == 'type']
        gap = .055 if style == 'type' else .34; n_in = gap * len(stops); cache = {}

        def show(t):
            c = min(len(stops), max(0, int(t / gap + 1e-6)) + 1)
            if c not in cache:
                cache.clear(); j, x = stops[c - 1]; a = al.copy(); y, yb, _ = lines[j]
                a[yb:] = 0
                a[y:yb, int(x):] = 0
                cache[c] = put(a)
            return cache[c]
    sc = [dict(dur=n_in + 2.0, draw=show, bg=bg)]
    if s.get('end_logo'):
        sc.append(_end_scene(bg, W, H))
    return _join(sc, 'cut', W, H, notes)


def _giant(s, W, H, notes):
    """One huge word at a time. An accent phrase stays together and holds longer."""
    a = _Lab('words', s, W, H, 'coral').accents(); bgs = s.get('bgs') or ['coral', 'navy', 'teal']; sc = []
    for k, (w, _) in enumerate(ep.tokens(s['headline'], a)[0]):
        bg = bgs[k % len(bgs)]; tc = _set(bg)[0]; st = Style('GoogleSansFlex-680', 460, 1)
        while st.f.getlength(w) > W - 144:
            st = Style('GoogleSansFlex-680', st.size * .96, 1)
        im = Image.new('RGB', (W, H), hexrgb(bg)[:3]); ImageDraw.Draw(im).text((W / 2, H / 2 + st.size * .35), w, font=st.f, fill=hexrgb(tc), anchor='ms')
        fr = np.asarray(im); long = any(x and x.lower() in w.lower() for x in a)
        sc.append(dict(dur=1.4 if long else .55, draw=lambda t, fr=fr: fr, bg=bg))
    if s.get('logo') != 'none':
        sc.append(_end_scene('cream', W, H))
    return _join(sc, 'cut', W, H, notes)


def _rows(s, W, H, bg):
    """The headline repeats down the frame, one row lit at a time."""
    t = s['headline']; st = Style('GoogleSansFlex-680', 300, 1)
    while st.f.getlength(t) > W - 144:
        st = Style('GoogleSansFlex-680', st.size * .97, 1)
    if st.size < 120:
        raise BrandRuleError('Repeated rows need 1 to 3 short words, like "Enroll Now".')
    n = int((H - 120) // (st.size * 1.17)); step = (H - 144 - st.size * .74) / (n - 1); _, _, hot, *_ = _set(bg)
    dim = {'coral': '#ff8a68', 'teal': '#2b8f8e', 'navy': '#24486a', 'ink': '#24384d'}.get(bg, '#dcd5c8'); fr = []
    for k in range(n):
        im = Image.new('RGB', (W, H), hexrgb(bg)[:3]); d = ImageDraw.Draw(im)
        for j in range(n):
            d.text((72, 72 + st.size * .74 + j * step), t, font=st.f, fill=hexrgb(hot) if j == k else dim, anchor='ls')
        fr.append(np.asarray(im))
    return n * FPS // 2, lambda i: fr[i // (FPS // 2)]


# ---------- hearts ----------
def _line_mask(pts, W, H, sw=14):
    lm = Image.new('L', (W * 2, H * 2), 0); d = ImageDraw.Draw(lm); P = [(a * 2, b * 2) for a, b in pts]
    d.line(P, fill=255, width=sw * 2, joint='curve')
    for a, b in P:
        d.ellipse((a - sw, b - sw, a + sw, b + sw), fill=255)
    return np.asarray(lm.resize((W, H), Image.LANCZOS)).astype(np.float32)[..., None] / 255


def _beat_at(x, mid, u):
    pts = [(x, mid)]; y = mid
    for dx, dy in ((.12, -.22), (.2, .62), (.22, -.9), (.18, .68), (.1, -.18)):
        x += dx * u * .8; y += dy * u; pts.append((x, y))
    return pts


def _heartbeat(s, notes):
    """The heartbeat line draws across at full strength and the logo heart lands and beats. Or the line scrolls."""
    f, (W, H) = _size(s); bg = s.get('bg', 'navy'); tc, acc, hc, *_ = _set(bg); style = _pick(s, 'style', ('draw', 'scroll'), 'heartbeat')
    L = _static(s, f, W, H, bg, 'heartbeat')
    bot = _foot(L, s, f, H); y = SAFE[f][0]
    if not s.get('headline'):
        raise BrandRuleError('This video needs a headline.')
    line_h = 260; sb = Style('MozillaText-460', 46, 1.34, .0125)
    sub = s.get('sub') or ''; sh = ep.measure(sub, sb, W - 144) + 26 if sub else 0
    st = L.fit(s['headline'], 'GoogleSansFlex-680', 128, 1.02, W - 144, bot - y - line_h - 40 - sh, accents=L.accents())
    y += L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc)
    if sub:
        y += 26 + L.text(sub, sb, 72, y + 26, W - 144, tc)
    L.post.alpha_composite(L.txt)
    base = _arr(L.post).astype(np.float32); mid = (y + bot) / 2 + 10; col = _rgb(hc); u = line_h * .8
    if style == 'scroll':
        P = 420; pts = [(-20, mid)]
        for k in range(6):
            pts += _beat_at(k * P + 100, mid, u)
        pts.append((6 * P, mid)); lm = _line_mask(pts, 6 * P, H); n = int(P / 250 * FPS)
        return n, lambda i: _u8(_on(base, lm[:, 60 + int(round(P * i / n)):][:, :W], col))
    hw = 150; hx = W - 72 - hw / 2; end = hx - hw / 2 - 26
    lm = _line_mask([(-20, mid)] + _beat_at(W * .2, mid, u) + _beat_at(W * .52, mid, u) + [(end, mid)], W, H)
    xs = np.arange(W, dtype=np.float32); T = 1.2; N = int((T + 2.4) * FPS); big = heart(hw * 4, hc); drawn = _u8(_on(base, lm, col))

    def frame(i):
        t = i / FPS
        if t < T:
            return _u8(_on(base, lm * (xs <= (t + .1) / T * (end + 20))[None, :, None], col))
        im = Image.fromarray(drawn).convert('RGBA'); z = hw * (1 + .22 * _pump(((t - T) / 1.2) % 1))
        hi = big.resize((int(z), int(z * big.height / big.width)), Image.LANCZOS)
        im.alpha_composite(hi, (int(round(hx - hi.width / 2)), int(round(mid - hi.height / 2)))); return _arr(im)
    return N, frame


def _hearts(s, notes):
    """The brand heart does the moving: beat, float, grid, weeks, spin, hands. With a photo, the photo beats inside it."""
    style = _pick(s, 'style', ('beat', 'float', 'grid', 'weeks', 'spin', 'hands'), 'heart style'); N = int(FPS * 1.2)
    if s.get('photo'):
        if s.get('format', 'feed') != 'feed':
            raise BrandRuleError('A photo inside the heart comes in the feed size (4:5). For a story, use the photo video.')
        spec = {k: v for k, v in s.items() if k not in ('video', 'format', 'loops', 'logo')}
        still, n = make({**spec, 'layout': 'heart_photo'}, None); notes += n
        x0, y0, w, h = 160, 80, 760, 723; box = (x0 - 4, y0 - 4, x0 + w + 4, y0 + h + 4)
        art = still.crop(box); bgc = hexrgb(s.get('bg') or 'navy')[:3]

        def frame(i):  # never larger than the checked post, so no face is cut
            z = .94 + .06 * min(1, _pump(i / N))
            im = Image.new('RGB', still.size, bgc); im.paste(still, (0, 0)); im.paste(bgc, box)
            q = 1 / z; a = art.transform(art.size, Image.AFFINE, (q, 0, art.width / 2 * (1 - q), 0, q, art.height / 2 * (1 - q)),
                                         Image.BICUBIC, fillcolor=bgc)
            im.paste(a, box[:2]); return np.asarray(im)
        return N, frame
    f, (W, H) = _size(s); bg = s.get('bg', {'spin': 'navy', 'weeks': 'navy', 'hands': 'cream'}.get(style, 'coral')); tc, acc, hc, fc, gc, _ = _set(bg)
    if style in ('float', 'hands'):
        base, ty = _head(s, bg, W, H, f, s.get('logo') != 'none'); m = _mask('heart-hands'); k = 1.12 * W / m.width; y = max(ty + 10, H - k * m.height)
        zs = lambda t: 1 - .045 * (1 - _pump(t / 1.2)) if style == 'hands' else 1

        def hands(t):
            z = k * zs(t); return _place(m, W, H, z, (W - z * m.width) / 2, y + (k - z) * m.height)[0]
        if style == 'hands':
            return N, lambda i: _u8(_on(base, hands(i / FPS), _rgb(fc)))
        still = Image.fromarray(_u8(_on(base, hands(0), _rgb(fc)))).convert('RGBA'); r = random.Random(3); n = 4 * FPS; gone = ty + 20
        bits = [(90 + (W - 180) * ((j * .618) % 1), r.random(), heart(r.randint(50, 105), hc), r.random() * 6.3) for j in range(8)]

        def frame(i):
            im = still.copy()
            for x, u0, h, ph in bits:
                u = (u0 + i / n) % 1; yy = H - u * (H - gone); q = min(1, 5 * (1 - u))
                hh = h if q == 1 else h.resize((max(1, int(h.width * q)), max(1, int(h.height * q))), Image.LANCZOS)  # shrinks away, never fades
                im.alpha_composite(hh, (int(x + 26 * math.sin(2 * math.pi * u + ph) - hh.width / 2), max(0, int(yy))))
            return _arr(im)
        return n, frame
    if style == 'grid':
        im = Image.new('RGBA', (W, H), hexrgb(bg)); cols = 5; cell = (W - 100) / cols; rows = int((H - 100) // cell); h = heart(cell * .7, hc); fr = [_arr(im)]
        for j in range(rows * cols):
            im.alpha_composite(h, (int(50 + (j % cols + .5) * cell - h.width / 2), int((H - rows * cell) / 2 + (j // cols + .5) * cell - h.height / 2))); fr.append(_arr(im))
        return 2 * len(fr) + 2 * FPS, lambda i: fr[min(len(fr) - 1, i // 2)]
    L = _static(s, f, W, H, bg, 'hearts'); bot = _foot(L, s, f, H, 'left' if style == 'weeks' else 'center'); top = SAFE[f][0]
    if style == 'weeks':
        s.setdefault('headline', '8 Weeks to CCMA-Ready'); y = top
        st = L.fit(s['headline'], 'GoogleSansFlex-680', 128, 1.02, W - 144, 330, accents=L.accents())
        y += L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc); L.post.alpha_composite(L.txt)
        cell = min((W - 144) / 4, (bot - y - 40) / 2); hi = heart(cell * .74, hc); dim = heart(cell * .74, {'navy': '#3a5570', 'ink': '#33475b'}.get(bg, 'white'))
        if bg not in ('navy', 'ink'):
            dim.putalpha(dim.getchannel('A').point(lambda v: v * 2 // 5))
        at = [(int(72 + (W - 144) / 4 * (j % 4 + .5) - hi.width / 2), int((y + bot) / 2 - cell + (j // 4 + .5) * cell - hi.height / 2)) for j in range(8)]; fr = []
        for c in range(9):
            im = L.post.copy()
            for j, p in enumerate(at):
                im.alpha_composite(hi if j < c else dim, p)
            fr.append(_arr(im))
        per = int(.4 * FPS); return 8 * per + 2 * FPS, lambda i: fr[min(8, i // per + 1)]
    sb = Style('MozillaText-460', 46, 1.34, .0125); sub = s.get('sub') or ''; sh = ep.measure(sub, sb, W - 200) + 26 if sub else 0; hh = 0
    if style == 'spin':  # white words sit on the turning heart
        if hc != 'coral':
            raise BrandRuleError('The spinning heart is coral with white words, on navy, ink, cream, sand or white.')
        if not s.get('headline'):
            raise BrandRuleError('The spinning heart needs a short headline over it.')
        hw = W * .86; cy = top + (bot - top) / 2; big = heart(int(hw), 'coral'); st = L.fit(s['headline'], 'GoogleSansFlex-680', 130, 1.02, hw * .56, hw * .42)
        h = ep.measure(s['headline'], st, hw * .56); L.text(s['headline'], st, W / 2 - hw * .28, cy - h / 2, hw * .56, 'white', align='center'); n = 3 * FPS
        def frame(i):
            a = 2 * math.pi * _sine(i / n / .75); c, d = math.cos(a), math.sin(a); mx, my = big.width / 2, big.height * .46
            im = L.post.copy(); im.alpha_composite(big.transform((W, H), Image.AFFINE, (c, d, mx - c * W / 2 - d * cy, -d, c, my + d * W / 2 - c * cy), Image.BICUBIC))
            im.alpha_composite(L.txt); return _arr(im)
        return n, frame
    if s.get('headline'):
        st = L.fit(s['headline'], 'GoogleSansFlex-680', 104, 1.02, W - 144, (bot - top) * .4, accents=L.accents())
        hh = ep.measure(s['headline'], st, W - 144, L.accents())
        L.text(s['headline'], st, 72, bot - sh - hh, W - 144, tc, L.accents(), acc, 'center', hc)
    if sub:
        L.text(sub, sb, 100, bot - sh + 26, W - 200, tc, align='center')
    L.post.alpha_composite(L.txt)
    room = bot - sh - hh - 50 - top; hw = min(W * .74, room) / 1.08; cy = top + room / 2; big = heart(int(hw * 1.5), hc)

    def frame(i):
        z = hw * (.92 + .16 * _pump(i / N)) / big.width; q = 1 / z; im = L.post.copy()
        im.alpha_composite(big.transform((W, H), Image.AFFINE, (q, 0, big.width / 2 - q * W / 2, 0, q, big.height / 2 - q * cy), Image.BICUBIC))
        return _arr(im)
    return N, frame


# ---------- button ----------
def _button(s, notes):
    """The button pulses, with sparkles around it. It is there from the first frame."""
    f, (W, H) = _size(s); bg = s.get('bg', 'navy'); tc, acc, hc, *_ = _set(bg)
    if not s.get('button') or not s.get('headline'):
        raise BrandRuleError('This video needs a headline and a button.')
    txt = s['button']; s = dict(s, button=None); L = _static(dict(s, button=txt), f, W, H, bg, 'button'); L.s = s; bot = _foot(L, s, f, H); y = SAFE[f][0]
    bs = Style('GoogleSansFlex-700', 54, 1)
    while bs.f.getlength(txt) + 2.8 * bs.size > W - 200:
        bs = Style('GoogleSansFlex-700', bs.size * .95, 1)
        if bs.size < 34:
            raise BrandRuleError('The button text is too long to fit. Shorten it.')
    pw, ph = bs.f.getlength(txt) + 2.8 * bs.size, bs.size * 2.8; sb = Style('MozillaText-460', 46, 1.34, .0125); sub = s.get('sub') or ''
    sh = ep.measure(sub, sb, W - 144) + 26 if sub else 0
    st = L.fit(s['headline'], 'GoogleSansFlex-680', 200 if f == 'story' else 150, 1.02, W - 144, bot - y - ph - sh - 150, accents=L.accents()); h = ep.measure(s['headline'], st, W - 144, L.accents())
    y += (bot - y - h - sh - 70 - ph) / 2
    y += L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc)
    if sub:
        y += 26 + L.text(sub, sb, 72, y + 26, W - 144, tc)
    L.post.alpha_composite(L.txt); cx, cy = 72 + pw / 2, y + 70 + ph / 2
    T = Image.new('RGBA', (W, H), (0, 0, 0, 0)); keep = L.post; L.post = T
    L.button(txt, 72, H - (y + 70) - ph, w=pw, size=bs.size); L.post = keep; T = T.crop((int(cx - pw / 2 - 30), int(cy - ph / 2 - 30), int(cx + pw / 2 + 30), int(cy + ph / 2 + 30)))
    r = random.Random(11); N = int(3.6 * FPS); sp = []
    for k in range(13):  # uneven on purpose: size, place and moment all differ
        side = r.choice('tbrlr'); u = r.random(); d = r.uniform(18, 62)
        X, Y = {'t': (cx + (u - .5) * pw, cy - ph / 2 - d), 'b': (cx + (u - .5) * pw, cy + ph / 2 + d), 'r': (cx + pw / 2 + d, cy + (u - .5) * ph), 'l': (cx - pw / 2 - d * .6, cy + (u - .5) * ph)}[side]
        sp.append((X, Y, r.uniform(12, 40), r.random() * 3.6, r.uniform(.35, .8)))

    def frame(i):
        t = i / FPS; im = L.post.copy(); z = 1 + .05 * _pump((t / 1.2) % 1); b = T.resize((int(T.width * z), int(T.height * z)), Image.LANCZOS)
        im.alpha_composite(b, (int(round(cx - b.width / 2)), int(round(cy - b.height / 2)))); d = ImageDraw.Draw(im)
        for X, Y, R, t0, life in sp:
            u = ((t - t0) % 3.6) / life
            if u < 1:
                a = R * math.sin(math.pi * u)
                d.polygon([(X + (a if j % 2 == 0 else a * .24) * math.sin(j * math.pi / 4), Y - (a if j % 2 == 0 else a * .24) * math.cos(j * math.pi / 4)) for j in range(8)], fill=hexrgb('white' if bg in ('navy', 'ink', 'teal') else 'coral'))
        return _arr(im)
    return N, frame


# ---------- numbers, slides, photos, clips ----------
def _count(s, notes):
    """A number post whose number counts up and stops."""
    lay = s.get('layout') or ('stat_teal' if '$' in str(s.get('number')) else 'stat')
    if lay not in ('stat', 'stat_teal', 'payment', 'price'):
        raise BrandRuleError('A count video uses the stat, stat_teal, payment or price layout.')
    num = str(s.get('number') or ''); m = re.search(r'\d[\d,]*', num)
    if not m:
        raise BrandRuleError('A count video needs a number, like "8" or "$2,500".')
    N = int(m.group().replace(',', '')); steps = min(N, 24)
    if N < 2:
        raise BrandRuleError('A count video needs a number above 1.')
    spec = {k: v for k, v in s.items() if k not in ('video', 'format', 'loops')}

    def still(v):
        t = f'{v:,}' if ',' in m.group() else str(v)
        im, n = make({**spec, 'layout': lay, 'number': num[:m.start()] + t + num[m.end():]}, None)
        return np.asarray(im), n
    last, n = still(N); notes += n
    up = [still(max(1, round(N * k / steps)))[0] for k in range(1, steps)]
    hold = int(FPS * 1.5); per = max(2, round(FPS * 1.4 / max(1, len(up))))
    seq = [last] * hold + [u for u in up for _ in range(per)] + [last] * hold
    return len(seq), lambda i: seq[i]


def _slides(s, notes):
    """Finished posts, one after the next: push, stack up from the bottom, or hard cut."""
    S = [dict(q) for q in s.get('slides') or []]; change = _pick(s, 'change', ('push', 'stack', 'cut'), 'slide change')
    if not 2 <= len(S) <= 6:
        raise BrandRuleError('A slides video has 2 to 6 slides.')
    if s.get('end_logo'):
        for q in S:
            q['logo'] = 'none'
    ims = []
    for q in S:
        im, n = make(q, None); notes += n; ims.append(np.asarray(im))
    if len({a.shape for a in ims}) > 1:
        raise BrandRuleError('Every slide in one video is the same size. Pick layouts of the same size.')
    H, W = ims[0].shape[:2]
    if W != 1080:
        raise BrandRuleError('A slides video uses feed, square or story layouts.')
    sc = []
    for q, a in zip(S, ims):
        w = len(re.findall(r'\S+', ' '.join([str(q.get(k) or '') for k in ('number', 'headline', 'sub', 'body', 'button')] + [str(i) for i in q.get('items') or []])))
        sc.append(dict(dur=min(6, max(1.4, .7 + .24 * w)), draw=lambda t, a=a: a, bg='photo'))
    if s.get('end_logo'):
        sc.append(_end_scene(s.get('end_bg', 'navy'), W, H))
    if sum(x['dur'] for x in sc) > 30:
        notes.append('This loop runs over 30 seconds. Fewer words would hold people better.')
    return _join(sc, change, W, H, notes)


def _photo(s, notes):
    """A photo post whose photo drifts slowly closer and back. The words and logo hold still."""
    lay = s.get('layout') or {'story': 'story', 'square': 'square'}.get(s.get('format'), 'photo')
    if lay not in ('photo', 'photo_top', 'square', 'story'):
        raise BrandRuleError('A photo video uses the photo, photo_top, square or story layout.')
    if s.get('faces') is None:
        raise BrandRuleError('Pass faces=[...] for a photo video ([] only if there are no people), so no face is cut while it moves.')
    spec = {k: v for k, v in s.items() if k not in ('video', 'format', 'loops')}; spec['layout'] = lay
    real = ep.place_photo; err = None
    for Z in (1.08, 1.05, 1.03):
        got = {}

        def grab(fill):
            def fn(path, W, H, *a, **k):
                im, boxes, n = real(path, W, H, *a, **k)
                c = (sum((b[0] + b[2]) / 2 for b in boxes) / len(boxes), sum((b[1] + b[3]) / 2 for b in boxes) / len(boxes)) \
                    if boxes else (W / 2, H * .42)
                at = lambda b, z: [c[j % 2] + (v - c[j % 2]) * z for j, v in enumerate(b)]
                wide = []
                for b in boxes:
                    q = at(b, Z); r = ep._room(q)
                    if r[0] < 0 or r[1] < 0 or r[2] > W or r[3] > H:
                        raise BrandRuleError('The photo has no room to move without crowding a face. Extend the photo first, or make a still post.')
                    wide.append((min(b[0], q[0]), min(b[1], q[1]), max(b[2], q[2]), max(b[3], q[3])))
                got.update(im=im.convert('RGB'), c=c)
                return Image.new('RGBA', (W, H), (fill,) * 3 + (255,)), wide, n  # the post is then checked for the whole move
            return fn
        try:
            ep.place_photo = grab(0); lo, n = make(spec, None)
            ep.place_photo = grab(255); hi, _ = make(spec, None)
            err = None; break
        except BrandRuleError as e:
            err = e
        finally:
            ep.place_photo = real
    if err:
        raise err
    notes += n
    lo, hi = (np.asarray(a).astype(np.float32) for a in (lo, hi)); see = (hi - lo) / 255  # how much photo shows at each pixel
    im, (cx, cy) = got['im'], got['c']; N = 6 * FPS

    def frame(i):
        q = 1 / (1 + (Z - 1) * (1 - math.cos(2 * math.pi * i / N)) / 2)
        ph = im.transform(im.size, Image.AFFINE, (q, 0, cx * (1 - q), 0, q, cy * (1 - q)), Image.BICUBIC)
        return np.clip(lo + np.asarray(ph).astype(np.float32) * see + .5, 0, 255).astype(np.uint8)
    return N, frame


def _clips(s, notes):
    """Real phone clips, hard cut, whole in the frame above an on-brand headline panel."""
    ff = _ffmpeg(); P = s.get('clips') or []; P = [P] if isinstance(P, str) else P; f, (W, H) = _size(s); bg = s.get('bg', 'navy'); tc, acc, hc, *_ = _set(bg)
    if not P or len(P) > 6:
        raise BrandRuleError('Pass clips=[...], 1 to 6 video files.')
    if not ff:
        raise BrandRuleError('This computer cannot read video files.')
    if s.get('talking') is None and any(_probe(p)['sound'] for p in P):
        raise BrandRuleError('These clips have sound. If someone is talking, use the talk video: it keeps their voice and ends on the logo. If nobody is, pass talking=False.')
    if s.get('talking'):
        raise BrandRuleError('Someone is talking, so use the talk video. It keeps their voice and ends on the logo.')
    sec = float(s.get('seconds') or 2)
    if not .8 <= sec <= 15 or sec * len(P) > 60:
        raise BrandRuleError('Each clip runs 0.8 to 15 seconds, and 60 seconds in all.')
    L = _static(s, f, W, H, bg, 'clips'); bot = _foot(L, s, f, H); y = bot
    if s.get('headline'):
        st = L.fit(s['headline'], 'GoogleSansFlex-680', 96, 1.02, W - 144, H * .22, accents=L.accents()); h = ep.measure(s['headline'], st, W - 144, L.accents())
        y = bot - h; L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc); L.post.alpha_composite(L.txt)
    top = int((y - 56) // 2 * 2); base = _arr(L.post).copy(); n = int(sec * FPS); got = []
    for p in P:  # the words never sit on the clip, so they can never cover a face
        vf = f'scale={W}:{top}:force_original_aspect_ratio=decrease,pad={W}:{top}:(ow-iw)/2:(oh-ih)/2:color=0x{"%02x%02x%02x" % tuple(hexrgb(bg)[:3])},setsar=1,fps={FPS}'
        if s.get('crop'):
            vf = f'scale={W}:{top}:force_original_aspect_ratio=increase,crop={W}:{top},setsar=1,fps={FPS}'
        r = subprocess.run([ff, '-v', 'error', '-i', p, '-t', str(sec), '-an', '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
        a = np.frombuffer(r.stdout, np.uint8)
        if r.returncode or a.size < W * top * 3 * 12:
            raise BrandRuleError(f'"{os.path.basename(p)}" could not be read, or is too short.')
        got.append(a[:a.size // (W * top * 3) * W * top * 3].reshape(-1, top, W, 3)[:n])
    plan = [(k, j) for k, g in enumerate(got) for j in range(len(g))]
    if not s.get('crop'):
        notes.append('Clips are shown whole. Pass crop=True to fill the space only after checking that no face is cut.')

    def frame(i):
        k, j = plan[i]; b = base.copy(); b[:top] = got[k][j]; return b
    return len(plan), frame


# ---------- logo and ready-made ----------
def _logo_video(s, notes):
    """The logo alone. Its heart beats, or its lines arrive one at a time."""
    f, (W, H) = _size(s); bg = s.get('bg', 'navy'); style = _pick(s, 'style', ('beat', 'build'), 'logo style'); _set(bg)
    if style == 'build':
        return _join([_end_scene(bg, W, H)], 'cut', W, H, notes)
    w = 860; im, lg = _solid(bg, W, H, w); x, y = (W - lg.width) // 2, (H - lg.height) // 2
    c = {'coral': 'white', 'teal': 'white', 'mint': 'teal'}.get(bg, 'coral')
    hw = w * .0515; hx, hy = x + w * .1615, y + lg.height * .0615  # where the heart sits in the logo files
    big = heart(hw * 4, c); n = int(1.2 * FPS)

    def frame(i):
        z = hw * (1 + .35 * _pump(i / n)); h = big.resize((round(z), round(z * big.height / big.width)), Image.LANCZOS); o = im.copy()
        o.alpha_composite(h, (round(hx - h.width / 2), round(hy - h.height / 2))); return _arr(o)
    return n, frame


READY = {'logo-heart': 'The logo heart grows in', 'elite-rows': 'Rows of Elite slide past', 'heart-wave': 'A wave runs through a field of hearts',
         'stethoscope': 'The stethoscope swings', 'earring': 'A heart earring swings'}


# ---------- the ad: the default for any announcement ----------
def _stack_scene(text, accents, bg, W, H, f):
    """A few words, as big as the frame allows, landing one at a time."""
    tc, acc, *_ = _set(bg); ws = ep.tokens(text, [])[0]; top, bot = SAFE[f]; room = H - top - bot
    if not 1 <= len(ws) <= 4:
        raise BrandRuleError(f'"{text}" is the first beat, so it has 1 to 4 words, like "One Seat Left".')
    size = min(room / len(ws) / .98, 460)
    while max(Style('GoogleSansFlex-680', size, 1).f.getlength(w) for w, _ in ws) > W - 144:
        size *= .97
    st = Style('GoogleSansFlex-680', size, 1); lead = min(room / len(ws), size * .98); y0 = top + (room - lead * len(ws)) / 2 + size * .84
    im = Image.new('RGB', (W, H), hexrgb(bg)[:3]); fr = []; cols = ep.color_map(ep.tokens(text, [])[1], tc, accents, acc)
    for j, (w, i) in enumerate(ws):
        ImageDraw.Draw(im).text((72, y0 + j * lead), w, font=st.f, fill=hexrgb(cols[i]), anchor='ls'); fr.append(np.asarray(im).copy())
    return dict(dur=.34 * len(ws) + 1.0, draw=lambda t: fr[min(len(fr) - 1, max(0, int(t / .34 + 1e-6)))], bg=bg)


def _ad(s, notes):
    """Big words land, figures slide in and the color opens, the button pulses, the logo closes. Something always changes."""
    f, (W, H) = _size(s, 'story'); beats = s.get('beats') or []; figs = s.get('figures') or ['duo', 'jump']; bgs = s.get('bgs') or ['coral', 'teal', 'cream', 'coral']
    figs = [figs] if isinstance(figs, str) else list(figs); acc = s.get('accent') or []; acc = [acc] if isinstance(acc, str) else list(acc)
    if not isinstance(beats, (list, tuple)) or not 2 <= len(beats) <= 4:
        raise BrandRuleError('An ad has beats=[...]: 2 to 4 short phrases, one idea each, like ["One Seat Left", "January 12 Class", "8 Weeks to CCMA-Ready"].')
    if any(len(re.findall(r'\S+', b)) > 6 for b in beats):
        raise BrandRuleError('Each beat of an ad has 6 words or fewer.')
    if len(set(bgs[:len(beats)])) < min(3, len(beats)):
        raise BrandRuleError('Each beat of an ad has its own background color.')
    beats = [no_emoji(b, True) for b in beats]; one = lambda b: [a for a in acc if a.lower() in b.lower()]
    sc = [_stack_scene(beats[0], one(beats[0]), bgs[0], W, H, f)]
    for k, b in enumerate(beats[1:]):
        q = dict(s, headline=b, accent=one(b)); fig = figs[k % len(figs)]; bg = bgs[(k + 1) % len(bgs)]
        if k % 2:
            sc.append(_figure_scene(q, f, W, H, fig, bg, 'trail', 2.4, False)); continue
        sc.append(dict(_figure_scene(q, f, W, H, fig, bg, 'slide', 1.5, False), next='cut'))  # slides in, then the color cuts around it
        sc.append(dict(_figure_scene(q, f, W, H, fig, 'navy' if bg != 'navy' else 'coral', 'still', .6, False), next='cut'))
        sc.append(_figure_scene(q, f, W, H, fig, bg, 'still', .5, False))
    sc[0]['next'] = 'cut'
    if s.get('button'):
        bb = s.get('button_bg', 'navy'); n, fr = _button(dict(s, headline=s.get('headline') or beats[0], accent=one(s.get('headline') or beats[0]), format=f, bg=bb, logo='none', sub=''), notes)
        sc.append(dict(dur=2.4, draw=lambda t: fr(int(round(t * FPS)) % n), bg=bb))
    sc[-1]['next'] = 'cut'
    end = s.get('end_bg', 'cream'); sc.append(dict(_end_scene(end, W, H), dur=1.6, next='cut'))
    return _join(sc, 'heart', W, H, [])


# ---------- people talking: their voice stays, and the logo outro always closes ----------
OUTRO = os.path.join(ep.HERE, 'ready', 'logo-outro.mp4')  # "Line by line" with the rising notes, picked by Theo. 1080 x 1920, 2.4 s
OUTRO_LEN = 2.4
TO709 = 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p'
H264 = ['-c:v', 'libx264', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709',
        '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2', '-movflags', '+faststart']


def _run(cmd):
    r = subprocess.run([_ffmpeg(), '-hide_banner', '-nostdin', '-y'] + cmd, capture_output=True, text=True, errors='replace')
    if r.returncode:
        raise RuntimeError('The video could not be written: ' + r.stderr[-400:])
    return r.stderr


def _probe(path):
    """Size as shown, frames a second, seconds of picture, when the picture starts, and whether there is sound."""
    if not _ffmpeg():
        raise BrandRuleError('This computer cannot read video files.')
    if not os.path.exists(str(path)):
        raise BrandRuleError(f'"{path}" was not found.')
    try:
        log = _run(['-i', str(path), '-map', '0:v:0', '-vf', 'showinfo', '-f', 'null', '-'])
    except RuntimeError:
        raise BrandRuleError(f'"{os.path.basename(path)}" could not be read as a video.')
    t = [float(x) for x in re.findall(r'pts_time:\s*(-?[\d.]+)', log)]; size = re.findall(r' s:(\d+)x(\d+) ', log)
    if len(t) < 2 or not size:
        raise BrandRuleError(f'"{os.path.basename(path)}" has no moving picture.')
    m = re.search(r'Video:.*?([\d.]+) fps', log); fps = float(m.group(1)) if m else 30
    fps = 60 if fps > 45 else 25 if abs(fps - 25) < .3 else 24 if fps < 24.5 else 30
    return dict(w=int(size[-1][0]), h=int(size[-1][1]), fps=fps, start=t[0], length=t[-1] - t[0] + (t[-1] - t[0]) / (len(t) - 1), sound=bool(re.search(r'Stream #0.*Audio:', log.split('Output #0')[0])))


def add_outro(video, out, old_end=None, **look):
    """Puts the logo outro on a finished video of any shape. old_end: the second its old logo ending starts, which is cut off.
    Without it, the outro follows the last frame. Also saves two covers: pass cover_headline, cover_at, faces and any other
    cover option. Returns (path, notes)."""
    bad = [k for k in look if k not in COVER_KEYS + ('cover_2',)]
    if bad:
        raise BrandRuleError(f'add_outro does not take {bad[0]}.')
    return _outro(video, out, old_end, look)


def _outro(video, out, old_end=None, look=None):
    """add_outro without the covers when look is None: a talk video has already made its own."""
    if os.path.abspath(video) == os.path.abspath(out):
        raise BrandRuleError('Save the new video under another name, so the original stays safe.')
    q = _probe(video); W, H, fps = q['w'] // 2 * 2, q['h'] // 2 * 2, q['fps']
    if old_end is not None and not 1 <= float(old_end) <= q['length']:
        raise BrandRuleError(f'old_end is the second the old logo starts, between 1 and {q["length"]:.1f}.')
    n = int(round((float(old_end) if old_end is not None else q['length']) * fps)); cut = n / fps; end = cut + OUTRO_LEN
    z = min(W / 1080, H / 1000); w, h = round(1080 * z / 2) * 2, round(1920 * z / 2) * 2
    cn = [] if look is None else covers(dict(look, video='talk', clips=[video], clip_end=cut), os.path.splitext(out)[0])[1]  # first, so words that are too long stop everything
    if look is not None and not look.get('cover_headline'):
        cn.append('The covers have no words. Pass cover_headline, 1 to 4 words, so people know what the video is about.')
    ink = '0x' + ep.C['ink'].lstrip('#')
    logo = f'scale={w}:{h}:flags=lanczos:in_color_matrix=bt709,format=gbrp,crop={min(w, W)}:{min(h, H)},pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={ink},{TO709}'
    # what plays under the old ending fades out fast, because the notes clash with music. A voice is never faded before the cut
    voice = (f'[0:a]asetpts=PTS-{q["start"]}/TB,aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,'
             f'atrim=end={cut + .35:.4f},afade=t=out:st={cut:.4f}:d=0.35,apad=whole_dur={end:.4f}[m]') if q['sound'] else \
        f'anullsrc=r=48000:cl=stereo,atrim=end={end:.4f}[m]'
    _run(['-i', video, '-i', OUTRO, '-filter_complex',
          f'[0:v]setpts=PTS-STARTPTS,fps={fps},scale={W}:{H}:out_color_matrix=bt709:out_range=tv,tpad=stop_mode=clone:stop_duration=1,trim=end_frame={n},setpts=PTS-STARTPTS,format=yuv420p,setsar=1[a];'
          f'[1:v]fps={fps},{logo},format=yuv420p,setsar=1[b];[a][b]concat=n=2:v=1[v];{voice};'
          f'[1:a]aresample=48000,volume=-2dB,adelay={round(cut * 1000)}:all=1,apad=whole_dur={end:.4f}[n];'
          f'[m][n]amix=2:normalize=0:duration=first,alimiter=limit=.87:level=0,atrim=end={end:.4f}[s]',
          '-map', '[v]', '-map', '[s]', '-r', str(fps), '-crf', '16'] + H264 + [out])
    return out, cn + [f'Ends on the logo outro. {end:.1f} seconds, {W} x {H}.']


def _talk(s, out, notes):
    """Real clips of someone talking, at full length with their own sound, then the logo outro. Always."""
    P = s.get('clips') or []; P = [P] if isinstance(P, str) else list(P); f, (W, H) = _size(s, 'story'); bg = s.get('bg', 'ink'); tc, acc, hc, *_ = _set(bg)
    if not P or len(P) > 6:
        raise BrandRuleError('Pass clips=[...], 1 to 6 video files of someone talking.')
    if s.get('outro') is False or s.get('logo') == 'none':
        raise BrandRuleError('Every video with someone talking ends on the logo.')
    if s.get('music'):
        raise BrandRuleError('No music under a voice here. She can add a quiet song in Instagram.')
    if s.get('sub') or s.get('button'):
        raise BrandRuleError('A talk video has a headline and the person, nothing else. Put the rest in the caption.')
    Q = [_probe(p) for p in P]
    if not any(q['sound'] for q in Q):
        raise BrandRuleError('These clips have no sound, so nobody can be heard. Use the clips video.')
    L = _static(dict(s, logo='none'), f, W, H, bg, 'talk'); top = H
    if s.get('headline'):
        bot = _foot(L, dict(s, logo='none'), f, H); st = L.fit(s['headline'], 'GoogleSansFlex-680', 96, 1.02, W - 144, H * .22, accents=L.accents())
        y = bot - ep.measure(s['headline'], st, W - 144, L.accents()); L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc)
        L.post.alpha_composite(L.txt); top = int((y - 56) // 2 * 2)
    stem = os.path.splitext(out)[0]; back, body = stem + '-back.png', stem + '-body.mp4'; L.post.convert('RGB').save(back)
    cmd, g = ['-loop', '1', '-framerate', '30', '-i', back], []
    for k, (p, q) in enumerate(zip(P, Q), 1):
        cmd += ['-i', p]; d = round(q['length'] * 30) / 30
        fit = f'scale={W}:{top}:force_original_aspect_ratio=increase,crop={W}:{top}' if s.get('crop') else f'scale={W}:{top}:force_original_aspect_ratio=decrease:force_divisible_by=2'
        g.append(f'[0:v]trim=end={d:.4f},setpts=PTS-STARTPTS,{TO709}[p{k}];[{k}:v]setpts=PTS-STARTPTS,fps=30,{fit},scale=out_color_matrix=bt709:out_range=tv,tpad=stop_mode=clone:stop_duration=1[c{k}];'
                 f'[p{k}][c{k}]overlay=(W-w)/2:({top}-h)/2:shortest=0,trim=end={d:.4f},setpts=PTS-STARTPTS,format=yuv420p,setsar=1[v{k}]')
        g.append((f'[{k}:a:0]asetpts=PTS-{q["start"]}/TB,aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,' if q['sound'] else 'anullsrc=r=48000:cl=stereo,')
                 + f'apad=whole_dur={d:.4f},atrim=end={d:.4f}[a{k}]')
    if len(P) > 1:
        g[0] = f'[0:v]split={len(P)}' + ''.join(f'[z{k}]' for k in range(1, len(P) + 1)) + ';' + g[0]
        for k in range(1, len(P) + 1):
            g[2 * k - 2] = g[2 * k - 2].replace('[0:v]trim', f'[z{k}]trim')
    g.append(''.join(f'[v{k}][a{k}]' for k in range(1, len(P) + 1)) + f'concat=n={len(P)}:v=1:a=1[v][a]')
    try:
        _run(cmd + ['-filter_complex', ';'.join(g), '-map', '[v]', '-map', '[a]', '-r', '30', '-crf', '12'] + H264 + [body]); r = _outro(body, out)
    finally:
        for x in (back, body):
            if os.path.exists(x):
                os.remove(x)
    if not s.get('crop'):
        notes.append('The clips are shown whole. Pass crop=True to fill the space only after checking that no face is cut.')
    return out, notes + r[1]


VIDEOS = {'ad': _ad, 'figures': _figures, 'words': _words, 'heartbeat': _heartbeat, 'hearts': _hearts, 'count': _count, 'button': _button,
          'slides': _slides, 'photo': _photo, 'clips': _clips, 'logo': _logo_video}


# ---------- the cover: the one picture people see in the Instagram grid ----------
COVER = (1080, 1920)          # a Reel cover. The grid shows only the middle 1080 x 1440 (3:4), so everything that matters sits there
POST = (1080, 1350)           # the first picture of a still post. The grid trims its sides and shows it at the same scale as a Reel cover
GRID = (240, 1680)            # top and bottom of what the grid shows
COVER_TYPE = 176              # the one type size on every cover. It never shrinks: the words get shorter
COVER_LEAD = .98
COVER_LINES = 3
COVER_WORDS = 4
COVER_TOP = GRID[0] + 64      # words at the top always start here, 72px from the left
COVER_PAD = 140               # clear space under the last line's baseline: to the picture, or to the grid's bottom edge when the words are at the bottom
COVER_OVER = 100              # clear space over the capitals when the words sit under the picture
COVER_FADE = 380              # a cutout melts into its background over this height: clear at the chin, solid behind the words
COVER_SOFT = 600              # a full photo melts into ink over this height. Shorter looks like a band
COVER_ICON = 820              # Instagram's Reel or carousel icon sits past here in the top right corner, so a top line ends before it
FACE = (300, 390)             # a cutout's face, forehead to chin: small to medium
FACE_MAX = 550                # a face in a real photo. Anything bigger is an extreme close-up
HAIR_GAP = 70                 # clear space between the words and someone's hair
HEART_W = 930                 # a heart on a cover, so its sides stay 75px clear
HEART_WORDS = 990             # a heart with only words in it, 45px clear of the sides
HEART_PAD = 28                # the least room between words and the edge of the heart around them
LOOKS = {'top': ('cutout', 'two-colors', 'outline', 'heart-behind', 'heart-pop', 'repeat-word'),  # what a cover of one person picks from by itself,
         'bottom': ('cutout', 'photo', 'heart-pop', 'heart')}                                     # so posts don't all look alike. Never a frame: Theo wants it as a last resort
CUTS = ('cutout', 'two-colors', 'outline', 'repeat-word', 'heart-behind', 'heart-pop')
TRIOS = ('three', 'three-strips')
WORDY = ('words', 'heart-words')


def _cover_words(s, kind):
    """The words on the cover and their accent, from cover_headline or from the post itself."""
    if s.get('cover_headline'):
        t = s['cover_headline']; a = s.get('accent') or []; a = [a] if isinstance(a, str) else list(a)
        return no_emoji(t, True), [x for x in a if x and x.lower() in t.lower()]
    src = (s.get('slides') or [{}])[0] if kind == 'slides' else s; t = src.get('headline') or ''; a = src.get('accent') or []
    a = [a] if isinstance(a, str) else list(a)
    if kind == 'ad' and s.get('beats'):
        t = s['beats'][0]; a = [x for x in a if x.lower() in t.lower()]
    if kind == 'hearts' and s.get('style') == 'weeks' and not t:
        t = 'Just 8 Weeks'
    if src.get('number'):
        t = f"{src['number']} {t}".strip(); a = [str(src['number'])]
    return no_emoji(t, True), a


def _cover_type(text, accents):
    """Refuses words that do not fit at the one cover size. Returns the style and the lines."""
    st = Style('GoogleSansFlex-680', COVER_TYPE, COVER_LEAD); W = COVER[0] - 144
    words = ep.tokens(text, ())[0]  # an accent may run over two lines here
    if words and (max(st.wlen(w[0]) for w in words) > W or len(text.split()) > COVER_WORDS or len(ep.balanced(words, st, W)) > COVER_LINES):
        raise BrandRuleError(f'"{text}" is too long for the cover. Cover type is always {COVER_TYPE}px and never shrinks, so pass a shorter '
                             f'cover_headline: 1 to {COVER_WORDS} short words, like "One Seat Left".')
    return st, ep.balanced(words, st, W) if words else []


def _cover_bg(s, kind):
    bg = s.get('cover_bg') or s.get('bg') or (s.get('bgs') or [None])[0] or \
        {'figures': 'coral', 'ad': 'coral', 'post': 'coral', 'talk': 'ink', 'hearts': {'spin': 'navy', 'weeks': 'navy', 'hands': 'cream'}.get(s.get('style'), 'coral')}.get(kind, 'navy')
    bg = bg if isinstance(bg, str) else bg[0]
    return 'navy' if bg == 'photo' else bg


def _moment(s, k):
    """The clip and the second that cover k shows: cover_at, or a moment inside the clips rather than their first frame."""
    P = [s['clips']] if isinstance(s['clips'], str) else list(s['clips'])
    if s.get('cover_at') is not None:
        return s.get('cover_clip') or P[0], float(s['cover_at'])
    p = P[0] if k == 1 else P[-1]
    return p, (s.get('clip_end') or _probe(p)['length']) * (.25 if k == 1 else .65)


COVER_KEYS = ('cover_headline', 'cover_accent', 'cover_bg', 'cover_figure', 'cover_at', 'cover_clip', 'cover_keep', 'cover_text', 'cover_look', 'cover_stills', 'cover_hearts', 'faces', 'photo', 'art', 'logo_only')


def _second(spec):
    """The same post as a clearly different cover: another color, all-white words in the other place, and another picture. cover_2={...} changes any of it."""
    s = dict(spec); kind = s.get('video') or ('logo' if s.get('logo_only') else 'post'); own = s.pop('cover_2', None) or {}
    bad = [k for k in own if k not in COVER_KEYS]
    if bad:
        raise BrandRuleError(f'cover_2 takes {", ".join(COVER_KEYS)}. It does not take {bad[0]}.')
    if kind == 'ready':
        return dict(logo_only=True, video='logo', bg=own.get('cover_bg') or ('navy' if s.get('name') == 'heart-wave' else 'coral'))
    s['cover_bg'] = {'coral': 'navy', 'navy': 'coral', 'ink': 'coral', 'teal': 'navy'}.get(_cover_bg(s, kind), 'teal'); s['cover_accent'] = []; s['cover_text'] = 'top' if s.get('cover_text') == 'bottom' else 'bottom'
    first = s.get('cover_figure') or s.get('figure') or (s.get('figures') if isinstance(s.get('figures'), str) else (s.get('figures') or [None])[0])
    if kind in ('clips', 'talk') and not first:
        if s.get('faces') and s.get('cover_at') is None:
            raise BrandRuleError('Pass cover_at too: the second in the clip that the face boxes were drawn on.')
        if kind == 'clips' and not s.get('faces') and 'cover_at' not in own:  # face boxes belong to one frame, so with them the same frame is used again
            s['cover_clip'], s['cover_at'] = _moment(dict(s, cover_at=None), 2)
        if 'cover_at' in own:
            s.pop('faces', None)
    elif s.get('photo') or kind == 'slides' and (s.get('slides') or [{}])[0].get('photo'):
        pass  # the same photo again
    else:  # the post's other silhouette when it has one, otherwise hearts, so there are never more than two
        F = s.get('figures') or (['duo'] if kind == 'ad' else ['jump'] if kind == 'figures' else []); F = [F] if isinstance(F, str) else list(F)
        now = first or (F[0] if F else None); more = [f for f in F if f != now]; s.pop('figure', None)
        s['cover_figure'] = more[0] if more else False
        if not more:
            s['art'] = 'heartbeat' if not now and s.get('art') in (None, 'heart') and not (kind == 'heartbeat' or kind == 'hearts' and s.get('style') in ('weeks', 'hands', 'float')) else 'heart'
    s.pop('cover_look', None)  # it picks its own, from the looks with the words in the other place
    if own.get('art') or own.get('photo'):
        s['cover_figure'] = False
    return {**s, **own}


def covers(spec, stem):
    """Two covers to pick from, saved as <stem>-cover-1.png and <stem>-cover-2.png. Returns ([paths], notes)."""
    a = {k: v for k, v in spec.items() if k != 'cover_2'}; P = [f'{stem}-cover-{k}.png' for k in (1, 2)]
    n = cover(a, P[0])[1]
    try:
        m = cover(_second(spec), P[1])[1]
    except BrandRuleError:
        os.remove(P[0]); raise
    check_covers(P)
    return P, list(dict.fromkeys(n + m)) + [f'Two covers to pick from: {P[0]} and {P[1]}']


def _words_at(where, n, st):
    """The top of the first line, and the top and bottom of the picture as the grid shows it. Two places only, both locked."""
    last = (n - 1) * st.line_h() + st.baseline()
    if where == 'top':
        return COVER_TOP, round(COVER_TOP + last + COVER_PAD), GRID[1]
    y = GRID[1] - COVER_PAD - last
    return y, GRID[0], round(y + st.baseline() - .723 * COVER_TYPE - COVER_OVER)


def _fill(src, faces, W, h, keep=1, clear=None, poly=None, big=FACE_MAX, least=0):
    """Crops a photo or frame to W x h with every face whole, with room for the hair and less when it is tight. No face ends up
    bigger than `big`. least: the smallest room to accept, in face-heights. clear: the top and bottom of the part the words and their color leave free. poly: every face
    sits inside this shape. keep: the share of the height to use, from the top, so captions baked into the footage stay out.
    Returns the picture, or None."""
    im = ep._open(src); sw, sh = im.size; F = ep._faces_px(faces, sw, sh); sh = round(sh * keep); im = im.crop((0, 0, sw, sh)); y0, y1 = clear or (0, h)
    for room in [v for v in (.75, ep.FACE_ROOM, .35, .2, .08, 0) if v >= least] if F else (0,):
        best = None
        for z in (1, 1.12, 1.25, 1.4, 1.6):
            k = max(W / sw, h / sh) * z
            if k > 2.3 or F and max(f[3] - f[1] for f in F) * k > big:  # blown up that far, a face turns soft or too close
                break
            cw, ch = W / k, h / k
            for ox in np.linspace(0, sw - cw, 25):
                for oy in np.linspace(0, sh - ch, 25):
                    ok = True
                    for a, b, c, d, cut in F:
                        m = room * (d - b); u = min(m, .3 * (d - b))
                        if cut or a - u < ox or c + u > ox + cw or b - m < oy + y0 / k or d + min(m, .1 * (d - b)) > oy + y1 / k or poly and not all(
                                ep._in_poly(((q - ox) * k, (u - oy) * k), poly) for q in np.linspace(a, c, 7) for u in (b - .12 * (d - b), d)):
                            ok = False; break
                    if not ok:
                        continue
                    cx, cy = (np.mean([(f[0] + f[2]) / 2 for f in F]), np.mean([(f[1] + f[3]) / 2 for f in F])) if F else (sw / 2, sh * .5)
                    off = abs((cx - ox) / cw - .5) + abs(((cy - oy) * k - y0) / (y1 - y0) - (.42 if poly else .56)) + (z - 1) * .3  # a little low, so hair has room
                    if best is None or off < best[0]:
                        best = off, (ox, oy, ox + cw, oy + ch)
        if best:
            return im.convert('RGB').resize((W, h), Image.LANCZOS, box=best[1]).convert('RGBA')
    return None


def _flat(name, W, H):
    return Image.new('RGBA', (W, H), tuple(int(v) for v in _rgb(name)) + (255,))


def _melt(im, back, a, b, up=False):
    """The background melting into a picture between y = a and b. It is solid below b, or above a with up=True."""
    t = np.clip((np.arange(im.height) - a) / (b - a), 0, 1); t = t * t * t * (t * (6 * t - 15) + 10); m = Image.fromarray(np.uint8(255 * (1 - t if up else t))[:, None])
    im.paste(back, (0, 0), m.resize(im.size))


def _shade(im, y0, y1):
    """Darkens a photo behind white words with a soft ink fade, just enough to read. y0, y1: top and bottom of the words."""
    a = _arr(im).astype(np.float32); H = len(a); up = y0 < H / 2
    lum = np.percentile(((a[int(y0):int(y1)] / 255) ** 2.2) @ np.array([.2126, .7152, .0722], np.float32), 92); ink = _rgb('ink')
    for s in np.arange(.4, .95, .05):  # until white words reach a contrast of 4.5
        if 1.05 / ((lum ** (1 / 2.2) * (1 - s) + ink.mean() / 255 * s) ** 2.2 + .05) >= 4.5:
            break
    y = np.arange(H, dtype=np.float32); f = np.clip((y1 + 340 - y) / 340, 0, 1) if up else np.clip((y - y0 + 340) / 340, 0, 1)
    f = (s * f * f * (3 - 2 * f))[:, None, None]
    return Image.fromarray(_u8(a * (1 - f) + ink * f)).convert('RGBA')


class _Person:
    """One person cut out of a photo or frame, placed by the face."""
    def __init__(self, src, faces, keep=1):
        im = ep._open(src).convert('RGB'); F = ep._faces_px(faces, *im.size); im = im.crop((0, 0, im.width, round(im.height * keep)))
        if len(F) != 1 or F[0][4]:
            raise CannotCut('Only one person with a whole face can be cut out.')
        self.im, k = cut_out(im, F[0]); self.x0, self.y0, self.x1, self.y1 = [v * k for v in F[0][:4]]; self.fh = self.y1 - self.y0; self.soft = 2.3 * k * self.fh
        a = np.asarray(self.im)[..., 3] > 90
        if a[:3].any():
            raise CannotCut('The top of the hair is cut off in this picture.')
        l, r = int(max(0, self.x0 - self.fh)), int(self.x1 + self.fh); self.hair = max(0, self.y0 - np.argmax(a[:, l:r].any(1))) / self.fh  # in face-heights
        side = [np.flatnonzero(a[:, c].any(1)) for c in (slice(0, 3), slice(-3, None))]; self.sides = [q[0] if len(q) else a.shape[0] for q in side]; self.a = a

    def box(self, size, cx, chin):
        s = size / self.fh; return s, cx - (self.x0 + self.x1) / 2 * s, chin - self.y1 * s

    def ends(self, size, cx, chin, W):
        """The bottom of the picture, and how far under the chin the camera's own cut through a shoulder starts to show, in face-heights."""
        s, x, y = self.box(size, cx, chin); c = [9]
        if x > 0:
            c.append((self.sides[0] - self.y1) / self.fh)
        if x + self.im.width * s < W:
            c.append((self.sides[1] - self.y1) / self.fh)
        return y + self.im.height * s, min(c)

    def seam(self, size, cx, chin, al):
        """How much of the camera's own cut would show inside the mask al: pixels beside the face, beside the shoulders, and along the bottom."""
        s, x, y = self.box(size, cx, chin); H, W = al.shape; h, w = self.a.shape; up = down = 0; Y = np.round(y + np.arange(h) * s).astype(int); X = np.round(x + np.arange(w) * s).astype(int)
        for c, q in ((2, X[0] + 3), (w - 3, X[-1] - 3)):
            if 0 <= q < W:
                v = Y[self.a[:, c] & (Y >= 0) & (Y < H)]; v = v[al[v, q]]; up += (v < chin + .1 * size).sum() * s; down += (v >= chin + .1 * size).sum() * s
        q = Y[-1]; X = X[(X >= 0) & (X < W)]; return up, down, (al[q, X].sum() * s if q < H else 0)

    def draw(self, W, H, size, cx, chin, soft=0):
        """soft: the camera's cut through a shoulder melts away over this many pixels."""
        s, x, y = self.box(size, cx, chin); L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); q = self.im.resize((round(self.im.width * s), round(self.im.height * s)), Image.LANCZOS)
        if soft:
            u = np.arange(q.width) + .5; g = np.ones(q.width) if x <= 0 else np.clip(u / soft, 0, 1); g = g if x + q.width >= W else np.minimum(g, np.clip((q.width - u) / soft, 0, 1))
            a = np.asarray(q).copy(); a[..., 3] = a[..., 3] * (g * g * (3 - 2 * g)); q = Image.fromarray(a)
        L.paste(q, (round(x), round(y))); return L


def _outlined(L):
    """A clean white line around a cutout, about 15px."""
    a = L.getchannel('A').resize((L.width // 2, L.height // 2)).filter(ImageFilter.GaussianBlur(3)).point(lambda v: 255 if v > 120 else 0)
    a = a.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(1.2)).resize(L.size, Image.LANCZOS); o = _flat('white', *L.size); o.putalpha(a); o.alpha_composite(L); return o


def _tint(bg):
    a, b = _rgb(bg), _rgb('white' if SETS[bg][0] != 'navy' else 'navy'); return tuple(int(v) for v in a + (b - a) * .14)


def cover_moments(video, out='moments.jpg', start=0, end=None, n=18):
    """A sheet of frames with their seconds, for picking the most flattering still of a person. Pass a short start and end to look
    closer around a good one. Returns the path."""
    q = _probe(video); end = min(end or q['length'], q['length'] - .05); T = np.linspace(start, end, n + 2)[1:-1]; w = 300; h = round(w * q['h'] / q['w']); cols = 6
    sheet = Image.new('RGB', (cols * w, -(-n // cols) * (h + 40)), 'white'); d = ImageDraw.Draw(sheet); st = Style('GoogleSansFlex-680', 26, 1)
    for i, at in enumerate(T):
        r = subprocess.run([_ffmpeg(), '-v', 'error', '-ss', f'{at:.3f}', '-i', video, '-frames:v', '1', '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
        x, y = i % cols * w, i // cols * (h + 40)
        if len(r) == w * h * 3:
            sheet.paste(Image.frombytes('RGB', (w, h), r), (x, y)); d.text((x + 8, y + h + 4), f'{at:.2f}', font=st.f, fill=hexrgb('navy'))
    sheet.save(out, quality=88); return out


def cover(spec, out='cover.png'):
    """What the grid shows for a video (1080 x 1920), or the first picture of a still post (1080 x 1350, when spec has no
    'video'). One headline at one fixed size over one picture, and nothing else. Or the big logo alone: {'logo_only': True}."""
    for k in ('cover_size', 'cover_type', 'headline_size'):
        if spec.get(k):
            raise BrandRuleError(f'The type size on a cover is always {COVER_TYPE}px. It cannot be changed.')
    s = ep.friendly(spec); kind = s.get('video') or ('logo' if s.get('logo_only') else 'post'); notes = []; _two(s, kind)
    still = not s.get('video'); H = COVER[1]; side = 36 if still else 0; W = COVER[0] + 2 * side; x0 = 72 + side

    def finish(im, t):
        from PIL.PngImagePlugin import PngInfo
        info = PngInfo(); info.add_text('emp-cover', f'type={t}'); im = im.convert('RGB')
        if still:
            im = im.crop((0, GRID[0], W, GRID[1])).resize(POST, Image.LANCZOS)
        im.save(out, pnginfo=info); return out, notes
    if kind == 'ready':
        a = np.asarray(Image.open(os.path.join(ep.HERE, 'ready', _pick(s, 'name', tuple(READY), 'ready-made loop') + '-cover.png')).convert('RGB'))
        Image.fromarray(a).save(out); return out, ['The cover has no words, like the loop.']
    if s.get('art') and s['art'] not in ('heart', 'heartbeat', 'weeks'):
        raise BrandRuleError('The art on a cover is heart, heartbeat or weeks.')
    bg = _cover_bg(s, kind); tc, ac, hc, fc, gc, _ = _set(bg)
    if s.get('logo_only') and (s.get('headline') or s.get('cover_headline')):
        raise BrandRuleError('A logo goes on a cover only by itself. Take off the words, or take off logo_only.')
    if kind == 'logo':
        im = _solid(bg, W, H, 960 if not s.get('cover_hearts') else 760)[0]
        for x, y, w in ((.14, .195, 150), (.5, .215, 86), (.86, .19, 118), (.28, .3, 74), (.74, .31, 96), (.14, .72, 96), (.4, .7, 124), (.68, .74, 80), (.88, .69, 140), (.24, .83, 118), (.56, .84, 90), (.82, .83, 74)) if s.get('cover_hearts') else ():
            h = heart(w, hc); im.alpha_composite(h, (int(W * x - w / 2), int(H * y - w / 2)))  # hearts around the logo, clear of it and whole in the grid
        return finish(im, 0)
    text, acc = _cover_words(s, kind)
    if s.get('cover_accent') is not None or bg in ('coral', 'teal'):  # all white is the look there. cover_accent=[] makes any cover one color
        acc = s.get('cover_accent') or []; acc = [acc] if isinstance(acc, str) else list(acc)
    st, lines = _cover_type(text, acc)
    if still and not text:
        raise BrandRuleError('A cover needs a headline of 1 to 4 words, or logo_only=True for the big logo alone.')
    if any(s.get(k) for k in ('sub', 'button', 'items', 'body')):
        notes.append('The cover shows only the headline. The rest goes in the video, on the next slide or in the caption.')
    photo = s.get('photo') or ((s.get('slides') or [{}])[0].get('photo') if kind == 'slides' else None)
    faces = s.get('faces') if s.get('photo') else (s.get('slides') or [{}])[0].get('faces')
    fig = None if s.get('cover_figure') is False else s.get('cover_figure') or s.get('figure') or ((s['figures'] if isinstance(s.get('figures'), str) else (s.get('figures') or ['duo' if kind == 'ad' else 'jump'])[0]) if kind in ('figures', 'ad') else
                                    'heart-hands' if kind == 'hearts' and s.get('style') in ('hands', 'float') else None)
    where = _pick(dict(at=s.get('cover_text') or 'top'), 'at', ('top', 'bottom'), 'place for the cover words'); look = s.get('cover_look')
    if look is not None and look not in CUTS + TRIOS + WORDY + ('photo', 'frame', 'heart'):
        raise BrandRuleError(f'A cover look is one of: {", ".join(CUTS + ("photo", "frame", "heart") + TRIOS + WORDY)}.')
    person = photo or kind in ('clips', 'talk')
    if look in WORDY:
        fig = person = None
        if not text or s.get('art'):
            raise BrandRuleError(f'The look {look} is only the words. Pass a cover_headline and no art.')
    elif look and (fig or not person):
        raise BrandRuleError(f'The look {look} needs a photo or a clip of a person, and no figure.')
    if person and not fig and look is None:
        from zlib import crc32
        one = len(faces if photo else s.get('faces') or []) == 1; pool = [q for q in LOOKS[where] if one or q not in CUTS] or ['photo', 'heart']
        pool = [q for q in pool if (q != 'repeat-word' or len(lines) == 1) and (q != 'outline' or bg in ('coral', 'teal', 'navy', 'ink'))]
        look = ('three', 'three-strips')[crc32(text.encode()) % 2] if s.get('cover_stills') else pool[crc32(text.encode()) % len(pool)]
    if where == 'bottom' and (FIGURES.get(fig) in ('portrait', 'hands') or look in ('heart-behind', 'repeat-word')):
        where = 'top'; notes.append('This picture runs off the bottom, so its words stay at the top.')
    if where == 'top' and look == 'three':
        where = 'bottom'
    if look == 'repeat-word' and len(lines) != 1:
        raise BrandRuleError('The repeat-word look takes one short word, like "Autumn".')
    if look == 'two-colors':
        bg = {'teal': 'teal', 'ink': 'ink'}.get(bg, 'navy'); tc, hc = 'white', 'white'
    L = _Lab('cover', {}, W, H, bg); back = L.post.copy()
    if look == 'two-colors':
        _melt(back, _flat('navy' if bg == 'teal' else 'teal', W, H), 300, 1700)
    if text and where == 'top' and look not in WORDY and st.wlen(' '.join(q[0] for q in lines[0])) > COVER_ICON - 72:
        try:
            slim = ep.balanced(ep.tokens(text, ())[0], st, COVER_ICON - 72)
        except BrandRuleError:
            slim = [0] * 9
        if len(slim) <= COVER_LINES and max(st.wlen(' '.join(q[0] for q in ln)) for ln in slim) <= COVER_ICON - 72:
            lines = slim
        elif FIGURES.get(fig) not in ('portrait', 'hands') and look not in ('heart-behind', 'repeat-word', 'outline'):
            where = 'bottom'; notes.append("The first line would reach Instagram's icon in the top right corner, so the words sit at the bottom.")
    y0, top, bot = _words_at(where, len(lines), st) if text else (COVER_TOP, GRID[0] + 64, GRID[1]); ph = bot - top; done = False
    last = y0 + (len(lines) - 1) * st.line_h() + st.baseline() if text else GRID[0] - 30; solid = round(y0 + st.baseline() - 8) if text else H + COVER_FADE; C = COVER[0]
    wx = [x0] * len(lines); wy = [y0 + j * st.line_h() + st.baseline() for j in range(len(lines))]
    if look == 'repeat-word':
        d = ImageDraw.Draw(back)
        for j in range(-1, 11):
            if j:
                d.text((x0, wy[0] + j * st.line_h() * 1.03), text, font=st.f, fill=_tint(bg), anchor='ls')
    if look in WORDY:
        done = True; wx = [(W - st.wlen(' '.join(q[0] for q in ln))) / 2 for ln in lines]; mid0 = 960 + (.723 * COVER_TYPE - (len(lines) - 1) * st.line_h()) / 2
        wy = [mid0 + j * st.line_h() for j in range(len(lines))]; L.post = back.copy()
        if look == 'heart-words':
            wx, wy = _in_heart(L, lines, st, wx, wy, 'cream' if bg == 'coral' else 'coral'); tc = 'navy' if bg == 'coral' else 'white'; acc = []

    def solo(P):
        """One cutout: how big, where, and how its bottom ends. Raises CannotCut when it can't look right."""
        im = back.copy(); bot = where == 'bottom'; hearts = look in ('heart-behind', 'heart-pop'); hi = GRID[0] + 40 if bot else last + HAIR_GAP; hw = 0
        if look == 'heart-pop' and bot:
            hi = GRID[0] + 20
        if hearts:
            hy, hz = (GRID[0] + 90, y0 + st.baseline() - .723 * COVER_TYPE - 70) if bot else (last + 90, GRID[1] - 40); hw = min(HEART_W, (hz - hy) * 47.67 / 45.346)
            hc2 = 'cream' if bg == 'coral' or look == 'heart-pop' and bg == 'teal' else 'coral'
        if look == 'heart-pop':  # the person stands in front of the heart above its middle and inside it below, which hides a tight picture's edges
            best = None
            for w, rise in ((hw, -70), (hw * .9, -70), (hw * .9, 60)):
                m = heart(w, hc2); my = hy + (hz - hy - m.height) * (1 if bot else 0); cy = my + m.height / 2; al = Image.new('L', (W, H), 0); al.paste(m.getchannel('A'), ((W - m.width) // 2, round(my)))
                ImageDraw.Draw(al).rectangle((0, 0, W, cy + rise), fill=255); inside = np.asarray(al) > 128
                for size in range(min(FACE[1] + 40, int(P.soft)), FACE[0] - 41, -10):
                    for q in range(round(cy + 30), round(cy + 131), 20):
                        if q - size * (1 + P.hair) < hi:
                            continue
                        for dx in range(-150, 151, 10):
                            up, down, low = P.seam(size, W / 2 + dx, q, inside)
                            if up > 25 or low > 12:
                                continue
                            c = down * 2 + up * 4 + abs(dx) + abs(q - cy - 90) + (FACE[1] - size) * .6
                            if best is None or c < best[0]:
                                best = c, size, dx, q, m, my, al, down
                if best:
                    break
            if best is None:
                raise CannotCut('This picture is too tight for a cutout.')
            _, size, dx, q, m, my, al, down = best; im.alpha_composite(m, ((W - m.width) // 2, round(my))); A = P.draw(W, H, size, W / 2 + dx, q, 50 if down > 12 else 0)
            A.putalpha(ImageChops.multiply(A.getchannel('A'), al)); im.alpha_composite(A); return im
        if hearts:
            m = heart(hw, hc2); im.alpha_composite(m, ((W - m.width) // 2, round(hy)))
        chin = solid - COVER_FADE + 20 if bot else 1345
        for size in range(min(FACE[1] + (30 if hearts or bot else 0), int(P.soft)), FACE[0] - 41, -10):
            for q in (chin,) if bot else range(chin, 1441, 15):
                if q - size * (1 + P.hair) < hi:
                    continue
                for dx in (0,) if hearts else sorted(range(-130, 131, 10), key=lambda v: abs(v - 40)):
                    cx = W / 2 + (dx if P.x0 + P.x1 < P.im.width * 1.3 else -dx); e, cutoff = P.ends(size, cx, q, W)
                    if bot and e < solid - 100 or e < q + .55 * size or cutoff < (.2 if bot else .4):  # it would end in a hard edge
                        continue
                    A = P.draw(W, H, size, cx, q, 0 if look == 'outline' else 110); im.alpha_composite(_outlined(A) if look == 'outline' else A)
                    if bot:
                        _melt(im, back, solid - COVER_FADE, min(solid, e - 4))
                    elif e < H:  # the picture stops before the cover does, so it fades out
                        _melt(im, back, max(q + 40, e - 300), e - 4)
                    return im
        raise CannotCut('This picture has too little room around the person for a cutout.')

    def trio(PP):
        im = back.copy()
        if look == 'three':
            for P, size, cx, chin in ((PP[0], 300, 250, solid - 350), (PP[1], 300, 845, solid - 350), (PP[2], 330, 545, solid - 270)):
                if chin - size * (1 + P.hair) < GRID[0] + 20:
                    raise CannotCut('The words leave too little room for three pictures.')
                im.alpha_composite(P.draw(W, H, size, cx + side, chin))
            _melt(im, back, solid - 320, solid - 70); return im
        a, b = (last + COVER_PAD - 20, H) if where == 'top' else (0, y0 + st.baseline() - .723 * COVER_TYPE - 90); a, b = round(a), round(b); w = W // 3
        for j, (P, c) in enumerate(zip(PP, [q for q in ('teal', 'cream', 'coral', 'navy') if q != bg])):
            q = _flat(c, w, b - a); chin = 550 if where == 'top' else b - a - 330
            if chin - 272 * (1 + P.hair) < (15 if where == 'top' else GRID[0] + 20):
                raise CannotCut('The words leave too little room for three pictures.')
            A = P.draw(w, b - a, 272, w / 2, chin); e, cutoff = P.ends(272, w / 2, chin, w)
            if cutoff < 9 or e < (min(b, GRID[1]) - a) - 2:
                raise CannotCut('One picture stops too high for a strip.')
            q.alpha_composite(A)
            if e < b - a:
                _melt(q, _flat(c, w, b - a), min(e - 200, GRID[1] - a), e - 4)
            im.paste(q, (j * w, a))
        return im

    def picture(src, boxes, keep=1):
        nonlocal look, tc, ac, hc, back
        if look in CUTS:
            try:
                P = _Person(src(), boxes, keep)
                for look in dict.fromkeys((look, 'heart-pop')):  # a heart hides the edges of a tight picture
                    try:
                        L.post = solo(P); return
                    except CannotCut as e:
                        why = e
            except CannotCut as e:
                why = e
            notes.append(f'{why} The cover uses the real photo instead.'); look = 'photo'; back = _flat(bg, W, H)
        def full():
            nonlocal tc, ac, hc
            f0 = solid - COVER_SOFT + 170; im = _fill(src(), boxes, W, H, keep, (GRID[0] + 10, f0 + 150) if where == 'bottom' else (last + 150, GRID[1] - 20), least=.5 if where == 'bottom' and text else 0)
            if im is None and where == 'bottom' and text:  # behind solid ink nothing shows, so a shorter crop will do
                q = _fill(src(), boxes, W, solid + 170, keep, (GRID[0] + 10, f0 + 150), least=.5); im = _flat('ink', W, H) if q else None
                if q:
                    im.paste(q, (0, 0))
            if im:
                tc, ac, hc = 'white', 'coral', 'white'
                if text and where == 'top':
                    im = _shade(im, y0, y0 + len(lines) * st.line_h())
                elif text:
                    ink = _flat('ink', W, H)
                    for f1 in range(solid + 170, solid - 1, -34):  # a bright photo gets solid ink a little sooner, so the words read
                        q = im.copy(); _melt(q, ink, f0, f1); z = (np.asarray(q)[round(wy[0] - .72 * COVER_TYPE):round(wy[0]), x0:, :3] / 255.) ** 2.2 @ np.array([.2126, .7152, .0722])
                        if 1.05 / (np.percentile(z, 92) + .05) >= 3.5:
                            break
                    im = q
                L.post = im
            return bool(im)

        def hearted():
            hy, hz = (last + 90, GRID[1] - 40) if where == 'top' else (GRID[0] + 40, bot); hw = round(min(HEART_W, (hz - hy) * 47.67 / 45.346)); m = heart(hw, 'white'); bx, by, bw, bh = ep.HEART_BOX
            im = _fill(src(), boxes, m.width, m.height, keep, None, [((x - bx) / bw * m.width, (y - by) / bh * m.height) for x, y in ep.HEART_PTS])
            if im:
                im.putalpha(m.getchannel('A')); L.post = back.copy(); L.post.alpha_composite(im, ((W - m.width) // 2, round(hy + (hz - hy - m.height) / 2)))
            return bool(im)

        if look != 'frame':  # the other looks come first. A frame is the last resort
            first, other = (full, hearted) if look == 'photo' else (hearted, full)
            if first():
                return
            if other():
                notes.append('Filling the cover would crop a face, cover it or bring it too close, so the photo sits in a heart.' if look == 'photo' else 'No crop keeps the face whole inside the heart, so the photo fills the cover.'); return
            if len(boxes) == 1 and not (look == 'photo' and notes and 'real photo instead' in notes[-1]):
                was, look = look, 'heart-pop'
                try:
                    L.post = solo(_Person(src(), boxes, keep)); notes.append('The photo is too tight for that look, so the person stands out of a heart.'); return
                except CannotCut:
                    look = was
            notes.append('LAST RESORT: the photo only works in a rounded frame, which Theo wants to avoid. Try another still or photo with more room around the person first.')
        L.post = back.copy()
        fy, fz = (round(last + 90), GRID[1] - 72) if where == 'top' else (GRID[0] + 56, bot); h = fz - fy
        for big, fw in [(g, v) for g in (450, FACE_MAX) for v in (C - 144, 850, 760, 680)]:  # a tall, close photo gets a narrower frame
            im = _fill(src(), boxes, fw, h, keep, big=big)
            if im:
                break
        if im is None:  # no crop works, so the whole picture is shown
            im = ep._open(src()).convert('RGBA'); im = im.crop((0, 0, im.width, round(im.height * keep))); z = min((C - 144) / im.width, h / im.height); im = im.resize((round(im.width * z), round(im.height * z)), Image.LANCZOS)
            notes.append('No crop keeps every face whole on the cover, so it shows the whole photo.')
        m = Image.new('L', (im.width * 2, im.height * 2)); ImageDraw.Draw(m).rounded_rectangle((0, 0, m.width - 1, m.height - 1), 110, fill=255); im.putalpha(m.resize(im.size, Image.LANCZOS))
        L.post.alpha_composite(im, ((W - im.width) // 2, fy + (h - im.height) // 2))

    def frame_of(clip, at):
        r = subprocess.run([_ffmpeg(), '-v', 'error', '-ss', f'{float(at):.3f}', '-i', clip, '-frames:v', '1', '-f', 'image2pipe', '-c:v', 'png', '-'], capture_output=True).stdout
        if not r:
            raise BrandRuleError(f'There is no picture at {float(at):.2f} seconds in {os.path.basename(clip)}.')
        import io
        return lambda: io.BytesIO(r)
    keep = float(s.get('cover_keep') or 1)
    if person and not fig and look in TRIOS:
        T = s.get('cover_stills') or []; done = True
        if len(T) != 3 or not all(q.get('faces') and (q.get('photo') or q.get('at') is not None) for q in T):
            raise BrandRuleError("The same person three times needs cover_stills: three different good pictures of them, each {'at': seconds, 'faces': [[l,t,r,b]]} or {'photo': file, 'faces': [...]}.")
        try:
            L.post = trio([_Person(q['photo'] if q.get('photo') else frame_of(q.get('clip') or _moment(dict(s, cover_at=q['at']), 1)[0], q['at'])(), q['faces'], float(q.get('keep') or keep)) for q in T])
        except CannotCut as e:
            raise BrandRuleError(f'Three pictures do not work here. {e} Pick another cover_look.')
    elif photo and not fig:
        done = True
        if faces is None:
            notes.append('No face boxes were given, so faces were not checked. Pass faces=[...] (see BRAND_RULES 7).')
        picture(lambda: photo, faces or [], keep)
    elif person and not fig:
        if kind == 'talk' and s.get('cover_at') is None:
            raise BrandRuleError('Pick the most flattering still for the cover: open cover_moments(video), then pass cover_at (seconds) and faces for that frame. Never a face caught mid-word.')
        done = True
        if not s.get('faces'):
            notes.append('No face boxes were given, so faces were not checked. Pass cover_at=seconds for a good moment and faces=[...] for that frame.')
        picture(frame_of(*_moment(s, 1)), s.get('faces') or [], keep)
    if fig:
        m = _mask(fig); how = FIGURES[fig]
        m = m.crop((0, 0, m.width, int(m.height * .88))) if fig == 'syringe' else m.crop((0, -int(m.height * .07), m.width, m.height)) if fig == 'jump' else m  # hides the cut sleeve, and air under the words
        if how == 'whole':
            k = min((COVER[0] - 144) / m.width, (ph - 50) / m.height); y = bot - (50 if where == 'top' else 0) - k * m.height
        else:  # runs off the bottom of the whole cover, so the grid crop cannot leave a gap under it
            k = (1.12 * W if how == 'hands' else COVER[0] - 2 * GAP) / m.width; y = max(top, (GRID[1] if still else H) - k * m.height)
        r, g = _place(m, W, H, k, (W - k * m.width) / 2, y); a = _arr(L.post).astype(np.float32)
        L.post = Image.fromarray(_u8(_on(_on(a, r, _rgb(fc)), g, _rgb(gc)))).convert('RGBA'); done = True
    mid = top + ph / 2 - 20
    if not done and (kind == 'heartbeat' and not s.get('art') or s.get('art') == 'heartbeat'):
        hw = 190; hx = W - x0 - hw / 2; e = hx - hw / 2 - 28; u = 290
        lm = _line_mask([(-20, mid)] + _beat_at(W * .14, mid, u) + _beat_at(W * .47, mid, u) + [(e, mid)], W, H, 18)
        L.post = Image.fromarray(_u8(_on(_arr(L.post).astype(np.float32), lm, _rgb(hc)))).convert('RGBA'); h = heart(hw, hc)
        L.post.alpha_composite(h, (int(hx - hw / 2), int(mid - h.height / 2)))
    elif not done and kind == 'hearts' and s.get('style') == 'grid' and not text and not s.get('art'):
        h = heart(137, hc)  # rows centered on what the grid shows, so no row is sliced
        for j in range(45):
            L.post.alpha_composite(h, (int(50 + (j % 5 + .5) * 196 - 68), int(960 + (j // 5 - 4) * 196 - h.height / 2)))
    elif not done and (kind == 'hearts' and s.get('style') == 'weeks' and not s.get('art') or s.get('art') == 'weeks'):
        h = heart(176, hc)
        for j in range(8):
            L.post.alpha_composite(h, (int(x0 + 234 * (j % 4 + .5) - 88), int(mid - 234 + 234 * (j // 4 + .5) - h.height / 2)))
    elif not done:
        w = min(740, (ph - 110) * 47.67 / 45.346); h = heart(w, hc); L.post.alpha_composite(h, (int((W - w) / 2), int(mid - h.height / 2)))
    if text:
        cols = ep.color_map(ep.tokens(text, ())[1], tc, acc, ac)
        for x, y, ln in zip(wx, wy, lines):
            ep.draw_words(L.txt, ln, st, x, y, cols, hc)
        _check_cover(L.txt, lines, wx, wy)
    L.post.alpha_composite(L.txt)
    return finish(L.post, COVER_TYPE if text else 0)


def post(first, slides=(), out='post.png'):
    """A still Instagram post: two covers to pick from, then any slides with details (4:5 make() specs). Returns (paths, notes)."""
    stem = os.path.splitext(out)[0]
    if first.get('video'):
        raise BrandRuleError('post() makes still posts. Use make_video() for a video.')
    if len(slides) > 19:
        raise BrandRuleError('Instagram takes 20 pictures in one post.')
    paths, notes = covers(first, stem)
    for k, q in enumerate(slides):
        im, n = make(q, None); notes += n
        if im.size != POST:
            raise BrandRuleError('Every slide in a post is 4:5. Pick a 1080 x 1350 layout.')
        p = f'{stem}-{k + 2}.png'; im.save(p); paths.append(p)
    return paths, notes


def _in_heart(L, lines, st, wx, wy, color):
    """Draws the big heart and moves the words inside it to where they are farthest from its edge."""
    W, H = L.post.size; h = heart(HEART_WORDS, color); L.post.alpha_composite(h, ((W - h.width) // 2, 960 - h.height // 2)); d = 4
    t = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    for x, y, ln in zip(wx, wy, lines):
        ep.draw_words(t, ln, st, x, y, ['white'] * 999, 'white')
    m = Image.new('L', (W, H)); m.paste(h.getchannel('A'), ((W - h.width) // 2, 960 - h.height // 2)); m = m.resize((W // d, H // d)).point(lambda v: 255 if v > 250 else 0)
    ty, tx = np.nonzero(np.asarray(t.getchannel('A').resize((W // d, H // d), Image.BOX)) > 0)
    for pad in range(80, HEART_PAD - 1, -4):
        a = np.asarray(m.filter(ImageFilter.MinFilter(2 * (pad // d) + 1))) > 0; fit = [(abs(x) + abs(y), x, y) for x in range(-15, 16) for y in range(-60, 61) if a[ty + y, tx + x].all()]
        if fit:
            _, x, y = min(fit); return [v + x * d for v in wx], [v + y * d for v in wy]
    raise BrandRuleError('These words would touch the edge of the heart. Use fewer or shorter words, like "Why Us?", or another cover_look.')


def _check_cover(txt, lines, wx, wy):
    """Draws the words again at the locked size and compares pixels, so no other size can ever be handed over."""
    lock = Style('GoogleSansFlex-680', COVER_TYPE, COVER_LEAD); ref = Image.new('RGBA', txt.size, (0, 0, 0, 0))
    for x, y, ln in zip(wx, wy, lines):
        ep.draw_words(ref, ln, lock, x, y, ['white'] * 999, 'white')
    a, b = (np.asarray(i)[..., 3] > 100 for i in (txt, ref)); box = txt.getbbox()
    if not box or (a != b).mean() > .0005 or box[0] < 60 or box[2] > txt.width - 52 or box[1] < GRID[0] or box[3] > GRID[1]:
        raise BrandRuleError(f'The cover failed its type check: every cover uses {COVER_TYPE}px type inside what the grid shows.')


def check_covers(paths):
    """Checks finished covers together. Raises if any one was not made at the one cover size."""
    for p in paths:
        im = Image.open(p); t = (getattr(im, 'text', None) or {}).get('emp-cover')
        if not (im.size in (COVER, POST) and t in (f'type={COVER_TYPE}', 'type=0') or im.size == (1080, 1440)):
            raise BrandRuleError(f'{os.path.basename(p)} is not a cover made at {COVER_TYPE}px type. Build it again with cover().')
    return True


# ---------- writing the file ----------
def _ffmpeg():
    p = shutil.which('ffmpeg')
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def make_video(spec, out='loop.mp4'):
    """Build one loop. spec: dict with 'video' (see VIDEOS). Returns (path, notes)."""
    kind = spec.get('video')
    if kind == 'ready':
        name = _pick(spec, 'name', tuple(READY), 'ready-made loop'); out = os.path.splitext(out)[0] + '.mp4'
        shutil.copyfile(os.path.join(ep.HERE, 'ready', name + '.mp4'), out); _, cn = covers(spec, os.path.splitext(out)[0])
        return out, [f'{READY[name]}. 1080 x 1350, silent.'] + cn
    if kind not in VIDEOS and kind != 'talk':
        raise BrandRuleError(f'Unknown video "{kind}". Use one of: {", ".join(VIDEOS)}, talk, ready.')
    notes = []; s = _clean(ep.friendly(spec), notes); _two(s, kind)
    _, cn = covers(s, os.path.splitext(out)[0])  # first, so words that break the cover size stop everything
    if kind == 'talk':
        out = os.path.splitext(out)[0] + '.mp4'; _, tn = _talk(s, out, notes); q = _probe(out); sheet = None
        for k in range(6):  # five moments, then the logo it ends on
            at = q['length'] - .3 if k == 5 else (q['length'] - OUTRO_LEN) * (k + .5) / 5; _run(['-ss', f'{at:.3f}', '-i', out, '-frames:v', '1', out[:-4] + '-f.png'])
            im = Image.open(out[:-4] + '-f.png').convert('RGB'); im = im.resize((300, round(300 * im.height / im.width)), Image.LANCZOS)
            sheet = sheet or Image.new('RGB', (1800, im.height)); sheet.paste(im, (k * 300, 0))
        os.remove(out[:-4] + '-f.png'); sheet.save(out[:-4] + '-check.jpg', quality=88)
        return out, tn + cn
    n, frame = VIDEOS[kind](s, notes); notes += cn
    build = kind == 'words' and s.get('style') not in ('giant', 'swap', 'roll', 'blink', 'rows') or (kind, s.get('style')) in (('hearts', 'grid'), ('logo', 'build'))
    if build and not s.get('end_logo'):  # open on the finished frame, so the cover is never blank
        show = frame; frame = lambda i: show((i - 21) % n)
    if s.get('confetti'):
        if kind not in ('figures', 'words'):
            raise BrandRuleError('Confetti goes on a figures or words video.')
        h0, w0 = frame(0).shape[:2]; frame = _confetti(frame, n, w0, h0)
    stem, ext = os.path.splitext(out); ff = _ffmpeg()
    if ext.lower() != '.gif' and not ff:
        out = stem + '.gif'; ext = '.gif'
        notes.append('This computer has no video encoder, so this is a GIF. Instagram needs an MP4.')
    first = frame(0); H, W = first.shape[:2]
    pick = {round(k * n / 6): k for k in range(6)}
    small = lambda i: np.asarray(Image.fromarray(frame(i)).resize((108, round(108 * H / W)), Image.BOX)).astype(int)
    still = small(0); moved = max((np.abs(small(round(k * n / 12) % n) - still).max(2) > 24).mean() for k in range(1, 12))
    if moved < .15:
        notes.append(f'QUIET: only {moved:.0%} of the frame ever changes, so this reads as a still post. If she asked for a video, make an ad instead.')
    sheet = Image.new('RGB', (6 * 300, round(300 * H / W)))
    # Instagram wants 3 seconds or more, so short loops repeat inside the file
    loops = max(1, int(spec.get('loops') or math.ceil(6 * FPS / n)))
    if ext.lower() == '.gif':
        g = []
        for i in range(0, n, 2):
            a = Image.fromarray(frame(i)); g.append(a.resize((540, round(540 * H / W)), Image.LANCZOS))
        for t, k in pick.items():
            sheet.paste(g[min(t // 2, len(g) - 1)].resize((300, sheet.height)), (k * 300, 0))
        pal = Image.new('RGB', (540 * len(g[::max(1, len(g) // 8)]), g[0].height))
        for k, a in enumerate(g[::max(1, len(g) // 8)]):
            pal.paste(a, (540 * k, 0))
        pal = pal.quantize(255); g = [a.quantize(palette=pal, dither=0) for a in g]
        g[0].save(out, save_all=True, append_images=g[1:], duration=[70, 70, 60] * (len(g) // 3) + [70] * (len(g) % 3), loop=0, optimize=False)
    else:
        one = stem + '-one.mp4' if loops > 1 else out
        cmd = [ff, '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
               '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-crf', '17', '-preset', 'medium',
               '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-movflags', '+faststart', one]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for i in range(n):
                a = frame(i)
                if i in pick:
                    sheet.paste(Image.fromarray(a).resize((300, sheet.height), Image.LANCZOS), (pick[i] * 300, 0))
                p.stdin.write(a.tobytes())
            p.stdin.close()
        except BrokenPipeError:
            pass
        msg = p.stderr.read().decode()
        if p.wait():
            raise RuntimeError('The video could not be written: ' + msg[-400:])
        if loops > 1:
            subprocess.run([ff, '-y', '-loglevel', 'error', '-stream_loop', str(loops - 1), '-i', one, '-c', 'copy',
                            '-movflags', '+faststart', out], check=True)
            os.remove(one)
    if s.get('music') and ext.lower() != '.gif':
        if not os.path.exists(str(s['music'])):
            raise BrandRuleError('The music file was not found.')
        tmp = stem + '-music.mp4'; end = n * loops / FPS
        subprocess.run([ff, '-y', '-loglevel', 'error', '-i', out, '-stream_loop', '-1', '-i', s['music'], '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac',
                        '-b:a', '192k', '-af', f'afade=t=out:st={max(0, end - .6):.2f}:d=0.6', '-t', f'{end:.3f}', '-movflags', '+faststart', tmp], check=True)
        os.replace(tmp, out)
    sheet.save(stem + '-check.jpg', quality=88)
    if ext.lower() == '.gif':
        loops, W, H = 1, 540, round(540 * H / W)
    notes.append(f'{n * loops / FPS:.1f} seconds, {W} x {H}, {"with music" if s.get("music") and ext.lower() != ".gif" else "silent"}.')
    return out, notes


if __name__ == '__main__':
    import sys, json
    if sys.argv[1] == '--outro':  # finished video, new file, and the second its old logo starts (if it has one)
        print(*add_outro(sys.argv[2], sys.argv[3], *map(float, sys.argv[4:5])), sep='\n'); sys.exit()
    print(*make_video(json.load(open(sys.argv[1])), sys.argv[2] if len(sys.argv) > 2 else 'loop.mp4'), sep='\n')
