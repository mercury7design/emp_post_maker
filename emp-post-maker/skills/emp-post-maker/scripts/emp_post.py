"""
EMP post maker: builds Elite Medical Professionals social posts that follow
the brand guidelines exactly, using the real fonts and logo files.

In ChatGPT (Code Interpreter):

    import sys, zipfile
    zipfile.ZipFile('/mnt/data/emp_kit.zip').extractall('/mnt/data/emp_kit')
    sys.path.insert(0, '/mnt/data/emp_kit')
    from emp_post import make, LAYOUTS
    path, notes = make({'layout': 'photo', 'photo': '/mnt/data/IMG_1234.jpg',
                        'headline': 'Your New Career Starts in 8 Weeks!',
                        'accent': '8 Weeks',
                        'sub': 'Next class starts January 12. No experience needed.',
                        'button': 'DM us "CERTIFIED" to Get Started'},
                       '/mnt/data/post.png')

Every size below is in pixels on the finished post. A broken brand rule raises
BrandRuleError with the rule in plain words; `notes` lists anything the script
adjusted on its own.
"""
import os, re, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageEnhance, features

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, 'fonts')
LOGOS = os.path.join(HERE, 'logos')


class BrandRuleError(ValueError):
    pass


class FaceClash(BrandRuleError):
    """A face would sit under text, the button, the logo or a heartbeat line. make() retries once with
    those areas kept clear of faces before giving up."""
    def __init__(self, msg, rects=()):
        super().__init__(msg); self.rects = list(rects)


# ---------- brand values (BRANDGUIDELINES sections 2, 3, 5) ----------
C = {'navy': '#12314e', 'ink': '#0b1b2c', 'teal': '#0e7c7b', 'coral': '#f4633a', 'cream': '#fdf8f0',
     'sand': '#e6ded1', 'mint': '#e9f4f3', 'white': '#ffffff', 'slate': '#4a6076'}
DARK = {'navy', 'ink', 'coral', 'teal'}
LW = 6.4745  # logo box width in em; the logo PNGs are exactly the logo box
# 11 approved logo versions: file, card background, card border. The heart is never dark, so 09 and 12 are retired
VERS = {
    'cream': ('emp-logo-01-cream.png', '#fdf8f0', '#12314e'),
    'white': ('emp-logo-02-white.png', '#ffffff', '#12314e'),
    'navy': ('emp-logo-03-navy.png', '#12314e', '#ffffff'),
    'ink': ('emp-logo-04-ink.png', '#0b1b2c', '#fdf8f0'),
    'coral': ('emp-logo-05-coral.png', '#f4633a', '#12314e'),
    'teal': ('emp-logo-06-teal.png', '#0e7c7b', '#12314e'),
    'mint': ('emp-logo-07-mint.png', '#e9f4f3', '#12314e'),
    'sand': ('emp-logo-08-sand.png', '#e6ded1', '#12314e'),
    'one-white': ('emp-logo-10-one-color-white.png', '#12314e', '#ffffff'),
    'one-coral': ('emp-logo-11-one-color-coral.png', '#fdf8f0', '#f4633a'),
    'teal-white': ('emp-logo-13-white-on-teal.png', '#0e7c7b', '#12314e'),  # white words, coral heart (R10)
}
# the logo version that matches each flat background
BG_LOGO = {'cream': 'cream', 'white': 'white', 'navy': 'navy', 'ink': 'ink', 'coral': 'coral', 'teal': 'teal-white',
           'mint': 'mint', 'sand': 'sand'}
BRAND_HEX = {v.lower() for v in C.values()} | {'#d9d3c8', '#c9d3dd'}
# the logo heart, already tilted 13 degrees (3.2.1); box 47.67 x 45.346
HEART = ('M28.086 51.054C20.456 39.292 8.459 29.379 10.964 18.529C12.972 9.831 19.514 4.431 26.179 5.97'
         'C32.843 7.508 36.985 12.506 35.341 19.631C36.985 12.506 42.899 9.83 49.564 11.368'
         'C56.228 12.907 59.741 20.629 57.733 29.326C55.228 40.177 40.099 43.827 28.086 51.054Z')
HEART_BOX = (10.626, 5.708, 47.67, 45.346)
STAR = [(12, 1.5), (15.1, 8.1), (22.3, 9.0), (17, 14), (18.4, 21.1), (12, 17.6), (5.6, 21.1), (7, 14), (1.7, 9), (8.9, 8.1)]

FORMATS = {'feed': (1080, 1350), 'square': (1080, 1080), 'story': (1080, 1920), 'fb_link': (1200, 630),
           'gbp': (1200, 900), 'fb_cover': (1640, 624), 'li_cover': (1584, 396), 'email': (1200, 400),
           'flyer': (2550, 3300)}

# The locked default photo post (5.3). Every layout starts from this.
BASE = dict(format='feed', kind='standard', photo=None, focus=35, filter=None, bg='photo', split=0, panel='navy',
            overlay='navy', overlay_from='bottom', overlay_opacity=1.0, overlay_reach=74,
            mx=102, mt=72, mb=72, text_pos='bottom', align='left', text_width=None, text_left=None, lift=0,
            zone_top=0, zone_bottom=0,
            headline='', accent=None, headline_size=98, headline_max_width=88, text_color=None, accent_color=None,
            sub='', items=None, sub_size=46, sub_gap=26,
            button=None, button_size=30, button_gap=34,
            number=None, number_size=420, name=None, stars=0, avatar=None, rule_color='teal', counter=None,
            logo='card', logo_version='cream', logo_corner='tl', logo_width=300, card_border=True, card_shadow=True,
            bar=None, bar_height=28, hearts=None, big_heart=None, stars_top=False, faces=None, focus_x=None)

# The layout catalog (5.3.2). Pick one with 'layout'; any field can still be overridden.
LAYOUTS = {
    'photo':          dict(),
    'photo_top':      dict(text_pos='top', overlay_from='top', logo_corner='bl'),
    'square':         dict(format='square', headline_size=88, sub_size=40, overlay_reach=80),
    'story':          dict(format='story', zone_top=250, zone_bottom=340, mt=40, mb=40, headline_size=110, sub_size=50,
                           overlay_reach=70, focus=30, logo_version='ink'),
    'story_text':     dict(format='story', bg='navy', zone_top=250, zone_bottom=340, mt=40, mb=40, text_pos='center',
                           headline_size=120, sub_size=52, button_size=40, logo='bare', logo_width=340, logo_version='navy'),
    'carousel_cover': dict(logo_version='ink', button=False),
    'carousel_slide': dict(bg='cream', bar='coral', text_pos='top', mt=180, headline_size=92, sub_size=44, button=False,
                           logo='bare', logo_corner='bl', logo_width=308, logo_version='cream'),
    'review':         dict(kind='quote', bg='navy', bar='coral', stars=5, text_pos='center', headline_size=62, sub_size=34,
                           sub_gap=36, button=False, logo='bare', logo_corner='bl', logo_width=308, logo_version='navy'),
    'stat':           dict(kind='stat', bg='ink', bar='teal', text_pos='center', number_size=420, headline_size=76,
                           button=False, logo='bare', logo_corner='bl', logo_width=308, logo_version='ink'),
    'event':          dict(kind='stat', bg='navy', bar='teal', text_pos='center', number_size=250, headline_size=76,
                           sub_size=40, logo='bare', logo_corner='tl', logo_width=308, logo_version='navy'),
    'faq':            dict(kind='faq', bg='cream', bar='teal', text_pos='center', headline_size=96, sub_size=44, sub_gap=44,
                           button=False, logo='bare', logo_corner='bl', logo_width=308, logo_version='cream'),
    'payment':        dict(kind='stat', bg='ink', text_pos='center', number_size=240, headline_size=72, sub_size=42,
                           logo='bare', logo_corner='tl', logo_width=308, logo_version='ink'),
    'list':           dict(kind='list', bg='navy', text_pos='center', headline_size=92, sub_size=44, sub_gap=46,
                           logo='bare', logo_corner='tl', logo_width=308, logo_version='navy'),
    'spotlight':      dict(split=38, panel='navy', focus=30, button=False),
    'class':          dict(split=30, panel='navy', focus=25, headline_size=88, button=False),
    'tip':            dict(split=46, panel='cream', focus=35, mt=56, headline_size=78, sub_size=40, button=False,
                           logo='bare', logo_corner='bl', logo_width=240, logo_version='cream'),
    'hiring':         dict(split=44, panel='teal', focus=35, headline_size=80, sub_size=40, button=False, logo='none'),
    'holiday':        dict(bg='cream', hearts='scatter', text_pos='center', align='center', headline_size=104,
                           headline_max_width=100, sub_size=44, button=False, logo='bare', logo_corner='bl',
                           logo_width=308, logo_version='cream'),
    'announcement':   dict(kind='logo', bg='navy', logo='bare', logo_corner='cc', logo_width=720, logo_version='navy', button=False),
    'fb_link':        dict(format='fb_link', overlay_from='left', overlay_opacity=.95, overlay_reach=75, mx=64, mt=52, mb=56,
                           headline_size=58, sub_size=26, sub_gap=16, button=False, text_width=46, logo_width=170,
                           logo_version='coral'),
    'gbp':            dict(format='gbp', overlay_reach=100, mx=80, mt=64, mb=64, headline_size=80, sub_size=36,
                           button_size=26, logo_width=240, logo_version='coral'),
    'fb_cover':       dict(format='fb_cover', overlay_from='left', overlay_reach=100, mx=246, mt=60, mb=60,
                           headline_size=72, sub_size=32, sub_gap=16, button=False, text_width=45, headline_max_width=100,
                           logo='none'),
    'li_cover':       dict(format='li_cover', bg='navy', mx=120, mt=56, mb=56, text_pos='center', headline_size=56,
                           sub_size=26, sub_gap=12, button=False, text_width=46, text_left=34, logo='none'),
    'email':          dict(format='email', kind='logo', bg='cream', mx=72, mt=72, mb=72, logo='bare', logo_width=612,
                           logo_version='cream', button=False),
    'flyer':          dict(format='flyer', split=54, panel='cream', focus=30, mx=225, mt=225, mb=225, headline_size=170,
                           headline_max_width=100, sub_size=84, sub_gap=60, button_size=72, button_gap=80,
                           logo_width=700, logo_version='coral'),
}
FEED_FORMATS = {'feed', 'square', 'story'}


# ---------- small helpers ----------
def hexrgb(h, a=255):
    h = C.get(h, h).lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


_font_cache = {}
_L = getattr(ImageFont, 'Layout', None)
LAYOUT_ENGINE = ((_L.RAQM if _L else ImageFont.LAYOUT_RAQM) if features.check('raqm')
                 else (_L.BASIC if _L else ImageFont.LAYOUT_BASIC))


def font(name, size):
    key = (name, int(round(size)))
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(os.path.join(FONTS, name + '.ttf'), key[1], layout_engine=LAYOUT_ENGINE)
    return _font_cache[key]


def path_points(d, steps=28):
    """Polygon points from an SVG path made of M, C and Z commands."""
    nums = [float(n) for n in re.findall(r'-?\d*\.?\d+', d)]
    cmds = re.findall(r'[MCZ]', d)
    pts, i = [], 0
    cur = None
    for cmd in cmds:
        if cmd == 'M':
            cur = (nums[i], nums[i + 1]); i += 2; pts.append(cur)
        elif cmd == 'C':
            x1, y1, x2, y2, x, y = nums[i:i + 6]; i += 6
            x0, y0 = cur
            for k in range(1, steps + 1):
                t = k / steps; u = 1 - t
                pts.append((u**3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x,
                            u**3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y))
            cur = (x, y)
    return pts


