"""
EMP video maker: short, silent, seamless loops that follow the same brand rules as emp_post.py.

    from emp_video import make_video, VIDEOS
    path, notes = make_video({'video': 'dance', 'headline': 'Your New Career Starts in 8 Weeks!', 'accent': '8 Weeks'},
                             '/mnt/data/loop.mp4')

Name the file .mp4 (Instagram, Facebook, TikTok) or .gif (texts, email). A check sheet with six frames is saved next to
it as <name>-check.jpg. A broken brand rule raises BrandRuleError with the rule in plain words.
"""
import os, re, math, shutil, subprocess
import numpy as np
from PIL import Image, ImageDraw
import emp_post as ep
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

# figure: how it sits. width (share of the frame), move. 'free' figures stand whole in the frame; the rest run off the edges
FIGURES = {
    'jump':       dict(free=True, move='jump'),
    'duo':        dict(free=True, move='sway'),
    'curly-hair': dict(w=.92, move='sway'),
    'afro-puffs': dict(w=1.06, move='sway'),
    'braids':     dict(w=1.16, move='sway'),
    'syringe':    dict(w=.92, move='nod'),
    'listening':  dict(w=1.08, move='nod', side='right'),
    'heart-hands': dict(w=1.12, move='beat'),
}


# ---------- shared pieces ----------
def _set(bg):
    if bg not in SETS:
        raise BrandRuleError(f'"{bg}" is not a video background. Use one of: {", ".join(SETS)}.')
    return SETS[bg]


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
    if isinstance(a, (list, tuple)) and len(a) > 2:
        raise BrandRuleError('At most two accent phrases in one headline.')
    return s


def _logo(version, width):
    return ep._logo(dict(logo_version=version, logo_width=width, logo='bare', card_border=False, card_shadow=False))[0]


def _mask(name):
    if name not in FIGURES:
        raise BrandRuleError(f'Unknown figure "{name}". Use one of: {", ".join(FIGURES)}. Never draw a new one.')
    return Image.open(os.path.join(ep.HERE, 'figures', name + '.png')).convert('RGB')


def _pump(p):
    """One heartbeat (lub-dub) over p = 0..1. 0 at rest, 1 at the top of the beat."""
    return math.exp(-((p - .16) / .055) ** 2) + .55 * math.exp(-((p - .38) / .06) ** 2)


# ---------- the videos: each returns (frame count, function that draws frame i) ----------
def _dance(s, notes):
    """Silhouettes moving on flat color. The color and the figure change on the beat."""
    f, (W, H) = _size(s)
    top, bottom = SAFE[f]
    figs = s.get('figures') or ['jump', 'curly-hair', 'duo', 'afro-puffs']
    bgs = s.get('bgs') or ['coral', 'teal', 'navy', 'cream']
    figs = [figs] if isinstance(figs, str) else list(figs); bgs = [bgs] if isinstance(bgs, str) else list(bgs)
    n = max(len(figs), len(bgs))
    if n > 8:
        raise BrandRuleError('At most 8 figures or colors in one loop.')
    if n == 1:
        n = 2
    shots, cache = [], {}
    for k in range(n):
        fig, bg = figs[k % len(figs)], bgs[k % len(bgs)]
        if (fig, bg) not in cache:
            cache[fig, bg] = _dance_shot(s, f, W, H, top, bottom, fig, bg)
        shots.append(cache[fig, bg])
    shot = FPS  # one second each, two beats: calm, and far below the flashing limit

    def frame(i):
        k, j = divmod(i, shot)
        return shots[k](j / shot)
    return n * shot, frame


