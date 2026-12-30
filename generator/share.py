"""Share pictures (1200x630) drawn by the site itself: one per module and one neutral.

Needs Pillow and the fonts in brand/fonts. Same input gives the same file, byte for byte.
"""
import hashlib
import io
import os

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
except ImportError:
    Image = None

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_BOLD = os.path.join(HERE, "brand", "fonts", "Lato-Bold.ttf")
FONT_REGULAR = os.path.join(HERE, "brand", "fonts", "Lato-Regular.ttf")
LOGO = os.path.join(HERE, "brand", "logo-800.png")

W, H = 1200, 630
CARD_W, CARD_H = 600, 315
PURPLE = (113, 75, 103)
PURPLE_DARK = (91, 58, 83)
GOLD = (212, 162, 76)
WHITE = (255, 255, 255)
SOFT = (236, 226, 233)
FREE_BG = (227, 244, 234)
FREE_TEXT = (20, 108, 67)
MARGIN = 64
SS = 4
RIGHT_GAP = 50


def available():
    return Image is not None and all(os.path.isfile(p) for p in (FONT_BOLD, FONT_REGULAR, LOGO))


def source_hash():
    h = hashlib.sha1()
    for p in (os.path.abspath(__file__), FONT_BOLD, FONT_REGULAR, LOGO):
        with open(p, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def font(path, size):
    return ImageFont.truetype(path, size)


def wrap(draw, text, fnt, max_w):
    """Greedy word wrap; None when a single word is wider than max_w."""
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        if draw.textlength(word, font=fnt) > max_w:
            return None
        cur = word
    if cur:
        lines.append(cur)
    return lines


def fit(draw, text, path, max_w, sizes, max_lines):
    """Largest size whose wrapped text has at most max_lines lines."""
    for size in sizes:
        fnt = font(path, size)
        lines = wrap(draw, text, fnt, max_w)
        if lines is not None and len(lines) <= max_lines:
            return fnt, lines, size
    return None


def rounded_mask(size, radius):
    big = Image.new("L", (size[0] * SS, size[1] * SS), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius * SS, fill=255)
    return big.resize(size, Image.LANCZOS)


def background():
    col = Image.new("RGB", (1, H))
    for y in range(H):
        t = max(0.0, (y - H * 0.35) / (H * 0.65))
        col.putpixel((0, y), tuple(round(PURPLE[i] + (PURPLE_DARK[i] - PURPLE[i]) * t) for i in range(3)))
    return col.resize((W, H), Image.NEAREST)


def brand_row(im, draw, y=44, logo_size=60):
    logo = Image.open(LOGO).convert("RGBA")
    # the logo tile has the page colour, so only its mark is kept
    mark = logo.crop((100, 230, 700, 570))
    mh = logo_size
    mw = round(mark.width * mh / mark.height)
    mark = mark.resize((mw, mh), Image.LANCZOS)
    r, g, b, _ = mark.split()
    rgb = Image.merge("RGB", (r, g, b))
    alpha = Image.eval(rgb.convert("L"), lambda v: 0)
    src = rgb.load()
    a = alpha.load()
    for yy in range(mh):
        for xx in range(mw):
            p = src[xx, yy]
            d = max(abs(p[0] - PURPLE[0]), abs(p[1] - PURPLE[1]), abs(p[2] - PURPLE[2]))
            a[xx, yy] = min(255, d * 4)
    im.paste(rgb, (MARGIN - 6, y), alpha)
    x = MARGIN - 6 + mw + 14
    f1 = font(FONT_BOLD, 38)
    draw.text((x, y + mh // 2), "Tamadoo", font=f1, fill=WHITE, anchor="lm")
    x += draw.textlength("Tamadoo", font=f1) + 14
    draw.text((x, y + mh // 2 + 3), "Odoo Apps", font=font(FONT_REGULAR, 26), fill=SOFT, anchor="lm")


def pill(im, draw, x, y, text, bg, fg, size=26, pad=18, height=46):
    fnt = font(FONT_BOLD, size)
    w = round(draw.textlength(text, font=fnt)) + pad * 2
    tile = Image.new("RGB", (w, height), bg)
    im.paste(tile, (x, y), rounded_mask((w, height), height // 2))
    draw.text((x + w // 2, y + height // 2), text, font=fnt, fill=fg, anchor="mm")
    return x + w


def trim_blank_bottom(shot):
    """Drop an empty lower part (a short list on a blank page) so the content is shown larger."""
    w, h = shot.size
    bg = shot.getpixel((w // 2, h - 3))
    diff = ImageChops.difference(shot, Image.new("RGB", shot.size, bg)).convert("L")
    box = diff.point(lambda v: 255 if v > 14 else 0).getbbox()
    if not box:
        return shot
    keep = max(box[3] + round(h * 0.04), round(w / 3.4))
    return shot.crop((0, 0, w, keep)) if keep < h * 0.85 else shot


def paste_shot(im, shot, box):
    """Screenshot in a white frame with a soft shadow.

    Desktop screens keep their left part and may run off the right edge; phone
    screens keep their top part and run off the bottom edge.
    """
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    shot = shot.convert("RGB")
    border = 6
    if shot.width / shot.height < 0.75:
        w = 300
        h = round(shot.height * w / shot.width)
        x, y = x0 + (bw - RIGHT_GAP - w) // 2, y0 - 8
    else:
        shot = trim_blank_bottom(shot)
        scale = min(bh / shot.height, 1.6, bw / (0.78 * shot.width))
        w, h = round(shot.width * scale), round(shot.height * scale)
        x = x0 + max(0, (bw - RIGHT_GAP - w) // 2)
        y = y0 + (bh - h) // 2
    shot = shot.resize((w, h), Image.LANCZOS)
    fw, fh = w + border * 2, h + border * 2
    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((x - border, y - border + 10, x - border + fw, y - border + fh + 10), 18, fill=150)
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    im.paste((40, 22, 36), (0, 0), shadow)
    im.paste(Image.new("RGB", (fw, fh), WHITE), (x - border, y - border), rounded_mask((fw, fh), 16))
    im.paste(shot, (x, y), rounded_mask((w, h), 10))


def encode(im):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88, optimize=True, subsampling=0)
    return buf.getvalue()


def card_of(im):
    return im.resize((CARD_W, CARD_H), Image.LANCZOS)


def module_picture(title, summary, versions, free, category, shot_bytes):
    """Return the 1200x630 image. Raises ValueError when the text cannot fit."""
    im = background()
    draw = ImageDraw.Draw(im)
    brand_row(im, draw)

    shot = None
    if shot_bytes:
        shot = Image.open(io.BytesIO(shot_bytes))
        shot.load()
    text_w = 500 if shot is not None else W - 2 * MARGIN
    top, bottom = 136, 500

    if shot is not None:
        paste_shot(im, shot, (612, 92, W, 512))

    chosen = None
    for max_title_lines in (2, 3, 4):
        t = fit(draw, title, FONT_BOLD, text_w, (64, 58, 52, 48, 44, 40, 36), max_title_lines)
        if not t:
            continue
        t_font, t_lines, t_size = t
        t_lh = round(t_size * 1.14)
        room = bottom - top - len(t_lines) * t_lh - 22
        for s_size in (30, 28, 26, 24, 22, 20):
            s_font = font(FONT_REGULAR, s_size)
            s_lines = wrap(draw, summary, s_font, text_w)
            s_lh = round(s_size * 1.36)
            if s_lines is not None and len(s_lines) * s_lh <= room:
                chosen = (t_font, t_lines, t_lh, s_font, s_lines, s_lh)
                break
        if chosen:
            break
    if not chosen:
        raise ValueError("share picture text does not fit: %r / %r" % (title, summary))
    t_font, t_lines, t_lh, s_font, s_lines, s_lh = chosen
    block = len(t_lines) * t_lh + 22 + len(s_lines) * s_lh
    y = top + (bottom - top - block) // 2
    draw.rectangle((MARGIN, y - 22, MARGIN + 72, y - 17), fill=GOLD)
    for line in t_lines:
        draw.text((MARGIN, y), line, font=t_font, fill=WHITE)
        y += t_lh
    y += 22
    for line in s_lines:
        draw.text((MARGIN, y), line, font=s_font, fill=SOFT)
        y += s_lh

    x = pill(im, draw, MARGIN, 530, "Odoo " + versions, WHITE, PURPLE)
    if free:
        x = pill(im, draw, x + 12, 530, "Free", FREE_BG, FREE_TEXT)
    cat_font = font(FONT_REGULAR, 26)
    if x + 18 + draw.textlength(category, font=cat_font) <= W - MARGIN:
        draw.text((x + 18, 553), category, font=cat_font, fill=SOFT, anchor="lm")

    return im


def neutral_picture(categories):
    im = background()
    draw = ImageDraw.Draw(im)
    brand_row(im, draw)
    y = 168
    draw.rectangle((MARGIN, y - 22, MARGIN + 72, y - 17), fill=GOLD)
    f = font(FONT_BOLD, 76)
    for line in ("Apps for Odoo,", "made in Indonesia"):
        draw.text((MARGIN, y), line, font=f, fill=WHITE)
        y += 88
    y += 14
    draw.text((MARGIN, y), "On the official Odoo Apps Store", font=font(FONT_REGULAR, 32), fill=SOFT)
    x, y = MARGIN, 458
    fnt = font(FONT_BOLD, 24)
    for name in categories:
        w = round(draw.textlength(name, font=fnt)) + 36
        if x + w > W - MARGIN:
            x, y = MARGIN, y + 58
        pill(im, draw, x, y, name, WHITE, PURPLE, size=24)
        x += w + 12
    return im