HEART_PTS = path_points(HEART)
NORM = {0x2011: '-', 0x2010: '-', 0x00A0: ' ', 0x202F: ' ', 0x2009: ' ', 0x200A: ' '}  # characters the fonts lack
EMOJI = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u2B50\u2B06]')


def no_emoji(text, hearts=True):
    """Take emoji out. A typed heart stays as ♥, which is drawn as the logo heart, except where hearts=False (buttons)."""
    text = re.sub('[\u2764\u2665]\uFE0F?', '\uE000' if hearts else '', text)
    return re.sub(r'\s{2,}', ' ', EMOJI.sub('', text)).strip().replace('\uE000', '♥')


def has_emoji(text, hearts=True):
    return bool(EMOJI.search(re.sub('[\u2764\u2665]\uFE0F?', '', text) if hearts else text))


TEXT_KEYS = ('headline', 'sub', 'body', 'button', 'accent', 'items', 'beats', 'swaps', 'name', 'cite', 'cover_headline', 'cover_accent')
VOICE = [(r'unlock|elevate|embark|journey|game.changer|in today.s world|leverag\w*|comprehensive|streamlined?|robust|ensures?|facilitate\w*|utiliz\w*|in order to|it is important',
          'sounds like a robot. Say it the way Mrs. Q would say it to a friend'),
         (r'(students?|you|applicants?|enrollees) must|prospective|applicants?|EMP requires|requirements? (?:is|are)', 'sounds like a policy. Talk to "you" and make it an invitation'),
         (r'guarantee[ds]?|job placement|career support', 'is a promise the school does not make'),
         (r'not just|more than just|(?:is|it|this|that)(?:n.t|.s not| is not) [^.!?]{2,40}[,.;] (?:it|this|that).s', 'is contrast phrasing. Just say what it is')]


def friendly(spec):
    """Tidies typed quotes into real ones, and refuses words that don't sound like EMP. Reviews keep their own words."""
    s = dict(spec); curl = lambda t: re.sub(r'"', '”', re.sub(r'(^|[\s(])"', r'\1“', t.replace("'", '’')))
    for k in TEXT_KEYS:
        v = s.get(k)
        if isinstance(v, str):
            s[k] = curl(v)
        elif isinstance(v, (list, tuple)):
            s[k] = [curl(x) if isinstance(x, str) else x for x in v]
    if s.get('slides'):
        s['slides'] = [friendly(q) for q in s['slides']]
    if not str(s.get('layout', '')).startswith('review'):
        for k in TEXT_KEYS:
            for t in [s[k]] if isinstance(s.get(k), str) else s.get(k) or []:
                if k in ('name', 'cite') or not isinstance(t, str):
                    continue
                if '—' in t:
                    raise BrandRuleError(f'"{t}" has a long dash. Use a period or a comma.')
                caps = re.findall(r'[A-Za-z]{2,}', t)
                if len(caps) > 1 and all(w.isupper() for w in caps):
                    raise BrandRuleError(f'"{t}" is all caps. EMP never shouts: use Title Case.')
                for pat, why in VOICE:
                    m = re.search(r'\b(?:' + pat + r')(?!\w)', t, re.I)
                    if m:
                        raise BrandRuleError(f'"{m.group()}" {why}.')
    return s


def shape_img(points, box, width, color, ss=4):
    bx, by, bw, bh = box
    w, h = max(1, int(round(width))), max(1, int(round(width * bh / bw)))
    im = Image.new('RGBA', (w * ss, h * ss), (0, 0, 0, 0))
    k = w * ss / bw
    ImageDraw.Draw(im).polygon([((x - bx) * k, (y - by) * k) for x, y in points], fill=hexrgb(color))
    return im.resize((w, h), Image.LANCZOS)


def heart(width, color):
    return shape_img(HEART_PTS, HEART_BOX, width, color)


def star(width, color):
    return shape_img(STAR, (1.7, 1.5, 20.6, 19.6), width, color)


def paste(base, im, x, y, opacity=1.0):
    if opacity < 1:
        a = im.getchannel('A').point(lambda v: int(v * opacity)); im = im.copy(); im.putalpha(a)
    base.alpha_composite(im, (int(round(x)), int(round(y))))


# ---------- text engine: tracking, balanced lines, accent colors, inline hearts ----------
class Style:
    def __init__(self, fname, size, leading, tracking_em=0.0):
        self.f = font(fname, size); self.size = size; self.lead = leading; self.tr = tracking_em * size; self.hs = 0.9
        asc, desc = self.f.getmetrics(); self.asc, self.desc = asc, desc

    def wlen(self, word):
        if word == '♥':
            return self.size * self.hs * 47.67 / 45.346 * 0.92
        return self.f.getlength(word) + self.tr * len(word)

    @property
    def space(self):
        return self.f.getlength(' ') + self.tr

    def line_h(self):
        return self.size * self.lead

    def baseline(self):  # baseline offset inside one line box, as CSS places it
        return (self.line_h() - (self.asc + self.desc)) / 2 + self.asc


def tokens(text, keep=()):
    """Words with their start index. Phrases in `keep` (the accents) never break across lines."""
    text = re.sub(r'\s*♥\s*', ' ♥ ', text.translate(NORM))
    words = [[m.group(), m.start()] for m in re.finditer(r'\S+', text)]
    spans = []
    for a in keep or ():
        i = text.lower().find(a.translate(NORM).lower()) if a else -1
        if i >= 0:
            spans.append((i, i + len(a)))
    out = []
    for w in words:
        if out and '♥' not in (w[0], out[-1][0]) and any(a < out[-1][1] + len(out[-1][0]) and b > w[1] for a, b in spans):
            prev = out[-1]; prev[0] = text[prev[1]:w[1] + len(w[0])]
        else:
            out.append(w)
    return [tuple(w) for w in out], text


def wrap(words, st, maxw):
    lines, cur, w = [], [], 0
    for wd in words:
        ww = st.wlen(wd[0])
        add = ww if not cur else w + st.space + ww
        if cur and add > maxw:
            lines.append(cur); cur, w = [wd], ww
        else:
            cur.append(wd); w = add
    if cur:
        lines.append(cur)
    return lines


SMALL = {'a', 'an', 'the', 'and', 'or', 'of', 'in', 'on', 'to', 'for', 'with', 'at', 'by', 'your', 'our', 'my', 'we', 'i', 'is', 'mrs.', '&'}
MONTH = re.compile(r'(jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.?$', re.I)
_bal = {}


def balanced(words, st, maxw):
    """Fewest lines that fit, broken so they come out even (text-wrap: balance). Never leaves one short word alone on the
    last line: it adds a line if it must, and refuses the words if nothing works. Keeps "January 12", "8 Weeks" and
    "Mrs. Q" together, and doesn't end a line on a small word like "to" when it can help it."""
    key = (tuple(words), st.f.path, st.size, st.tr, st.hs, maxw)
    if key in _bal:
        return _bal[key]
    n = len(wrap(words, st, maxw)); m = len(words)
    if n < 2 or m < 2:
        return wrap(words, st, maxw)
    wl = [st.wlen(w[0]) for w in words]; txt = [w[0] for w in words]; pre = [0]
    for w in wl:
        pre.append(pre[-1] + w)
    count = [len(t.split()) for t in txt]; found = None
    for lines in (n, n + 1):
        if lines > m:
            break
        avg = (pre[-1] + st.space * (m - lines)) / lines

        def cost(a, b):
            w = pre[b] - pre[a] + st.space * (b - a - 1)
            if w > maxw and b - a > 1:
                return None
            c = ((w - avg) / avg) ** 2
            if b < m:
                x, y = txt[b - 1], txt[b]
                if x.lower() in SMALL:
                    c += .12
                if re.search(r'\d$', x) and re.match(r'(weeks?|hours?|students?|seats?|spots?|days?)\b', y, re.I) or \
                        MONTH.match(x) and re.match(r'\d', y) or x == 'Mrs.':
                    c += 1
            elif a and sum(count[a:]) == 1 and max(count[:a] + [a]) > 1 and w < .75 * avg:
                c += 100
            return c
        best = {(0, 0): (0, ())}
        for k in range(1, lines + 1):
            for b in range(k, m + 1):
                for a in range(k - 1, b):
                    if (k - 1, a) in best:
                        c = cost(a, b)
                        if c is not None and ((k, b) not in best or best[k - 1, a][0] + c < best[k, b][0]):
                            best[k, b] = (best[k - 1, a][0] + c, best[k - 1, a][1] + ((a, b),))
        if (lines, m) in best and (found is None or best[lines, m][0] < found[0]):
            found = best[lines, m]
        if found and found[0] < 100:
            break
    if not found or found[0] >= 100 and m > 2:
        raise BrandRuleError(f'"{" ".join(txt)}" leaves one word alone on its last line. Add, cut or swap a word.')
    _bal[key] = [list(words[a:b]) for a, b in found[1]]
    return _bal[key]


def line_w(line, st):
    return sum(st.wlen(w[0]) for w in line) + st.space * (len(line) - 1)


def color_map(text, base, accents, acc_color):
    cols = [base] * len(text)
    for a in accents or []:
        if not a:
            continue
        a = a.translate(NORM); i = text.lower().find(a.lower())
        if i < 0:
            raise BrandRuleError(f'The accent "{a}" is not in the headline "{text}". Use words from the headline.')
        for k in range(i, i + len(a)):
            cols[k] = acc_color
    return cols


def draw_words(layer, line, st, x, y_base, cols, heart_color):
    d = ImageDraw.Draw(layer)
    for i, (wd, start) in enumerate(line):
        if wd == '♥':
            w = st.size * st.hs * 47.67 / 45.346
            hi = heart(w, heart_color)
            paste(layer, hi, x - w * .04, y_base + st.size * 0.06 - hi.height)
            x += st.wlen(wd)
        else:
            for k, ch in enumerate(wd):
                cx = x + st.f.getlength(wd[:k + 1]) - st.f.getlength(ch) + st.tr * k  # keeps the font's kerning
                d.text((cx, y_base), ch, font=st.f, fill=hexrgb(cols[start + k]), anchor='ls')
            x += st.wlen(wd)
        x += st.space


def text_block(layer, text, st, x, y, maxw, align, color, accents=None, acc_color=None, heart_color=None):
    """Draw balanced text whose block starts at top y; returns its height."""
    words, text = tokens(text, accents)
    cols = color_map(text, color, accents, acc_color)
    hcol = heart_color or acc_color or color
    if hcol in ('navy', 'ink', 'slate'):  # the heart is never dark (3.2.1)
        hcol = 'white' if color in ('white', 'cream') else 'coral'
    lines = balanced(words, st, maxw)
    for n, ln in enumerate(lines):
        lw = line_w(ln, st)
        lx = x + (maxw - lw) / 2 if align == 'center' else x + maxw - lw if align == 'right' else x
        draw_words(layer, ln, st, lx, y + n * st.line_h() + st.baseline(), cols, hcol)
    return len(lines) * st.line_h(), max((line_w(l, st) for l in lines), default=0)