def _dance_shot(s, f, W, H, top, bottom, fig, bg):
    tc, acc, hc, fc, gc, lv = _set(bg)
    L = _Lab('dance', s, W, H, bg)
    y = top
    if s.get('logo') != 'none':
        lg = _logo(lv, 308); L.post.alpha_composite(lg, (72, y)); y += lg.height + 44
    if s.get('headline'):
        st = L.fit(s['headline'], 'GoogleSansFlex-680', 104, 1.02, W - 144, 330, accents=L.accents())
        y += L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc) + 36
    L.post.alpha_composite(L.txt)
    base = np.asarray(L.post.convert('RGB')).astype(np.float32)
    text_bottom = y

    m = _mask(fig); p = FIGURES[fig]
    room = H - text_bottom
    if p.get('free'):
        h = room - 40 - (80 if p['move'] == 'jump' else 30); w = h * m.width / m.height
        if w > W - 100:
            w = W - 100; h = w * m.height / m.width
        x0, y0 = (W - w) / 2, H - 40 - h
    else:
        w = W * p['w']; h = w * m.height / m.width
        if h < room * .8 and fig != 'heart-hands':  # tall frames: let the figure fill the space
            w *= room * .8 / h; h = room * .8
        y0 = max(H - h + 30, text_bottom + 20)  # short frames: let it run off the bottom, never into the text
        x0 = W - w + 30 if p.get('side') == 'right' else (W - w) / 2
    fcol, gcol = (np.array(hexrgb(c)[:3], np.float32) for c in (fc, gc))
    k = w / m.width
    foot = y0 + h

    def draw(t):
        sx, sy, sh, dy = 1.0, 1.0, 0.0, 0.0
        beat = abs(math.sin(2 * math.pi * t))  # two bounces a second
        if p['move'] == 'jump':
            dy = -80 * 4 * t * (1 - t); sh = .03 * math.sin(2 * math.pi * t)
            land = math.exp(-(min(t, 1 - t) / .05) ** 2); sy = 1 - .035 * land; sx = 1 + .02 * land
        elif p['move'] == 'sway':
            sh = .05 * math.sin(2 * math.pi * t); sy = 1 - .022 * (1 - beat)
        elif p['move'] == 'nod':
            sh = .018 * math.sin(2 * math.pi * t); sy = 1 - .008 * (1 - beat)
        else:
            sx = sy = 1 - .05 * (1 - min(1, _pump(t)))
        cx = x0 + w / 2
        # frame pixel (X, Y) -> figure pixel; the bottom edge stays put and the top leans
        a = 1 / (k * sx); e = 1 / (k * sy)
        b = sh / (k * sx)
        c = (-(cx + sh * (foot + dy))) / (k * sx) + m.width / 2
        g = m.height - (foot + dy) * e
        fm = np.asarray(m.transform((W, H), Image.AFFINE, (a, b, c, 0, e, g), Image.BICUBIC)).astype(np.float32) / 255
        r, gr = fm[..., :1], fm[..., 1:2]
        return np.clip(base * (1 - np.clip(r + gr, 0, 1)) + fcol * r + gcol * gr, 0, 255).astype(np.uint8)
    return draw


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


def _heartbeat(s, notes):
    """A heartbeat line runs across the frame and the logo heart at its end beats."""
    f, (W, H) = _size(s); bg = s.get('bg', 'navy'); tc, acc, hc, *_ = _set(bg)
    L = _static(s, f, W, H, bg, 'heartbeat')
    bot = _foot(L, s, f, H); y = SAFE[f][0]
    if not s.get('headline'):
        raise BrandRuleError('This video needs a headline.')
    line_h = 260
    sb = Style('MozillaText-460', 46, 1.34, .0125)
    sub = s.get('sub') or ''; sh = ep.measure(sub, sb, W - 144) + 26 if sub else 0
    room = bot - y - line_h - 40 - sh
    st = L.fit(s['headline'], 'GoogleSansFlex-680', 128, 1.02, W - 144, room, accents=L.accents())
    y += L.text(s['headline'], st, 72, y, W - 144, tc, L.accents(), acc, hc=hc)
    if sub:
        y += 26 + L.text(sub, sb, 72, y + 26, W - 144, tc)
    L.post.alpha_composite(L.txt)
    base = np.asarray(L.post.convert('RGB')).astype(np.float32)
    mid = (y + bot) / 2 + 10
    hw = 150; hx = W - 72 - hw / 2; end = hx - hw / 2 - 26
    # the line, once; the sweep is a mask over it
    pts = [(-20, mid)]
    for cx in (W * .2, W * .52):
        x = cx; yy = mid; pts.append((x, yy)); u = line_h * .8
        for dx, dy in ((.12, -.22), (.2, .62), (.22, -.9), (.18, .68), (.1, -.18)):
            x += dx * u * .8; yy += dy * u; pts.append((x, yy))
    pts.append((end, mid))
    lm = Image.new('L', (W * 2, H * 2), 0); d = ImageDraw.Draw(lm); sw = 14
    P = [(a * 2, b * 2) for a, b in pts]; d.line(P, fill=255, width=sw * 2, joint='curve')
    for a, b in P:
        d.ellipse((a - sw, b - sw, a + sw, b + sw), fill=255)
    line = np.asarray(lm.resize((W, H), Image.LANCZOS)).astype(np.float32)[..., None] / 255
    col = np.array(hexrgb(hc)[:3], np.float32); xs = np.arange(W, dtype=np.float32)
    N = 2 * FPS; big = heart(hw * 4, hc)

    def frame(i):
        t = i / N
        head = ((t + .5) % 1) * (end + 80)
        behind = (head - xs) % (end + 80)  # how long ago the light passed here
        al = np.clip(1.15 - behind / (end * .95), .16, 1) * np.where(xs <= head, 1, np.clip((xs - head) / 70, 0, 1))
        a = line * al[None, :, None]
        im = Image.fromarray(np.clip(base * (1 - a) + col * a, 0, 255).astype(np.uint8)).convert('RGBA')
        z = hw * (1 + .22 * _pump(((t + .5 + .12) % 1)))
        hi = big.resize((int(z), int(z * big.height / big.width)), Image.LANCZOS)
        im.alpha_composite(hi, (int(round(hx - hi.width / 2)), int(round(mid - hi.height / 2))))
        return np.asarray(im.convert('RGB'))
    return N, frame