def measure(text, st, maxw, accents=None):
    words, _ = tokens(text, accents)
    lines = balanced(words, st, maxw)
    return len(lines) * st.line_h()


# ---------- the post ----------
def _open(path):
    try:
        im = Image.open(path); im.load()
    except Exception:
        try:
            import pillow_heif
            pillow_heif.register_heif_opener(); im = Image.open(path); im.load()
        except Exception:
            raise BrandRuleError("I can't open this photo (iPhone HEIC photos often do this). Ask her to send it as a JPEG, "
                                 "or to take a screenshot of it and send that.")
    return ImageOps.exif_transpose(im).convert('RGB')


def _filters(im, filt):
    for f in (filt or '').split(','):
        f = f.strip()
        if f in ('bw', 'black-and-white', 'grayscale'):
            im = ImageOps.grayscale(im).convert('RGB')
        elif f == 'warm':
            r, g, b = im.split(); r = r.point(lambda v: min(255, int(v * 1.08))); b = b.point(lambda v: int(v * .9))
            im = Image.merge('RGB', (r, g, b))
        elif f == 'brighten':
            im = ImageEnhance.Brightness(im).enhance(1.18)
    return im


# ---------- faces (BRAND_RULES 7: never cut a face; half a face-height of space around every face) ----------
FACE_ROOM = 0.5   # clear space around a face, as a share of the face's height
EDGE = 0.004      # a face box this close to the photo's own edge was already cut by the camera


def _faces_px(faces, sw, sh):
    """faces: [[x0, y0, x1, y1], ...] as fractions of the photo (0-1), from forehead to chin."""
    out = []
    for f in faces or []:
        x0, y0, x1, y1 = [float(v) for v in f]
        if max(x0, y0, x1, y1) > 1.5:  # given in pixels
            x0, x1, y0, y1 = x0 / sw, x1 / sw, y0 / sh, y1 / sh
        cut = x0 <= EDGE or y0 <= EDGE or x1 >= 1 - EDGE or y1 >= 1 - EDGE
        out.append((max(0, x0) * sw, max(0, y0) * sh, min(1, x1) * sw, min(1, y1) * sh, cut))
    return out


def _in_poly(pt, poly):
    x, y = pt; inside = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def heart_poly(x, y, w):
    """The logo heart as a polygon whose box starts at (x, y), w wide."""
    bx, by, bw, bh = HEART_BOX; k = w / bw
    return [(x + (px - bx) * k, y + (py - by) * k) for px, py in HEART_PTS]


def place_photo(path, W, H, faces=None, focus=None, focus_x=None, filt=None, inside=None, avoid=None):
    """Crop the photo to W x H. With faces, picks the crop that shows the most whole faces, each with
    FACE_ROOM of space inside the frame (and inside `inside`, a polygon in frame pixels, for masks).
    Returns (image, face boxes in frame pixels, notes)."""
    im = _open(path); sw, sh = im.size; notes = []
    fy = 35 if focus is None else focus; fx = 50 if focus_x is None else focus_x
    if faces is None:
        s = max(W / sw, H / sh); cw, ch = W / s, H / s
        ox, oy = (sw - cw) * fx / 100, (sh - ch) * fy / 100
        notes.append('No face boxes were given, so faces were not checked. Pass faces=[...] (see BRAND_RULES 7).')
        boxes, z = [], 1
    else:
        F = _faces_px(faces, sw, sh); best = None
        for z in (1, 1.12, 1.25, 1.4, 1.6):
            s = max(W / sw, H / sh) * z; cw, ch = W / s, H / s
            xs = [(sw - cw) * i / 24 for i in range(25)] if sw - cw > 1 else [(sw - cw) / 2]
            ys = [(sh - ch) * i / 24 for i in range(25)] if sh - ch > 1 else [(sh - ch) / 2]
            for ox in xs:
                for oy in ys:
                    shown = room = 0; area = 0; bad = False
                    for x0, y0, x1, y1, cut in F:
                        if x1 <= ox or x0 >= ox + cw or y1 <= oy or y0 >= oy + ch:
                            continue
                        if inside:
                            pts = [((px - ox) * s, (py - oy) * s) for px, py in
                                   ((x0, y0), (x1, y0), (x0, y1), (x1, y1), ((x0 + x1) / 2, (y0 + y1) / 2))]
                            hits = sum(_in_poly(p, inside) for p in pts)
                            if hits == 0:
                                continue
                            if hits < 5:
                                bad = True; break
                        if cut or x0 < ox or y0 < oy or x1 > ox + cw or y1 > oy + ch:
                            bad = True; break
                        m = FACE_ROOM * (y1 - y0)
                        ok = x0 - m >= ox and y0 - m >= oy and x1 + m <= ox + cw and y1 + m <= oy + ch
                        if ok and inside:
                            ok = all(_in_poly(((px - ox) * s, (py - oy) * s), inside) for px, py in
                                     ((x0 - m, y0 - m), (x1 + m, y0 - m), (x0 - m, y1 + m), (x1 + m, y1 + m),
                                      ((x0 + x1) / 2, y0 - m), ((x0 + x1) / 2, y1 + m), (x0 - m, (y0 + y1) / 2), (x1 + m, (y0 + y1) / 2)))
                        if ok and avoid:
                            fr = ((x0 - m - ox) * s, (y0 - m - oy) * s, (x1 + m - ox) * s, (y1 + m - oy) * s)
                            ok = not any(_hits(fr, a) for a in avoid)
                        shown += 1; room += ok; area += (x1 - x0) * (y1 - y0) * s * s
                    if bad:
                        continue
                    pref = -abs((ox / (sw - cw) if sw - cw > 1 else .5) - fx / 100) - abs((oy / (sh - ch) if sh - ch > 1 else .5) - fy / 100)
                    key = (shown > 0 and room == shown, room, shown, -z, round(area / (W * H), 2), pref)
                    if best is None or key > best[0]:
                        best = (key, z, ox, oy)
        if F and (best is None or not best[0][0]):
            raise BrandRuleError(
                'No crop of this photo fits this layout without cutting a face or crowding one against the edge. '
                'Try a layout with a different photo shape (photo_top, square, spotlight, heartbeat_photo, framed_photo), '
                'or extend the photo first with extend_prep() (BRAND_RULES 7).')
        z, ox, oy = (best[1], best[2], best[3]) if best else (1, (sw - W / max(W / sw, H / sh)) / 2, 0)
        s = max(W / sw, H / sh) * z; cw, ch = W / s, H / s
        boxes = []
        for x0, y0, x1, y1, cut in F:
            if x1 <= ox or x0 >= ox + cw or y1 <= oy or y0 >= oy + ch:
                continue
            boxes.append(((x0 - ox) * s, (y0 - oy) * s, (x1 - ox) * s, (y1 - oy) * s))
        if inside:
            boxes = [b for b in boxes if _in_poly(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), inside)]
        if F and len(boxes) < len(F):
            notes.append(f'{len(boxes)} of {len(F)} faces fit whole with space around them; the rest are left out of the frame.')
    s = max(W / sw, H / sh) * z
    out = im.resize((max(W, math.ceil(sw * s)), max(H, math.ceil(sh * s))), Image.LANCZOS)
    out = out.crop((int(ox * s), int(oy * s), int(ox * s) + W, int(oy * s) + H))
    return _filters(out, filt).convert('RGBA'), boxes, notes


def _photo(path, W, H, focus, filt, faces=None, focus_x=None):
    return place_photo(path, W, H, faces, focus, focus_x, filt)


def _room(box):
    x0, y0, x1, y1 = box; m = FACE_ROOM * (y1 - y0)
    return (x0 - m, y0 - m, x1 + m, y1 + m)


def _hits(rect, box):
    return rect[0] < box[2] and box[0] < rect[2] and rect[1] < box[3] and box[1] < rect[3]


def face_check(faces, layer=None, rect=None, what='The text'):
    """Raise if a drawn layer (its pixels) or a rectangle comes within FACE_ROOM of a face."""
    for f in faces:
        r = tuple(int(round(v)) for v in _room(f))
        if layer is not None:
            c = layer.getchannel('A').crop((max(0, r[0]), max(0, r[1]), max(1, r[2]), max(1, r[3])))
            if c.getbbox():
                raise FaceClash(f'{what} would cover or crowd a face. Move it (text_pos, logo_corner), leave it off, '
                                     'pick a layout where it sits beside the photo, or call fits(spec) to see layouts that work.')
        if rect is not None and _hits(rect, r):
            raise FaceClash(f'{what} would cover or crowd a face. Move it, leave it off, or call fits(spec) '
                                 'to see layouts that work.')


def face_proof(photo, faces, out):
    """Draw the face boxes on the photo (with the required space) so you can check them by eye."""
    im = _open(photo); d = ImageDraw.Draw(im); sw, sh = im.size; lw = max(2, sw // 300)
    for x0, y0, x1, y1, cut in _faces_px(faces, sw, sh):
        d.rectangle(_room((x0, y0, x1, y1)), outline=(14, 124, 123), width=lw)
        d.rectangle((x0, y0, x1, y1), outline=(244, 99, 58), width=lw)
    im.save(out); return out


def find_faces(photo):
    """Best-effort face boxes from OpenCV, if this computer has it. Always check them with face_proof()."""
    try:
        import cv2
        casc = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        g = cv2.cvtColor(cv2.imread(photo), cv2.COLOR_BGR2GRAY); h, w = g.shape
        return [[x / w, y / h, (x + fw) / w, (y + fh) / h] for x, y, fw, fh in
                casc.detectMultiScale(g, 1.08, 6, minSize=(int(w * .03), int(w * .03)))]
    except Exception:
        return None


# ---------- extending a photo to make room around faces ----------
GEN_SIZES = [(1024, 1024), (1536, 1024), (1024, 1536)]


def extend_prep(photo, out, left=0.0, top=0.0, right=0.0, bottom=0.0):
    """Put the photo on a bigger gray canvas (each side grows by that share of the photo) for ChatGPT image
    generation to fill in. Returns (canvas path, prompt to use, record for extend_finish)."""
    im = _open(photo); w, h = im.size
    W0, H0 = w * (1 + left + right), h * (1 + top + bottom)
    gw, gh = min(GEN_SIZES, key=lambda g: abs(math.log((g[0] / g[1]) / (W0 / H0))))
    if W0 / H0 < gw / gh:
        W0 = H0 * gw / gh
    else:
        H0 = W0 * gh / gw
    k = min(gw / W0, gh / H0, 1.0) if max(W0, H0) > 2048 else 1.0
    W1, H1 = int(W0 * k), int(H0 * k)
    pw, ph = int(w * k), int(h * k)
    x = int((W1 - pw) * left / (left + right)) if left + right else (W1 - pw) // 2
    y = int((H1 - ph) * top / (top + bottom)) if top + bottom else (H1 - ph) // 2
    canvas = Image.new('RGB', (W1, H1), (128, 128, 128))
    canvas.paste(im.resize((pw, ph), Image.LANCZOS), (x, y))
    canvas.save(out)
    rec = dict(photo=photo, canvas=(W1, H1), box=(x, y, x + pw, y + ph), size=(gw, gh))
    prompt = ('Extend this photo outward to fill the flat gray area. Continue the room, walls and floor naturally. '
              'Do not add people, text, stickers or logos. Keep everything that is already in the photo exactly as it is, '
              f'in the same place. Output size {gw}x{gh}.')
    return out, prompt, rec


def extend_finish(generated, rec, out, faces=None):
    """Fit ChatGPT's extended image to the canvas, paste the real photo back over the middle (so no person
    is changed) and return (new photo path, face boxes for the new photo)."""
    import numpy as np
    gen = Image.open(generated).convert('RGB'); W1, H1 = rec['canvas']; x0, y0, x1, y1 = rec['box']
    orig = _open(rec['photo']).resize((x1 - x0, y1 - y0), Image.LANCZOS)
    g = gen.resize((W1, H1), Image.LANCZOS)
    # find where the photo landed in the generated image (it can shift or scale a little)
    q = 8
    G = np.asarray(g.convert('L').resize((W1 // q, H1 // q)), dtype=np.float32)
    best = None
    for sc in (0.94, 0.96, 0.98, 1.0, 1.02, 1.04, 1.06):
        ow, oh = max(4, int((x1 - x0) * sc / q)), max(4, int((y1 - y0) * sc / q))
        O = np.asarray(orig.convert('L').resize((ow, oh)), dtype=np.float32)
        cx, cy = (x0 + x1) / 2 / q, (y0 + y1) / 2 / q
        for dx in range(-6, 7):
            for dy in range(-6, 7):
                ax, ay = int(cx - ow / 2 + dx), int(cy - oh / 2 + dy)
                if ax < 0 or ay < 0 or ax + ow > G.shape[1] or ay + oh > G.shape[0]:
                    continue
                e = float(np.abs(G[ay:ay + oh, ax:ax + ow] - O).mean())
                if best is None or e < best[0]:
                    best = (e, ax * q, ay * q, ow * q, oh * q)
    if best is None or best[0] > 30:
        raise BrandRuleError('The extended image does not line up with the original photo. Generate it again, '
                             'asking it to keep the original photo exactly where it is.')
    _, ax, ay, ow, oh = best
    # scale the canvas so the real photo can go back at full size in the matching spot
    k = (x1 - x0) / ow
    g = g.resize((int(W1 * k), int(H1 * k)), Image.LANCZOS); ax, ay = int(ax * k), int(ay * k)
    m = Image.new('L', orig.size, 0); f = max(4, int(min(orig.size) * .02))
    ImageDraw.Draw(m).rectangle((f, f, orig.width - f, orig.height - f), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(f / 2))
    g.paste(orig, (ax, ay), m); g.save(out)
    nf = None
    if faces is not None:
        sw, sh = _open(rec['photo']).size; ks = orig.width / sw
        nf = [[(ax + a * ks) / g.width, (ay + b * ks) / g.height, (ax + c * ks) / g.width, (ay + d * ks) / g.height]
              for a, b, c, d, _ in _faces_px(faces, sw, sh)]
    return out, nf


def _gradient(W, H, color, a, reach, frm):
    import numpy as np
    n = W if frm == 'left' else H
    t = np.arange(n) / n * 100
    h = reach
    al = np.where(t <= h / 2, a + (a * .6 - a) * t / (h / 2), np.where(t <= h, a * .6 * (1 - (t - h / 2) / (h / 2)), 0))
    al = np.clip(al, 0, 1)
    if frm == 'bottom':
        al = al[::-1]
    if frm == 'left':
        A = np.tile(al[None, :], (H, 1))
    else:
        A = np.tile(al[:, None], (1, W))
    r, g, b, _ = hexrgb(color)
    arr = np.zeros((H, W, 4), dtype=np.uint8); arr[..., 0], arr[..., 1], arr[..., 2] = r, g, b
    arr[..., 3] = (A * 255).astype(np.uint8)
    return Image.fromarray(arr, 'RGBA')


def _logo(c):
    v = VERS.get(c['logo_version'])
    if not v:
        raise BrandRuleError(f'Unknown logo version "{c["logo_version"]}". Use one of: {", ".join(VERS)}.')
    w = c['logo_width']
    lg = Image.open(os.path.join(LOGOS, v[0])).convert('RGBA')
    lg = lg.resize((int(round(w)), int(round(w * lg.height / lg.width))), Image.LANCZOS)
    if c['logo'] != 'card':
        return lg, (0, 0)
    em = w / LW; pad = .56 * em; bd = .167 * em if c['card_border'] else 0; rad = .781 * em
    cw, ch = lg.width + 2 * (pad + bd), lg.height + 2 * (pad + bd)
    sh_pad = int(3 * em) if c['card_shadow'] else 0
    im = Image.new('RGBA', (int(cw) + 2 * sh_pad, int(ch) + 2 * sh_pad), (0, 0, 0, 0))
    if c['card_shadow']:
        s = Image.new('RGBA', im.size, (0, 0, 0, 0))
        ImageDraw.Draw(s).rounded_rectangle((sh_pad, sh_pad + .298 * em, sh_pad + cw, sh_pad + ch + .298 * em), rad,
                                            fill=hexrgb('ink', int(255 * .35)))
        im.alpha_composite(s.filter(ImageFilter.GaussianBlur(.93 * em / 2)))
    dr = ImageDraw.Draw(im)
    if bd:
        dr.rounded_rectangle((sh_pad, sh_pad, sh_pad + cw, sh_pad + ch), rad, fill=hexrgb(v[2]))
        dr.rounded_rectangle((sh_pad + bd, sh_pad + bd, sh_pad + cw - bd, sh_pad + ch - bd), max(0, rad - bd), fill=hexrgb(v[1]))
    else:
        dr.rounded_rectangle((sh_pad, sh_pad, sh_pad + cw, sh_pad + ch), rad, fill=hexrgb(v[1]))
    im.alpha_composite(lg, (int(round(sh_pad + bd + pad)), int(round(sh_pad + bd + pad))))
    return im, (sh_pad, sh_pad)


def _check(c, notes):
    """Brand rules from BRANDGUIDELINES 5.3.1 and 5.3.3."""
    photo = c['bg'] == 'photo' and not c['split']
    eff = c['panel'] if c['split'] else c['bg']
    tc, acc = c['text_color'], c['accent_color']
    for k in ('text_color', 'accent_color', 'bg', 'panel', 'bar', 'rule_color'):
        v = c.get(k)
        if v and v != 'photo' and v not in C and str(v).lower() not in BRAND_HEX:
            raise BrandRuleError(f'"{v}" is not a brand color. Use navy, ink, teal, coral, cream, sand, mint or white.')
    if c['overlay'] not in ('navy', 'teal', 'ink', 'tint', 'none', 'coral'):
        raise BrandRuleError('The photo gradient is navy (default), teal or ink.')
    if eff in ('teal', 'mint') and 'coral' in (acc, tc):
        raise BrandRuleError('Never coral (orange) text on teal or mint. On teal the accent is ink or none; on mint it is teal.')
    if eff == 'coral' and tc == 'navy':
        raise BrandRuleError('Navy text on coral is too low contrast. Use white text with ink accents.')
    if eff == 'teal' and tc == 'navy':
        raise BrandRuleError('Navy text on teal is not allowed. Use white text.')
    if eff in ('navy', 'ink') and acc == 'teal':
        raise BrandRuleError('Teal accent words on navy or ink are too low contrast. Use coral.')
    if acc == 'teal' and eff not in ('cream', 'white', 'sand', 'mint'):
        raise BrandRuleError('Teal accent words only on cream, white, sand or mint backgrounds.')
    if c['overlay'] == 'coral':
        raise BrandRuleError('Never a coral gradient over a photo. Use navy (default), teal or ink.')
    if photo and c['overlay'] == 'none' and (c['headline'] or c['sub']):
        raise BrandRuleError('Text on a photo always needs a gradient (navy, teal or ink). An even tint is allowed but not preferred.')
    if c['logo'] != 'none' and c['format'] in FEED_FORMATS and c['kind'] != 'logo' and c['logo_width'] < 200:
        raise BrandRuleError('The logo is never smaller than 200px wide on a feed post.')
    if photo and c['logo'] != 'none' and c['logo_corner'] == 'br':
        raise BrandRuleError('Never put the logo bottom-right on a photo post.')
    if photo and c['align'] == 'center' and c['logo'] != 'none' and c['logo_corner'] not in ('tc', 'bc', 'cc'):
        c['logo_corner'] = 'tc' if c['text_pos'] != 'top' else 'bc'
        notes.append('Centered text, so the logo was centered too (or leave it off with logo: "none").')
    n = 0 if c['kind'] == 'quote' else len(re.findall(r'\S+', c['headline'].replace('♥', ' ♥ ')))
    if n > 8 and c.get('_auto_size', True) and c['headline_size'] >= 88:
        c['headline_size'] = round(c['headline_size'] * (76 if n <= 12 else 64) / 98)
        notes.append(f'Headline has {n} words, so it was set smaller ({c["headline_size"]}px).')


def make(spec, out='post.png'):
    """Build one post. spec: dict (see ALL_LAYOUTS and BASE). Returns (path, notes); with out=None, (image, notes)."""
    spec = friendly(spec); lay = spec.get('layout', 'photo')
    size = LAB[lay][0] if lay in LAB else FORMATS.get(spec.get('format') or LAYOUTS.get(lay, {}).get('format', 'feed'))
    if out and size == FORMATS['feed']:
        raise BrandRuleError('Every Instagram post opens with a cover, so all of them match in the grid. Use post(cover, slides=[...], out=...) '
                             'from emp_video, with this layout as one of the slides.')
    try:
        return _make(spec, out)
    except FaceClash as e:
        if spec.get('_avoid') is not None or not e.rects:
            raise
        return _make({**spec, '_avoid': e.rects}, out)


def _make(spec, out):
    lay = spec.get('layout', 'photo')
    if lay in LAB:
        return _lab(lay, spec, out)
    if lay not in LAYOUTS:
        raise BrandRuleError(f'Unknown layout "{lay}". Use one of: {", ".join(ALL_LAYOUTS)}.')
    c = dict(BASE); c.update(LAYOUTS[lay]); c.update({k: v for k, v in spec.items() if v is not None or k in ('button',)})
    c['_auto_size'] = 'headline_size' not in spec
    notes = []
    for k in ('headline', 'sub', 'button'):
        if not isinstance(c.get(k), str):
            continue
        found = has_emoji(c[k], k != 'button')
        c[k] = no_emoji(c[k], k != 'button')
        if found:
            notes.append(f'Emoji were taken out of the {k}: the brand fonts have no emoji. Put them in the caption.')
    if c['items']:
        c['items'] = [no_emoji(i) for i in c['items']]
    if c['photo'] is None and c['bg'] == 'photo' and c['kind'] != 'logo':
        raise BrandRuleError('This layout needs a photo. Ask her for one, or use a flat-color layout.')
    if c['bg'] != 'photo' and not c['split']:
        c['photo'] = None
    if lay in ('story_text',):
        c['bg'] = spec.get('bg', 'navy')
    W, H = FORMATS[c['format']]
    split = c['split'] if c['photo'] else 0
    on_photo = c['photo'] is not None and not split
    eff = c['panel'] if split else ('photo' if on_photo else c['bg'])
    dark = eff == 'photo' or eff in DARK

    # colors
    tc = c['text_color'] or ('white' if eff == 'photo' or eff in ('navy', 'coral', 'teal') else 'cream' if eff == 'ink' else 'navy')
    acc = c['accent_color'] or ('ink' if eff in ('coral', 'teal') else 'teal' if eff == 'mint' else 'coral')
    _check(c, notes)  # checks the colors she asked for, before defaults are filled in
    c['text_color'], c['accent_color'] = tc, acc
    hc = {'coral': 'white', 'teal': 'white', 'mint': 'teal', 'ink': 'coral', 'navy': 'coral'}.get(eff, 'coral')
    logo_on_flat = c['logo'] == 'bare' and not on_photo and not (split and c['logo_corner'][0] == 't')
    if 'logo_version' not in spec and logo_on_flat and eff in BG_LOGO:
        c['logo_version'] = BG_LOGO[eff]

    post = Image.new('RGBA', (W, H), hexrgb('white'))
    faces = []
    # background
    if on_photo:
        ph_im, faces, n_ = place_photo(c['photo'], W, H, c['faces'], c['focus'], c['focus_x'], c['filter'], avoid=spec.get('_avoid')); notes += n_
        post.alpha_composite(ph_im)
        if c['overlay'] == 'tint':
            post.alpha_composite(Image.new('RGBA', (W, H), hexrgb('navy', int(255 * .55))))
        elif c['overlay'] != 'none':
            post.alpha_composite(_gradient(W, H, c['overlay'], c['overlay_opacity'], c['overlay_reach'], c['overlay_from']))
    elif split:
        ph = round(H * (1 - split / 100))
        ph_im, faces, n_ = place_photo(c['photo'], W, ph, c['faces'], c['focus'], c['focus_x'], c['filter'], avoid=spec.get('_avoid')); notes += n_
        post.alpha_composite(ph_im, (0, 0))
        post.alpha_composite(Image.new('RGBA', (W, H - ph), hexrgb(c['panel'])), (0, ph))
    else:
        post.alpha_composite(Image.new('RGBA', (W, H), hexrgb(c['bg'])))
    if c['bar']:
        post.alpha_composite(Image.new('RGBA', (W, c['bar_height']), hexrgb(c['bar'])))

    # decoration
    if c['big_heart']:
        hi = heart(W * .8, hc)
        paste(post, hi, W - W * .8 + W * .12, H * .18, float(c['big_heart']))
    # text styles
    hl = Style('GoogleSansFlex-680', c['headline_size'], 1.02)
    sb = Style('MozillaText-460', c['sub_size'], 1.34, .0125)
    left = W * c['text_left'] / 100 if c['text_left'] else c['mx']
    bw = W * c['text_width'] / 100 if c['text_width'] else W - left - c['mx']
    hmax = bw * c['headline_max_width'] / 100
    accents = c['accent'] if isinstance(c['accent'], (list, tuple)) else [c['accent']] if c['accent'] else []
    if len(accents) > 2:
        raise BrandRuleError('At most two accent phrases in one headline.')
    align = c['align']
    hx = left + (bw - hmax) / 2 if align == 'center' else left + bw - hmax if align == 'right' else left

    # measure the block
    parts = []  # (height, drawer)
    lay_h = 0
    txt = Image.new('RGBA', (W, H), (0, 0, 0, 0))

    def add(h, fn, gap=0):
        parts.append((gap, h, fn))

    if c['kind'] == 'stat' and c['number']:
        ns = Style('GoogleSansFlex-680', c['number_size'], .9)
        add(ns.line_h(), lambda y: text_block(txt, str(c['number']), ns, left, y, bw, align, acc))
    if c['kind'] == 'quote':
        rw = max(4, c['headline_size'] * .19); padl = c['headline_size'] * .75
        qs = Style('GoogleSansFlex-570', c['headline_size'], 1.25)
        q = '“' + c['headline'].strip('"“”') + '”'
        qw = bw - rw - padl
        att = Style('MozillaText-460', c['sub_size'], 1.4)
        av = c['sub_size'] * 2.6 if c['avatar'] else 0
        qh = measure(q, qs, qw)
        ah = max(att.line_h(), av)
        total = qh + c['sub_gap'] + ah

        def draw_quote(y):
            ImageDraw.Draw(txt).rectangle((left, y, left + rw, y + total), fill=hexrgb(c['rule_color']))
            text_block(txt, q, qs, left + rw + padl, y, qw, 'left', tc)
            ay = y + qh + c['sub_gap']
            ax = left + rw + padl
            if c['avatar']:
                ring = c['sub_size'] * .12
                ring_col = 'cream' if dark else 'navy'
                ImageDraw.Draw(txt).ellipse((ax - ring, ay + (ah - av) / 2 - ring, ax + av + ring, ay + (ah - av) / 2 + av + ring), fill=hexrgb(ring_col))
                if os.path.exists(str(c['avatar'])):
                    ph = ImageOps.fit(Image.open(c['avatar']).convert('RGBA'), (int(av), int(av)))
                    m = Image.new('L', ph.size, 0); ImageDraw.Draw(m).ellipse((0, 0, ph.width, ph.height), fill=255)
                    txt.paste(ph, (int(ax), int(ay + (ah - av) / 2)), m)
                else:
                    ImageDraw.Draw(txt).ellipse((ax, ay + (ah - av) / 2, ax + av, ay + (ah - av) / 2 + av), fill=hexrgb('teal'))
                    ini = Style('GoogleSansFlex-680', c['sub_size'] * 1.3, 1)
                    ch = str(c['avatar'])[0].upper()
                    ImageDraw.Draw(txt).text((ax + av / 2, ay + ah / 2), ch, font=ini.f, fill=hexrgb('white'), anchor='mm')
                ax += av + c['sub_size'] * .6
            text_block(txt, c['sub'], att, ax, ay + (ah - att.line_h()) / 2, bw - (ax - left), 'left',
                       '#d9d3c8' if dark else C['slate'])
        add(total, draw_quote)
        if c['stars']:
            sw = c['headline_size'] * 1.1; gap = c['headline_size'] * .16
            col = c.get('star_color') or ('white' if eff == 'coral' else 'coral')
            tot = c['stars'] * sw + (c['stars'] - 1) * gap
            for i in range(c['stars']):
                paste(post, star(sw, col), (W - tot) / 2 + i * (sw + gap), (c['bar_height'] if c['bar'] else 0) + c['mt'] + 110)
    elif c['kind'] != 'logo':
        if c['headline']:
            gap = c['headline_size'] * .35 if parts else 0
            while max(hl.wlen(w[0]) for w in tokens(c['headline'], accents)[0]) > hmax and hl.size > 40:
                hl = Style('GoogleSansFlex-680', hl.size * .94, 1.02)
                if not any('long word' in n for n in notes):
                    notes.append('A long word did not fit, so the headline was set smaller.')
            add(measure(c['headline'], hl, hmax, accents), lambda y: text_block(txt, c['headline'], hl, hx, y, hmax, align, tc, accents, acc, hc), gap)
        if c['kind'] == 'faq':
            rwid, rh = c['headline_size'] * 1.2, max(6, c['headline_size'] * .08)
            add(rh, lambda y: ImageDraw.Draw(txt).rectangle(
                (left + (bw - rwid) / 2 if align == 'center' else left, y, (left + (bw - rwid) / 2 if align == 'center' else left) + rwid, y + rh), fill=hexrgb('teal')), c['sub_gap'])
        items = c['items'] or ([s for s in c['sub'].split('|') if s.strip()] if c['kind'] == 'list' else None)
        if items:
            bul = c['sub_size'] * .72; ind = bul + c['sub_size'] * .5
            for k, it in enumerate(items):
                it = it.strip()
                h_ = measure(it, sb, bw - ind)

                def draw_item(y, it=it):
                    hi = heart(bul, hc)
                    paste(txt, hi, left, y + sb.baseline() - hi.height + c['sub_size'] * .05)
                    text_block(txt, it, sb, left + ind, y, bw - ind, 'left', tc)
                add(h_, draw_item, c['sub_gap'] if k == 0 else c['sub_size'] * .55)
        elif c['sub']:
            add(measure(c['sub'], sb, hmax), lambda y: text_block(txt, c['sub'], sb, hx, y, hmax, align, tc), c['sub_gap'] if parts else 0)

    # button (own layer: hard shadow, no blur)
    btn = None
    if c['button'] is None:
        c['button'] = 'DM us "CERTIFIED" to Get Started' if c['kind'] == 'standard' and lay in ('photo', 'photo_top', 'square', 'story', 'gbp', 'flyer') else False
    if c['button']:
        bs = Style('GoogleSansFlex-700', c['button_size'], 1)
        while bs.f.getlength(c['button']) + 2 * 1.4 * bs.size > bw and bs.size > 22:
            bs = Style('GoogleSansFlex-700', bs.size * .94, 1)
        if bs.f.getlength(c['button']) + 2 * 1.4 * bs.size > bw:
            raise BrandRuleError('The button text is too long to fit. Shorten it (approved: "Reserve Your Seat!", "Link in Bio", "Call (760) 991-5588").')
        c['button_size'] = bs.size
        tw_ = bs.f.getlength(c['button'])
        pw, ph_ = tw_ + 2 * 1.4 * c['button_size'], c['button_size'] * (1 + 2 * .9)
        add(ph_, None, c['button_gap'])
        btn = (bs, pw, ph_)

    total_h = sum(g + h for g, h, _ in parts)
    zt, zb = c['zone_top'], c['zone_bottom']
    if split:
        y0 = H * (1 - split / 100) + c['mt']
    elif c['text_pos'] == 'top':
        y0 = c['mt'] + zt + (c['bar_height'] if c['bar'] and c['mt'] < 100 else 0)
    elif c['text_pos'] == 'center':
        y0 = (H - total_h) / 2
    else:
        y0 = H - c['mb'] - zb - c['lift'] - total_h
    y = y0
    bpos = None
    for g, h, fn in parts:
        y += g
        if fn:
            fn(y)
        else:
            bpos = y
        y += h

    # soft text shadow over photos only
    if on_photo:
        a = txt.getchannel('A').point(lambda v: int(v * .45))
        sh = Image.new('RGBA', (W, H), hexrgb('ink', 0)); sh.putalpha(a)
        sh = sh.filter(ImageFilter.GaussianBlur(6.5))
        post.alpha_composite(sh, (0, 2))
    post.alpha_composite(txt)

    if btn:
        bs, pw, ph_ = btn
        bx = left + (bw - pw) / 2 if align == 'center' else left + bw - pw if align == 'right' else left
        pill, ink = ('cream', 'navy') if eff == 'coral' else ('coral', 'white')
        d = ImageDraw.Draw(post)
        d.rounded_rectangle((bx - 1, bpos + 2, bx - 1 + pw, bpos + 2 + ph_), ph_ / 2, fill=hexrgb('ink'))
        d.rounded_rectangle((bx, bpos, bx + pw, bpos + ph_), ph_ / 2, fill=hexrgb(pill))
        tx, ty = bx + 1.4 * c['button_size'], bpos + .9 * c['button_size'] + bs.baseline()
        d.text((tx - 1, ty + 2), c['button'], font=bs.f, fill=hexrgb('ink'), anchor='ls')
        d.text((tx, ty), c['button'], font=bs.f, fill=hexrgb(ink), anchor='ls')

    # counter for carousels
    if c['counter']:
        cs = Style('MozillaText-460', c['sub_size'] * .8, 1.4)
        ImageDraw.Draw(post).text((W - c['mx'], c['mt'] + cs.baseline()), str(c['counter']), font=cs.f,
                                  fill=hexrgb('white' if on_photo else '#d9d3c8' if dark else C['slate']), anchor='rs')

    # logo
    if c['logo'] != 'none':
        lg, (ox, oy) = _logo(c)
        cw, ch = lg.width - 2 * ox, lg.height - 2 * oy
        k = c['logo_corner']
        if k == 'cc':
            x, y_ = (W - cw) / 2, (H - ch) / 2
        else:
            x = c['mx'] if k[1] == 'l' else W - c['mx'] - cw if k[1] == 'r' else (W - cw) / 2
            y_ = c['mt'] + zt if k[0] == 't' else H - c['mb'] - zb - ch
        if bpos is not None and k[0] == 'b' and c['kind'] == 'stat' and y_ - (bpos + btn[2]) < 60:
            notes.append('The button sits close to the logo; keep at least 60px between them (move the logo to the top or drop the button).')
        paste(post, lg, x - ox, y_ - oy)
        logo_box = (x, y_, x + cw, y_ + ch)
    else:
        logo_box = None
    if c['stars_top']:
        sy = logo_box[3] + 40 if logo_box and c['logo_corner'][0] == 't' else c['mt'] + zt + (c['bar_height'] if c['bar'] else 0)
        if c['text_pos'] == 'top' and not split and not (logo_box and c['logo_corner'][0] == 't'):
            sy = max(40, y0 - 104)
        for i in range(5):
            paste(post, star(64, 'white' if dark else 'coral'), c['mx'] + i * 76, sy)

    # faces stay clear of text, button and logo
    btn_rect = None
    if btn and bpos is not None:
        bxl = left if align == 'left' else left + (bw - btn[1]) / 2 if align == 'center' else left + bw - btn[1]
        btn_rect = (bxl, bpos, bxl + btn[1], bpos + btn[2])
    ink = [r for r in (txt.getbbox(), btn_rect, logo_box) if r]
    if c['stars_top']:
        ink.append((c['mx'], sy, c['mx'] + 5 * 76, sy + 64))
    try:
        face_check(faces, layer=txt, what='The text')
        face_check(faces, rect=btn_rect, what='The button')
        face_check(faces, rect=logo_box, what='The logo')
    except FaceClash as e:
        e.rects = ink; raise
    tb0 = txt.getbbox()
    if tb0 and (tb0[2] > W - 8 or tb0[0] < 8):
        raise BrandRuleError('The text runs off the edge of the post. Shorten it.')
    if tb0 and tb0[3] > H - 24:
        raise BrandRuleError('There are too many words for this layout. Shorten them, or drop the supporting line.')

    # text must never run into the logo
    tb = txt.getbbox()
    if btn and bpos is not None:
        bxl = left if align == 'left' else left + (bw - btn[1]) / 2 if align == 'center' else left + bw - btn[1]
        bb = (bxl, bpos, bxl + btn[1], bpos + btn[2])
        tb = bb if not tb else (min(tb[0], bb[0]), min(tb[1], bb[1]), max(tb[2], bb[2]), max(tb[3], bb[3]))
    def near(a, b, m):
        return a and b and a[0] - m < b[2] and b[0] - m < a[2] and a[1] - m < b[3] and b[1] - m < a[3]
    if near(tb, logo_box, 24):
        raise BrandRuleError('The text runs into the logo. Shorten the text, move the logo to another corner, or leave the logo off.')

    # scattered heart jewels, kept 60px clear of the text and the logo
    if c['hearts'] == 'scatter':
        D = [(.08, .1, 90, 'coral'), (.82, .07, 60, 'teal'), (.9, .3, 36, 'coral'), (.06, .42, 44, 'teal'),
             (.86, .78, 80, 'coral'), (.42, .9, 34, 'teal'), (.6, .92, 46, 'coral'), (.12, .7, 56, 'coral'), (.75, .55, 40, 'teal')]
        for hx, hy, z, col in D:
            if eff in ('teal', 'mint') and col == 'coral':
                col = 'white'
            if eff in ('navy', 'ink') and col == 'teal' or eff == 'coral':
                col = 'white'
            hb = (hx * W, hy * H, hx * W + z, hy * H + z)
            if near(hb, tb, 60) or near(hb, logo_box, 60):
                continue
            paste(post, heart(z, col), hx * W, hy * H)

    post = post.convert('RGB')
    if out is None:
        return post, notes
    if out.lower().endswith('.pdf'):
        post.save(out, resolution=300)
    else:
        post.save(out, dpi=(300, 300) if c['format'] == 'flyer' else (72, 72), **({'quality': 92} if out.lower().endswith(('.jpg', '.jpeg')) else {}))
    return out, notes



# ======================================================================================
# Brand Lab layouts (R06, approved 2026-12-06): heartbeat line, heart-masked photo, framed photo
# Positions are the lab's own, on a 1080-wide post. Text shrinks to fit; it never overflows.
# ======================================================================================
B_ = 88 / 2.05  # the lab's body size (42.93px) for an 88px headline


def heartbeat(layer, x0, y0, w, h, color, sw, beat_at=.35, heart_end=False, gap=0, hx=0, ss=3):
    """The heartbeat line (BrandLab ekg()): flat, one beat at beat_at, optionally ending in the logo heart.
    Returns the box of the line and heart."""
    m = h / 2; x = w * beat_at
    pts = [(0, m), (x, m)]; cx, cy = x, m
    for dx, dy in ((h * .12, -h * .22), (h * .2, h * .62), (h * .22, -h * .9), (h * .18, h * .68), (h * .1, -h * .18)):
        cx += dx; cy += dy; pts.append((cx, cy))
    end = w - h * .9 + hx - gap if heart_end else w
    pts.append((end, m))
    pad = int(sw * 2)
    im = Image.new('RGBA', ((int(w) + 2 * pad) * ss, (int(h) + 2 * pad) * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im); P = [((px + pad) * ss, (py + pad) * ss) for px, py in pts]
    d.line(P, fill=hexrgb(color), width=int(sw * ss), joint='curve')
    r = sw * ss / 2
    for px, py in (P[0], P[-1]):
        d.ellipse((px - r, py - r, px + r, py + r), fill=hexrgb(color))
    im = im.resize((int(w) + 2 * pad, int(h) + 2 * pad), Image.LANCZOS)
    paste(layer, im, x0 - pad, y0 - pad)
    top = min(p[1] for p in pts) - sw / 2; bot = max(p[1] for p in pts) + sw / 2
    box = [x0, y0 + top, x0 + w, y0 + bot]
    if heart_end:
        k = h * .7 / 45.346; hw = 47.67 * k; hl = w - h * .9 + hx
        hi = heart(hw, color); paste(layer, hi, x0 + hl, y0 + m - hi.height / 2)
        box[1] = min(box[1], y0 + m - hi.height / 2); box[3] = max(box[3], y0 + m + hi.height / 2)
    return tuple(box)


class _Lab:
    def __init__(self, lay, spec, W, H, bg):
        self.lay, self.s, self.W, self.H = lay, spec, W, H
        self.bg = spec.get('bg') or bg
        self.post = Image.new('RGBA', (W, H), hexrgb(self.bg))
        self.txt = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        self.notes, self.faces, self.lines, self.btn = [], [], [], None
        self.logo_box = None

    def get(self, k, d=None):
        v = self.s.get(k)
        return d if v is None else v

    def accents(self):
        a = self.s.get('accent')
        return list(a) if isinstance(a, (list, tuple)) else [a] if a else []

    def fit(self, text, fname, size, lead, maxw, maxh, tr=0.0, accents=None, what='headline', hs=None):
        st = Style(fname, size, lead, tr)
        if hs: st.hs = hs
        while True:
            words = tokens(text, accents)[0]
            if words and max(st.wlen(w[0]) for w in words) <= maxw and measure(text, st, maxw, accents) <= maxh:
                return st
            if st.size < size * .62:
                raise BrandRuleError(f'The {what} is too long for the {self.lay} layout. Shorten it, or pick a layout with more room.')
            st = Style(fname, st.size * .95, lead, tr)
            if hs: st.hs = hs

    def text(self, text, st, x, y, maxw, color, accents=None, acc='coral', align='left', hc=None):
        return text_block(self.txt, text, st, x, y, maxw, align, color, accents, acc, hc or acc)[0]

    def photo(self, x, y, w, h, inside=None, radius=0, focus=35):
        p = self.s.get('photo')
        if not p:
            raise BrandRuleError(f'The {self.lay} layout needs a photo. Ask her for one, or use a flat-color layout.')
        poly = [(px - x, py - y) for px, py in inside] if inside else None
        av = [(a - x, b - y, c - x, d - y) for a, b, c, d in self.s.get('_avoid') or []]
        im, boxes, n = place_photo(p, int(w), int(h), self.s.get('faces'), self.get('focus', focus), self.s.get('focus_x'),
                                   self.s.get('filter'), poly, av)
        self.notes += n
        if inside or radius:
            m = Image.new('L', (int(w) * 3, int(h) * 3), 0); d = ImageDraw.Draw(m)
            if inside:
                d.polygon([(px * 3, py * 3) for px, py in poly], fill=255)
            else:
                d.rounded_rectangle((0, 0, int(w) * 3 - 1, int(h) * 3 - 1), radius * 3, fill=255)
            im.putalpha(m.resize((int(w), int(h)), Image.LANCZOS))
        paste(self.post, im, x, y)
        self.faces += [(a + x, b + y, c + x, d_ + y) for a, b, c, d_ in boxes]

    def logo(self, version, x, bottom, width=308):
        if self.get('logo') == 'none':
            return
        v = self.get('logo_version') or version
        c = dict(logo_version=v, logo_width=self.get('logo_width', width), logo='bare', card_border=False, card_shadow=False)
        if c['logo_width'] < 200:
            raise BrandRuleError('The logo is never smaller than 200px wide on a feed post.')
        lg, _ = _logo(c)
        y = self.H - bottom - lg.height
        paste(self.post, lg, x, y); self.logo_box = (x, y, x + lg.width, y + lg.height)
        return y

    def logo_top(self, version, bottom, width=308):
        if self.get('logo') == 'none':
            return self.H - bottom
        v = VERS.get(self.get('logo_version') or version)
        if not v:
            raise BrandRuleError(f'Unknown logo version. Use one of: {", ".join(VERS)}.')
        w = self.get('logo_width', width); lg = Image.open(os.path.join(LOGOS, v[0]))
        return self.H - bottom - w * lg.height / lg.width

    def beat(self, *a, **k):
        self.lines.append(heartbeat(self.post, *a, **k))

    def button(self, text, x, bottom, w=None, size=B_, align='left'):
        if not text:
            return
        if has_emoji(text, False):
            text = no_emoji(text, False); self.notes.append('Emoji were taken out of the button.')
        bs = Style('GoogleSansFlex-700', size, 1)
        maxw = w or self.W - x - 70
        while bs.f.getlength(text) + 2 * 1.4 * bs.size > maxw and bs.size > 22:
            bs = Style('GoogleSansFlex-700', bs.size * .94, 1)
        if bs.f.getlength(text) + 2 * 1.4 * bs.size > maxw:
            raise BrandRuleError('The button text is too long to fit. Shorten it.')
        tw = bs.f.getlength(text); pw = w or tw + 2 * 1.4 * bs.size; ph = bs.size * 2.8
        y = self.H - bottom - ph
        d = ImageDraw.Draw(self.post)
        d.rounded_rectangle((x - 1, y + 2, x - 1 + pw, y + 2 + ph), ph / 2, fill=hexrgb('ink'))
        d.rounded_rectangle((x, y, x + pw, y + ph), ph / 2, fill=hexrgb('coral'))
        tx = x + (pw - tw) / 2; ty = y + .9 * bs.size + bs.baseline()
        d.text((tx - 1, ty + 2), text, font=bs.f, fill=hexrgb('ink'), anchor='ls')
        d.text((tx, ty), text, font=bs.f, fill=hexrgb('white'), anchor='ls')
        self.btn = (x - 1, y, x + pw, y + ph + 2)
        return y

    def avatar(self, x, y, size, ring, ring_col):
        a = self.s.get('avatar'); name = self.s.get('name') or ''
        d = ImageDraw.Draw(self.post)
        d.ellipse((x, y, x + size, y + size), fill=hexrgb(ring_col))
        inner = size - 2 * ring
        if a and os.path.exists(str(a)):
            ph = ImageOps.fit(_open(a).convert('RGBA'), (int(inner), int(inner)))
            m = Image.new('L', (int(inner) * 3,) * 2, 0); ImageDraw.Draw(m).ellipse((0, 0, int(inner) * 3, int(inner) * 3), fill=255)
            ph.putalpha(m.resize(ph.size, Image.LANCZOS)); paste(self.post, ph, x + ring, y + ring)
        else:
            d.ellipse((x + ring, y + ring, x + size - ring, y + size - ring), fill=hexrgb('teal'))
            ini = font('GoogleSansFlex-680', size * .42)
            d.text((x + size / 2, y + size / 2), (str(a or name or 'E')[0]).upper(), font=ini, fill=hexrgb('white'), anchor='mm')

    def person(self, x, y, size, ring, ring_col, name_col, cite_col, maxw):
        """Reviewer photo + name + where the review is from."""
        self.avatar(x, y, size, ring, ring_col)
        nm = Style('MozillaText-460', B_, 1.4); ct = Style('MozillaText-460', B_ * .8, 1.4)
        name, cite = self.get('name', ''), self.get('cite', '')
        if not name and self.get('sub'):
            parts = [p.strip() for p in self.s['sub'].split('·')]; name, cite = parts[0], ' · '.join(parts[1:])
        tx = x + size + 28; h = (nm.line_h() if name else 0) + (ct.line_h() if cite else 0)
        ty = y + (size - h) / 2
        if name:
            self.text(name, nm, tx, ty, maxw - size - 28, name_col); ty += nm.line_h()
        if cite:
            self.text(cite, ct, tx, ty, maxw - size - 28, cite_col)

    def quote(self, t):
        return '“' + t.strip().strip('"“”') + '”'

    def finish(self, out):
        ink = [r for r in [self.txt.getbbox(), self.btn, self.logo_box] + self.lines if r]
        try:
            face_check(self.faces, layer=self.txt, what='The text')
            face_check(self.faces, rect=self.btn, what='The button')
            face_check(self.faces, rect=self.logo_box, what='The logo')
            for b in self.lines:
                face_check(self.faces, rect=b, what='The heartbeat line')
        except FaceClash as e:
            e.rects = ink; raise
        for b in self.lines:
            if self.btn and _hits(self.btn, (b[0], b[1] - 40, b[2], b[3] + 40)):
                raise BrandRuleError('The heartbeat line must stay at least 40px from the button.')
        tb = self.txt.getbbox()
        if tb and (tb[0] < 8 or tb[2] > self.W - 8 or tb[3] > self.H - 8):
            raise BrandRuleError('The text runs off the post. Shorten it.')
        if tb and self.logo_box and _hits(tb, (self.logo_box[0] - 24, self.logo_box[1] - 24, self.logo_box[2] + 24, self.logo_box[3] + 24)):
            raise BrandRuleError('The text runs into the logo. Shorten the text or leave the logo off.')
        self.post.alpha_composite(self.txt)
        post = self.post.convert('RGB')
        if out is None:
            return post, self.notes
        post.save(out, **({'quality': 92} if out.lower().endswith(('.jpg', '.jpeg')) else {}))
        return out, self.notes


def _phone_accent(t):
    m = re.search(r'\(?\d{3}\)?[\s.-]?\d{3}-\d{4}', t or '')
    return [m.group()] if m else []


def _seps(t):
    return re.sub(r'\s*(?:·|\|)\s*', ' ♥ ', t or '')


# --- A: photo on top, heartbeat line as its border, text on the panel
def _heartbeat_photo(L):
    light = L.bg in ('cream', 'white', 'sand', 'mint')
    L.photo(0, 0, 1080, 700)
    L.beat(0, 630, 1080, 140, 'coral', 12, beat_at=.62)
    hl_col, acc_col = ('coral', 'navy') if light else ('coral', 'white')
    body_col = 'navy' if light else 'cream'
    lt = L.logo_top(BG_LOGO.get(L.bg, 'navy'), 60)
    sb = Style('MozillaText-460', B_, 1.34, .0125)
    sub = L.get('sub', ''); sub_h = measure(sub, sb, 952) + 26 if sub else 0
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, 952, lt - 40 - 770 - sub_h, accents=L.accents())
    h = L.text(L.s['headline'], hl, 64, 770, 952, hl_col, L.accents(), acc_col)
    if sub:
        L.text(sub, sb, 64, 770 + h + 26, 952, body_col, _phone_accent(sub), 'coral')
    L.logo(BG_LOGO.get(L.bg, 'navy'), 64, 60)


# --- B: review on cream, coral bar, logo heart, teal heartbeat
def _review_heart(L):
    ImageDraw.Draw(L.post).rectangle((0, 0, 1080, 28), fill=hexrgb('coral'))
    paste(L.post, heart(150, 'coral'), 70, 120)
    L.beat(0, 1350 - 250 - 90, 1080, 90, 'teal', 8, beat_at=.7)
    q = L.quote(L.get('headline', ''))
    qs = L.fit(q, 'GoogleSansFlex-570', 88, 1.25, 940, 1010 - 40 - 320 - B_ * 1.3 - 120, what='quote')
    h = L.text(q, qs, 70, 320, 940, 'navy')
    L.person(70, 320 + h + B_ * 1.3, 120, 6, 'coral', 'navy', 'slate', 940)
    L.logo('cream', 70, 70)


# --- C: photo inside the logo heart, centered headline, facts with heart jewels
def _heart_photo(L):
    hp = heart_poly(160, 80, 760)
    L.photo(160, 80, 760, 723, inside=hp)
    body = _seps(L.get('sub', ''))
    sb = Style('MozillaText-460', B_, 1.34, .0125); sb.hs = .72
    if body:
        bh = measure(body, sb, 840)
        L.text(body, sb, 120, 1350 - 120 - bh, 840, 'cream' if L.bg in DARK else 'navy', acc='coral', align='center', hc='coral')
    top_limit = 1350 - 120 - (bh if body else 0) - 60
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 80, 1.02, 840, top_limit - 840, accents=L.accents())
    hh = measure(L.s['headline'], hl, 840, L.accents())
    L.text(L.s['headline'], hl, 120, top_limit - hh, 840, 'coral', L.accents(), 'white' if L.bg in DARK else 'navy', align='center')


# --- D: story, photo over navy, heartbeat border ending in the heart, full-width button
def _story_heartbeat(L):
    L.photo(0, 0, 1080, 1150)
    L.beat(0, 1070, 1080, 160, 'coral', 12, beat_at=.2, heart_end=True, gap=34, hx=-70)
    btn = L.get('button', 'Reserve Your Seat!')
    btop = 1920 - 150 - B_ * 2.8 if btn else 1920 - 150
    sb = Style('MozillaText-460', B_, 1.34, .0125)
    sub = L.get('sub', ''); sub_h = measure(sub, sb, 940) + 26 if sub else 0
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 96.8, 1.02, 940, btop - 80 - 1330 - sub_h, accents=L.accents())
    h = L.text(L.s['headline'], hl, 70, 1330, 940, 'cream', L.accents(), 'coral')
    if sub:
        L.text(sub, sb, 70, 1330 + h + 26, 940, 'cream', _phone_accent(sub), 'coral')
    L.button(btn, 50, 150, w=980)
    if L.get('logo') not in (None, 'none'):
        L.logo('navy', 70, 150 + (B_ * 2.8 + 60 if btn else 0), 340)


# --- E: price on cream, giant coral number, heartbeat line
def _price(L):
    L.beat(0, 1035, 1080, 90, 'coral', 8, beat_at=.72)
    ns = L.fit(str(L.get('number', '$2,500')), 'GoogleSansFlex-680', 202.4, 1.02, 940, 230, what='price')
    y = 110 + L.text(str(L.s.get('number', '$2,500')), ns, 70, 110, 940, 'coral')
    sb = Style('MozillaText-460', B_, 1.34, .0125)
    sub = L.get('sub', ''); sub_h = measure(sub, sb, 940) + B_ * 1.3 if sub else 0
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, 940, 1035 - 40 - y - B_ * .6 - sub_h, accents=L.accents())
    y += B_ * .6; y += L.text(L.s['headline'], hl, 70, y, 940, 'navy', L.accents(), 'coral')
    if sub:
        L.text(sub, sb, 70, y + B_ * 1.3, 940, 'ink', _phone_accent(sub), 'coral')
    L.logo('cream', 70, 70)


# --- F: curriculum, two columns of heart bullets on navy
def _curriculum(L):
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, 940, 260, accents=L.accents())
    hh = L.text(L.s['headline'], hl, 70, 100, 940, 'cream', L.accents(), 'coral')
    items = [i.strip() for i in (L.get('items') or []) if i.strip()]
    if not items:
        raise BrandRuleError('The curriculum layout needs items (a list of 4 to 8 short topics).')
    if len(items) > 10:
        raise BrandRuleError('The curriculum layout fits up to 10 items.')
    lt = L.logo_top('navy', 70)
    close = L.get('sub', ''); cs = Style('MozillaText-460', B_, 1.34, .0125)
    close_y = lt - 100 - (measure(close, cs, 940) if close else 0)
    top = max(400, 100 + hh + 70); colw = (940 - 40) / 2
    rows = -(-len(items) // 2)
    size = B_ * 1.1
    while True:
        st = Style('GoogleSansFlex-570', size, 1.25)
        rh = [max(measure(items[r * 2 + k], st, colw - 60) for k in range(2) if r * 2 + k < len(items)) for r in range(rows)]
        if top + sum(rh) + 34 * (rows - 1) <= close_y - 50 or size < B_ * .75:
            break
        size *= .95
    y = top
    for r in range(rows):
        for k in range(2):
            i = r * 2 + k
            if i < len(items):
                x = 70 + k * (colw + 40)
                paste(L.txt, heart(40, 'coral'), x, y + st.size * 1.25 * .5 - 19)
                L.text(items[i], st, x + 60, y, colw - 60, 'cream')
        y += rh[r] + 34
    if close:
        L.text(close, cs, 70, close_y, 940, 'coral')
    L.logo('navy', 70, 70)


# --- G: "is this for you" checklist, white cards with teal checks on mint
def _checklist(L):
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, 940, 210, accents=L.accents())
    hh = L.text(L.s['headline'], hl, 70, 100, 940, 'navy', L.accents(), 'teal')
    items = [i.strip() for i in (L.get('items') or []) if i.strip()]
    if not items or len(items) > 5:
        raise BrandRuleError('The checklist layout needs 1 to 5 items.')
    lt = L.logo_top('mint', 70); top = max(330, 100 + hh + 60)
    size = B_ * 1.05
    while True:
        st = Style('GoogleSansFlex-570', size, 1.25)
        hs = [max(54, measure(t, st, 940 - 72 - 54 - 26)) + 60 for t in items]
        if top + sum(hs) + 30 * (len(items) - 1) <= lt - 50 or size < B_ * .7:
            break
        size *= .95
    d = ImageDraw.Draw(L.post); y = top
    for t, h in zip(items, hs):
        d.rounded_rectangle((70, y, 1010, y + h), 28, fill=hexrgb('white'))
        cy = y + h / 2
        ci = Image.new('RGBA', (162, 162), (0, 0, 0, 0)); cd = ImageDraw.Draw(ci)
        cd.ellipse((0, 0, 161, 161), fill=hexrgb('teal'))
        cd.line([(45, 84), (69, 108), (117, 57)], fill=hexrgb('white'), width=18, joint='curve')
        for px, py in ((45, 84), (117, 57)):
            cd.ellipse((px - 9, py - 9, px + 9, py + 9), fill=hexrgb('white'))
        paste(L.post, ci.resize((54, 54), Image.LANCZOS), 106, cy - 27)
        th = measure(t, st, 940 - 72 - 54 - 26)
        L.text(t, st, 106 + 54 + 26, cy - th / 2, 940 - 72 - 54 - 26, 'navy')
        y += h + 30
    L.logo('mint', 70, 70)