def _pulse(s, notes):
    """The logo heart beats, big, over a short headline. With a photo, the photo is inside the heart."""
    N = int(FPS * 1.2)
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
    f, (W, H) = _size(s); bg = s.get('bg', 'coral'); tc, acc, hc, *_ = _set(bg)
    L = _static(s, f, W, H, bg, 'pulse')
    bot = _foot(L, s, f, H, 'center'); top = SAFE[f][0]
    sb = Style('MozillaText-460', 46, 1.34, .0125)
    sub = s.get('sub') or ''; sh = ep.measure(sub, sb, W - 200) + 26 if sub else 0
    hh = 0
    if s.get('headline'):
        st = L.fit(s['headline'], 'GoogleSansFlex-680', 104, 1.02, W - 144, (bot - top) * .4, accents=L.accents())
        hh = ep.measure(s['headline'], st, W - 144, L.accents())
        L.text(s['headline'], st, 72, bot - sh - hh, W - 144, tc, L.accents(), acc, 'center', hc)
    if sub:
        L.text(sub, sb, 100, bot - sh + 26, W - 200, tc, align='center')
    L.post.alpha_composite(L.txt)
    room = bot - sh - hh - 50 - top
    hw = min(W * .74, room / 1.0) / 1.08; cy = top + room / 2; big = heart(int(hw * 1.5), hc)

    def frame(i):
        z = hw * (.92 + .16 * min(1, _pump(i / N))) / big.width; q = 1 / z
        im = L.post.copy()
        im.alpha_composite(big.transform((W, H), Image.AFFINE, (q, 0, big.width / 2 - q * W / 2, 0, q, big.height / 2 - q * cy), Image.BICUBIC))
        return np.asarray(im.convert('RGB'))
    return N, frame


def _count(s, notes):
    """A number post whose number counts up and stops."""
    lay = s.get('layout', 'stat')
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
    """Finished posts that push from one to the next: facts, a list, a review and its call to action."""
    S = s.get('slides') or []
    if not 2 <= len(S) <= 6:
        raise BrandRuleError('A slides video has 2 to 6 slides.')
    ims = []
    for q in S:
        im, n = make(q, None); notes += n; ims.append(np.asarray(im))
    if len({a.shape for a in ims}) > 1:
        raise BrandRuleError('Every slide in one video is the same size. Pick layouts of the same size.')
    if ims[0].shape[1] != 1080:
        raise BrandRuleError('A slides video uses feed, square or story layouts.')
    words = [len(re.findall(r'\S+', ' '.join([str(q.get(k) or '') for k in ('number', 'headline', 'sub', 'body', 'button')] +
                                             [str(i) for i in q.get('items') or []]))) for q in S]
    hold = [int(FPS * min(6, max(1.4, .7 + .24 * w))) for w in words]; mv = 14; W = 1080
    if sum(hold) > 30 * FPS:
        notes.append('This loop runs over 30 seconds. Fewer words would hold people better.')
    plan = [(k, j) for k in range(len(S)) for j in range(hold[k] + mv)]

    def frame(i):
        k, j = plan[i]
        if j < hold[k]:
            return ims[k]
        t = (j - hold[k] + 1) / (mv + 1); x = int(round(W * (4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2)))
        return np.concatenate([ims[k][:, x:], ims[(k + 1) % len(S)][:, :x]], 1)
    return len(plan), frame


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


VIDEOS = {'dance': _dance, 'heartbeat': _heartbeat, 'pulse': _pulse, 'count': _count, 'slides': _slides, 'photo': _photo}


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
    if kind not in VIDEOS:
        raise BrandRuleError(f'Unknown video "{kind}". Use one of: {", ".join(VIDEOS)}.')
    notes = []; s = _clean(spec, notes); n, frame = VIDEOS[kind](s, notes)
    stem, ext = os.path.splitext(out); ff = _ffmpeg()
    if ext.lower() != '.gif' and not ff:
        out = stem + '.gif'; ext = '.gif'
        notes.append('This computer has no video encoder, so this is a GIF. Instagram needs an MP4.')
    first = frame(0); H, W = first.shape[:2]
    pick = {round(k * n / 6): k for k in range(6)}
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
    sheet.save(stem + '-check.jpg', quality=88)
    if ext.lower() == '.gif':
        loops, W, H = 1, 540, round(540 * H / W)
    notes.append(f'{n * loops / FPS:.1f} seconds, {W} x {H}, silent.')
    return out, notes


if __name__ == '__main__':
    import sys, json
    print(*make_video(json.load(open(sys.argv[1])), sys.argv[2] if len(sys.argv) > 2 else 'loop.mp4'), sep='\n')