# --- H: review on coral, giant ink quote mark, white stars, ink-ringed photo
def _review_coral(L):
    P = 110
    q = font('GoogleSansFlex-680', 200)
    ImageDraw.Draw(L.post).text((P, 100 + 160), '“', font=q, fill=hexrgb('ink'), anchor='ls')
    sw = 84; gap = 12
    for i in range(5):
        paste(L.post, star(sw, 'white'), 1080 - P - 5 * sw - 4 * gap + i * (sw + gap), 100)
    lt = L.logo_top('coral', 60)
    qt = L.get('headline', '').strip().strip('"“”')  # the giant quote mark opens it
    qs = L.fit(qt, 'GoogleSansFlex-570', 80, 1.25, 1080 - 2 * P, lt - 50 - 270 - 40 - 100, what='quote')
    h = L.text(qt, qs, P, 270, 1080 - 2 * P, 'white')
    s = dict(L.s)
    if s.get('cite'):
        s['cite'] = re.sub(r'\bgoogle review\b', 'Google Review', s['cite'], flags=re.I)
    L.s = s
    L.person(P, 270 + h + 40, 100, 6, 'ink', 'white', 'ink', 1080 - 2 * P)
    L.logo('coral', P, 60)


# --- I: stat on teal, giant white number, white logo with the coral heart
def _stat_teal(L):
    ns = L.fit(str(L.get('number', '')), 'GoogleSansFlex-680', 299.2, .9, 940, 330, what='number')
    L.text(str(L.s['number']), ns, 70, 150, 940, 'white')
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, 940, 240, accents=L.accents())
    hh = L.text(L.s['headline'], hl, 70, 540, 940, 'white', L.accents(), 'ink')
    if L.get('sub'):
        sb = Style('MozillaText-460', B_, 1.34, .0125)
        lt = L.logo_top('teal-white', 70)
        y = max(800, 540 + hh + 50)
        sb = L.fit(L.s['sub'], 'MozillaText-460', B_, 1.34, 940, lt - 40 - y, .0125, what='supporting line')
        L.text(L.s['sub'], sb, 70, y, 940, 'mint')
    L.logo('teal-white', 70, 70)


# --- J: square, photo strip on the left, coral divider, text on ink
def _square_split(L):
    L.photo(0, 0, 440, 1080)
    ImageDraw.Draw(L.post).rectangle((440, 0, 449, 1080), fill=hexrgb('coral'))
    lt = L.logo_top('ink', 70, 300)
    sb = Style('MozillaText-460', B_, 1.34, .0125)
    sub = L.get('sub', ''); sub_h = measure(sub, sb, 510) + B_ * 1.3 if sub else 0
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, 510, lt - 40 - 90 - sub_h, accents=L.accents())
    h = L.text(L.s['headline'], hl, 510, 90, 510, 'cream', L.accents(), 'coral')
    if sub:
        L.text(sub, sb, 510, 90 + h + B_ * 1.3, 510, '#c9d3dd', _phone_accent(sub), 'coral')
    L.logo('ink', 510, 70, 300)


# --- K: FAQ card on sand
def _faq_card(L):
    lt = L.logo_top('sand', 70)
    x, w = 70 + 60, 940 - 120
    sub = L.get('sub', ''); body = L.get('body', '')
    ss = Style('GoogleSansFlex-570', B_ * 1.35, 1.25); bs = Style('MozillaText-460', B_, 1.34, .0125)
    extra = (B_ * 1.1 * 2 + 8) + (measure(sub, ss, w) if sub else 0) + (B_ * .8 + measure(body, bs, w) if body else 0)
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, w, lt - 50 - 110 - 128 - extra, accents=L.accents())
    hh = measure(L.s['headline'], hl, w, L.accents())
    card_h = 64 * 2 + hh + extra
    ImageDraw.Draw(L.post).rounded_rectangle((70, 110, 1010, 110 + card_h), 36, fill=hexrgb('cream'))
    y = 110 + 64; y += L.text(L.s['headline'], hl, x, y, w, 'navy', L.accents(), 'coral')
    y += B_ * 1.1; ImageDraw.Draw(L.post).rounded_rectangle((x, y, x + 120, y + 8), 4, fill=hexrgb('coral')); y += 8 + B_ * 1.1
    if sub:
        y += L.text(sub, ss, x, y, w, 'navy')
    if body:
        L.text(body, bs, x, y + B_ * .8, w, 'ink')
    L.logo('sand', 70, 70)


# --- L: story, founder photo over cream, coral heartbeat, all-coral logo
def _story_founder(L):
    L.photo(0, 0, 1080, 1000, focus=30)
    L.beat(0, 920, 1080, 160, 'coral', 12, beat_at=.75)
    lt = L.logo_top('one-coral', 90, 340)
    sb = Style('MozillaText-460', B_ * .9, 1.34, .0125)
    sub = L.get('sub', ''); sub_h = measure(sub, sb, 940) + B_ * 1.1 if sub else 0
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 83.6, 1.02, 940, lt - 50 - 1095 - sub_h, accents=L.accents())
    h = L.text(L.s['headline'], hl, 70, 1095, 940, 'navy', L.accents(), 'coral')
    if sub:
        L.text(sub, sb, 70, 1095 + h + B_ * 1.1, 940, 'ink', _phone_accent(sub), 'coral')
    L.logo('one-coral', 70, 90, 340)


# --- M: photo in a rounded frame on navy
def _framed_photo(L):
    L.photo(60, 60, 960, 720, radius=36, focus=45)
    lt = L.logo_top('navy', 70)
    hl = L.fit(L.get('headline', ''), 'GoogleSansFlex-680', 88, 1.02, 940, lt - 50 - 850, accents=L.accents())
    L.text(L.s['headline'], hl, 70, 850, 940, 'cream', L.accents(), 'coral')
    L.logo('navy', 70, 70)


# --- N: review story on navy, heartbeat clear of the button
def _review_story(L):
    P = 110
    paste(L.post, heart(130, 'coral'), P, 150)
    btn = L.get('button', 'Reserve Your Seat!')
    L.beat(0, 1330, 1080, 120, 'coral', 10, beat_at=.3)
    qt = L.quote(L.get('headline', ''))
    qs = L.fit(qt, 'GoogleSansFlex-570', 76, 1.25, 1080 - 2 * P, 1330 - 60 - 330 - B_ * 1.3 - 110, what='quote')
    h = L.text(qt, qs, P, 330, 1080 - 2 * P, 'cream')
    L.person(P, 330 + h + B_ * 1.3, 110, 6, 'coral', 'cream', '#c9d3dd', 1080 - 2 * P)
    L.button(btn, P, 280, w=1080 - 2 * P, size=B_ * 1.1)
    L.logo('navy', P, 72, 340)


LAB = {
    'heartbeat_photo': ((1080, 1350), 'navy', _heartbeat_photo),
    'review_heart':    ((1080, 1350), 'cream', _review_heart),
    'heart_photo':     ((1080, 1350), 'navy', _heart_photo),
    'story_heartbeat': ((1080, 1920), 'navy', _story_heartbeat),
    'price':           ((1080, 1350), 'cream', _price),
    'curriculum':      ((1080, 1350), 'navy', _curriculum),
    'checklist':       ((1080, 1350), 'mint', _checklist),
    'review_coral':    ((1080, 1350), 'coral', _review_coral),
    'stat_teal':       ((1080, 1350), 'teal', _stat_teal),
    'square_split':    ((1080, 1080), 'ink', _square_split),
    'faq_card':        ((1080, 1350), 'sand', _faq_card),
    'story_founder':   ((1080, 1920), 'cream', _story_founder),
    'framed_photo':    ((1080, 1350), 'navy', _framed_photo),
    'review_story':    ((1080, 1920), 'navy', _review_story),
}
LAB_BG = {'heartbeat_photo': ('navy', 'ink', 'cream')}  # the only lab layouts that take another background
ALL_LAYOUTS = list(LAYOUTS) + list(LAB)
PHOTO_LAYOUTS = [l for l in LAYOUTS if LAYOUTS[l].get('bg', 'photo') == 'photo' and LAYOUTS[l].get('kind') != 'logo'] + \
    ['heartbeat_photo', 'heart_photo', 'story_heartbeat', 'square_split', 'story_founder', 'framed_photo']


def _lab(lay, spec, out):
    (W, H), bg, fn = LAB[lay]
    if spec.get('bg') and spec['bg'] != bg and spec['bg'] not in LAB_BG.get(lay, ()):
        raise BrandRuleError(f'The {lay} layout keeps its own {bg} background.')
    s = dict(spec)
    for k in ('headline', 'sub', 'body'):
        if isinstance(s.get(k), str):
            s[k] = no_emoji(s[k])
    L = _Lab(lay, s, W, H, bg)
    if any(isinstance(spec.get(k), str) and has_emoji(spec[k]) for k in ('headline', 'sub', 'body')):
        L.notes.append('Emoji were taken out: the brand fonts have no emoji. Put them in the caption.')
    try:
        fn(L)
        return L.finish(out)
    except FaceClash as e:
        if spec.get('_avoid') is not None or not e.rects:
            raise
        return _lab(lay, {**spec, '_avoid': e.rects}, out)


def fits(spec, layouts=None):
    """Which layouts can show this photo and text without breaking a rule (faces included)."""
    ok = []
    if layouts is None:
        layouts = PHOTO_LAYOUTS if spec.get('photo') else [l for l in ALL_LAYOUTS if l not in PHOTO_LAYOUTS]
    for lay in layouts:
        try:
            make({**spec, 'layout': lay}, None); ok.append(lay)
        except BrandRuleError:
            pass
        except Exception:
            pass
    return ok


if __name__ == '__main__':
    import sys, json
    p, n = make(json.load(open(sys.argv[1])), sys.argv[2] if len(sys.argv) > 2 else 'post.png')
    print(p); [print('note:', x) for x in n]
