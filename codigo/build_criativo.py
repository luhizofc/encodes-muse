#!/usr/bin/env python3
"""Builder genérico de criativo vertical formato "anúncio de app" (estilo Cobrô):
uma cena por frase, personagem 3D vinyl toy por cena, animação presa ao tempo
de cada segmento de narração, cortes whip, legenda queimada em faixa própria,
sem música (narração + efeitos curtos). Dirigido por config.json no pacote.

Uso: python3 build_criativo.py <dir-do-pacote>
O pacote precisa de: config.json, narracao/fast/*.mp3, personagens/*.png,
fontes/*.ttf, sfx/*.wav. Saídas no próprio pacote: o mp4 de config["saida"],
folha-contato.png e summary-criativo.json.
"""
import json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

PKG = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
CFG = json.load(open(os.path.join(PKG, "config.json")))
W, H, FPS = 1080, 1920, int(CFG.get("fps", 30))
TAIL = float(CFG.get("tail", 0.30))

NAVY = (22, 35, 63); NAVY2 = (11, 16, 28); PAINEL = (16, 22, 35)
GOLD = (201, 147, 43); GOLD_L = (232, 179, 75); GOLD_PALE = (255, 217, 122)
IVORY_T = (253, 248, 236); IVORY_B = (246, 233, 203)
WHITE = (255, 255, 255); GREEN = (47, 191, 113); RED = (235, 84, 84)
MUTED_TXT = (90, 102, 128)

FD = os.path.join(PKG, "fontes")
FMEB = os.path.join(FD, "Montserrat-ExtraBold.ttf")
FINT = os.path.join(FD, "Inter-Regular.ttf")

def font(p, size, var=None):
    f = ImageFont.truetype(p, size)
    if var:
        try: f.set_variation_by_name(var)
        except Exception: pass
    return f

def FTitle(size): return font(FMEB, size)
def FBody(size, var="SemiBold"): return font(FINT, size, var)
def FBold(size): return font(FINT, size, "ExtraBold")

def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip())

CENAS = CFG["cenas"]
for c in CENAS:
    c["dur"] = probe(os.path.join(PKG, c["audio"]))
    c["slot"] = round((c["dur"] + TAIL) * FPS) / FPS
    c["n"] = int(round(c["slot"] * FPS))
STARTS = []
_acc = 0.0
for c in CENAS:
    STARTS.append(_acc); _acc += c["slot"]
TOTAL = _acc

# ---------------- fundo / grão ----------------
def make_bg(gold_full=False):
    im = Image.new("RGB", (W, H))
    px = np.zeros((H, W, 3), dtype=float)
    if gold_full:
        top, bot = np.array((240, 196, 96), float), np.array((201, 147, 43), float)
    else:
        top, bot = np.array(IVORY_T, float), np.array(IVORY_B, float)
    for y in range(H):
        t = y / H
        px[y, :, :] = top * (1 - t) + bot * t
    im = Image.fromarray(px.astype("uint8"))
    if not gold_full:  # brilho dourado suave atrás do personagem
        glow = Image.new("L", (W, H), 0)
        gd = ImageDraw.Draw(glow)
        gd.ellipse([540 - 620, 980 - 620, 540 + 620, 980 + 620], fill=90)
        glow = glow.filter(ImageFilter.GaussianBlur(220))
        gold_img = Image.new("RGB", (W, H), (255, 205, 92))
        im = Image.composite(gold_img, im, glow.point(lambda v: int(v * 0.55)))
    return im

BG = make_bg(False)
BG_GOLD = make_bg(True)
rng = np.random.default_rng(42)
GRAINS = []
for _ in range(4):
    n = rng.integers(0, 256, (H // 2, W // 2), dtype=np.uint8)
    g = Image.fromarray(n, "L").resize((W, H))
    GRAINS.append(g)

def grain(im, fi):
    return Image.blend(im, Image.merge("RGB", (GRAINS[fi % 4],) * 3), 0.02)

# ---------------- utilidades de desenho ----------------
def text_w(d, t, f):
    b = d.textbbox((0, 0), t, font=f)
    return b[2] - b[0]

def center_text(d, cx, y, t, f, fill):
    w = text_w(d, t, f)
    d.text((cx - w / 2, y), t, font=f, fill=fill)
    return w

def tracked_text(d, cx, y, t, f, fill, tracking=6):
    widths = [text_w(d, ch, f) for ch in t]
    total = sum(widths) + tracking * (len(t) - 1)
    x = cx - total / 2
    for ch, wch in zip(t, widths):
        d.text((x, y), ch, font=f, fill=fill)
        x += wch + tracking
    return total

def ease_out_back(x):
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2

def ease_out(x): return 1 - (1 - x) ** 3

def pop_scale(t, t0, dur=0.28):
    if t < t0: return 0.0
    if t > t0 + dur: return 1.0
    return ease_out_back((t - t0) / dur)

def safe_resize(img, s):
    nw, nh = int(img.width * s), int(img.height * s)
    if nw < 2 or nh < 2: return None
    return img.resize((nw, nh), Image.LANCZOS)

def wrap_text(d, t, f, max_w):
    words, lines, cur = t.split(), [], ""
    for w_ in words:
        cand = (cur + " " + w_).strip()
        if text_w(d, cand, f) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur); cur = w_
    if cur: lines.append(cur)
    return lines

def draw_caption(base, texto, fi):
    d = ImageDraw.Draw(base, "RGBA")
    f = FBody(45)
    lines = wrap_text(d, texto, f, W - 220)
    lh = 56
    band_h = len(lines) * lh + 40
    y1 = 1858; y0 = y1 - band_h
    d.rounded_rectangle([54, y0, W - 54, y1], radius=28, fill=(11, 16, 28, 225))
    y = y0 + 20
    for ln in lines:
        center_text(d, W / 2, y, ln, f, WHITE)
        y += lh
    return base

def draw_shadow(base, cx, base_y, w, squash=1.0):
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    rw, rh = w / 2, 34 * squash
    sd.ellipse([cx - rw, base_y - rh, cx + rw, base_y + rh], fill=(80, 58, 10, 110))
    sh = sh.filter(ImageFilter.GaussianBlur(16))
    base.paste(Image.alpha_composite(base.convert("RGBA"), sh).convert("RGB"), (0, 0))
    return base

def paste_char(base, char, cx, base_y, scale_w, t, entrada, treme):
    """char: PIL RGBA já recortado. Entrada quicando + flutuação + sombra."""
    target_w = scale_w
    ratio = target_w / char.width
    target_h = int(char.height * ratio)
    ent = min(1.0, t / 0.5)
    if entrada == "baixo":
        s = 0.55 + 0.45 * ease_out_back(ent)
        rise = (1 - ease_out(ent)) * 260
    else:  # esquerda
        s = 0.7 + 0.3 * ease_out(ent)
        rise = 0
    w2, h2 = int(target_w * s), int(target_h * s)
    cim = char.resize((w2, h2), Image.LANCZOS)
    bob = math.sin(t * 2.2) * 13 if ent >= 1.0 else 0
    sh_w = target_w * (0.82 if ent >= 1.0 else 0.6)
    base = draw_shadow(base, cx, base_y, sh_w, 1.0 - abs(bob) / 60)
    x = int(cx - w2 / 2)
    if entrada == "esquerda":
        x -= int((1 - ease_out(ent)) * 700)
    y = int(base_y - h2 + bob + rise)
    if treme:
        x += int(math.sin(t * 34) * 3.2)
    base.paste(cim, (x, y), cim)
    return base

def draw_title(base, linhas, t):
    d = ImageDraw.Draw(base)
    y = 196
    _dm = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    for i, ln in enumerate(linhas):
        size = 148 if ln.get("grande") else 88
        f = FTitle(size)
        while text_w(_dm, ln["t"], f) > W - 140 and size > 40:
            size -= 4
            f = FTitle(size)
        cor = GOLD if ln["cor"] == "gold" else NAVY
        s = pop_scale(t, 0.06 + i * 0.10)
        if s <= 0: 
            y += int(size * 1.14); continue
        # desenha com escala em volta do centro da linha
        tmp = Image.new("RGBA", (W, size + 40), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        center_text(td, W / 2, 4, ln["t"], f, cor + (255,))
        if s != 1.0:
            tmp2 = safe_resize(tmp, s)
            if tmp2 is not None:
                base.paste(tmp2, (int(W / 2 - tmp2.width / 2), int(y + (size + 40) / 2 - tmp2.height / 2)), tmp2)
        else:
            base.paste(tmp, (0, y), tmp)
        y += int(size * 1.14)
    return base

# ---------------- cenas ----------------
def cena_personagem(c, t, fi):
    im = BG.copy()
    im = draw_title(im, c["titulo"], t)
    char = Image.open(os.path.join(PKG, c["personagem"])).convert("RGBA")
    im = paste_char(im, char, W // 2, 1505, 800, t, c.get("entrada", "baixo"), c.get("treme", False))
    if "cartao" in c:
        ct = c["cartao"]
        s = pop_scale(t / c["slot"], ct["em"], 0.30)
        if s > 0:
            card = Image.new("RGBA", (520, 150), (0, 0, 0, 0))
            cd = ImageDraw.Draw(card)
            cd.rounded_rectangle([4, 4, 516, 146], radius=26, fill=(255, 255, 255, 255),
                                 outline=(230, 220, 198, 255), width=2)
            cd.ellipse([26, 40, 96, 110], fill=RED)
            cd.line([44, 58, 78, 92], fill=WHITE, width=11)
            cd.line([78, 58, 44, 92], fill=WHITE, width=11)
            cd.text((118, 34), ct["titulo"], font=FBold(40), fill=NAVY)
            cd.text((118, 86), ct["sub"], font=FBody(31), fill=MUTED_TXT)
            card2 = safe_resize(card, s)
            if card2 is not None:
                im.paste(card2, (W - 70 - card2.width, 560), card2)
    return im

def cena_logo(c, t, fi):
    frac = t / c["slot"]
    r = ease_out(min(1.0, t / 0.55)) * 1500
    im = BG.copy()
    if r > 1:
        ov = Image.new("RGB", (W, H), (0, 0, 0))
        m = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(m)
        md.ellipse([W/2 - r, 900 - r, W/2 + r, 900 + r], fill=255)
        im = Image.composite(BG_GOLD, im, m)
    d = ImageDraw.Draw(im)
    s = pop_scale(t, 0.32)
    if s > 0:
        f = FTitle(215)
        tmp = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        center_text(td, W / 2, 20, "ZOVIA", f, NAVY + (255,))
        tmp2 = safe_resize(tmp, s)
        if tmp2 is not None:
            im.paste(tmp2, (int(W/2 - tmp2.width/2), int(830 - tmp2.height/2)), tmp2)
        if frac > 0.38:
            d = ImageDraw.Draw(im)
            tracked_text(d, W / 2, 1010, "O CAMINHO E A VIDA · JO 14:6", FBody(37), NAVY, 5)
    return im

def phone_app(c, t):
    """Celular com a tela do app no estilo do protótipo (escuro + dourado)."""
    frac = t / c["slot"]
    pw, ph = 600, 1230
    ph_img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(ph_img)
    d.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=52, fill=NAVY2 + (255,))
    d.rounded_rectangle([14, 14, pw - 15, ph - 15], radius=44, fill=PAINEL + (255,))
    # cabeçalho
    d.text((44, 40), "ZOVIA", font=FTitle(44), fill=GOLD_L)
    tracked_text_right = "PILOTO"
    d.text((pw - 44 - text_w(d, tracked_text_right, FBody(26)), 54), tracked_text_right, font=FBody(26), fill=(154, 167, 189))
    # mapa (painel do protótipo)
    d.rounded_rectangle([36, 118, pw - 36, 470], radius=26, fill=(12, 34, 54, 255))
    pts = [(90, 410), (190, 330), (300, 350), (400, 250), (492, 190)]
    for i in range(len(pts) - 1):
        d.line([pts[i], pts[i + 1]], fill=GOLD_L, width=6)
    d.ellipse([78, 398, 102, 422], fill=(57, 217, 138, 255))
    d.ellipse([480, 178, 504, 202], fill=GOLD_PALE + (255,))
    d.text((44, 492), "Igreja Família do Reino", font=FBody(30), fill=(233, 237, 245))
    d.text((44, 532), "Culto de domingo", font=FBody(26), fill=(154, 167, 189))
    # cartão do Motora
    if frac > 0.06:
        s = pop_scale(frac, 0.06, 0.22)
        card = Image.new("RGBA", (pw - 72, 170), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle([0, 0, pw - 73, 169], radius=24, fill=(26, 35, 56, 255))
        cd.ellipse([22, 34, 122, 134], fill=GOLD)
        center_text(cd, 72, 56, "M", FTitle(58), NAVY2)
        cd.text((146, 30), "Motora a caminho", font=FBold(37), fill=(242, 244, 248))
        cd.text((146, 82), "a caminho de você", font=FBody(29), fill=(154, 167, 189))
        card2 = safe_resize(card, s)
        if card2 is not None:
            ph_img.paste(card2, (36 + (pw - 72 - card2.width) // 2, 596), card2)
    # selo verificado
    if frac > 0.34:
        s = pop_scale(frac, 0.34, 0.22)
        bw, bh = 452, 74
        badge = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(badge)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=37, fill=GREEN + (255,))
        bd.text((30, 17), "✓ Verificado pela igreja", font=FBold(36), fill=WHITE)
        badge2 = safe_resize(badge, s)
        if badge2 is not None:
            ph_img.paste(badge2, ((pw - badge2.width) // 2, 800), badge2)
    # faixa corrida de culto grátis
    if frac > 0.60:
        s = pop_scale(frac, 0.60, 0.22)
        bw, bh = pw - 72, 152
        ban = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(ban)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=24, fill=GOLD_L + (255,))
        bd.text((28, 18), "Corrida de culto", font=FBold(36), fill=NAVY2)
        bd.text((28, 68), "GRÁTIS pra você · R$ 0,00", font=FTitle(30), fill=NAVY2)
        bd.text((28, 108), "paga pela igreja parceira", font=FBody(25), fill=NAVY2)
        ban2 = safe_resize(ban, s)
        if ban2 is not None:
            ph_img.paste(ban2, (36 + (bw - ban2.width) // 2, 906), ban2)
    # botão
    d.rounded_rectangle([36, ph - 128, pw - 36, ph - 44], radius=24, fill=GOLD + (255,))
    center_text(d, pw / 2, ph - 108, "Quero participar", FBold(38), NAVY2)
    return ph_img

def cena_app(c, t, fi):
    im = BG.copy()
    ph = phone_app(c, t)
    im.paste(ph, ((W - ph.width) // 2, 268), ph)
    return im

def cena_palavras(c, t, fi):
    frac = t / c["slot"]
    im = BG.copy()
    d = ImageDraw.Draw(im)
    y = 190
    for p in c["palavras"]:
        s = pop_scale(frac, p["em"], 0.20)
        f = FTitle(150)
        if s > 0:
            tmp = Image.new("RGBA", (W, 190), (0, 0, 0, 0))
            td = ImageDraw.Draw(tmp)
            center_text(td, W / 2, 8, p["t"], f, NAVY + (255,))
            tmp2 = safe_resize(tmp, s)
            if tmp2 is not None:
                im.paste(tmp2, (int(W/2 - tmp2.width/2), int(y + 95 - tmp2.height/2)), tmp2)
        y += 168
    a = c["assinatura"]
    if frac > a["em"]:
        d = ImageDraw.Draw(im)
        tracked_text(d, W / 2, y + 26, a["t"], FBold(40), GOLD, 4)
    # brilho dourado acima da lanterna do carro
    char = Image.open(os.path.join(PKG, c["personagem"])).convert("RGBA")
    im = paste_char(im, char, W // 2, 1560, 880, t, "esquerda", False)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    pulse = 0.75 + 0.25 * math.sin(t * 3.2)
    gd.polygon([(540, 640), (400, 1010), (680, 1010)], fill=(255, 205, 92, int(52 * pulse)))
    glow = glow.filter(ImageFilter.GaussianBlur(38))
    im = Image.alpha_composite(im.convert("RGBA"), glow).convert("RGB")
    return im

def cena_final(c, t, fi):
    frac = t / c["slot"]
    im = BG_GOLD.copy()
    s = pop_scale(t, 0.05)
    if s > 0:
        tmp = Image.new("RGBA", (W, 320), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        center_text(td, W / 2, 20, "ZOVIA", FTitle(235), NAVY + (255,))
        tmp2 = safe_resize(tmp, s)
        if tmp2 is not None:
            im.paste(tmp2, (int(W/2 - tmp2.width/2), int(560 - tmp2.height/2)), tmp2)
    d = ImageDraw.Draw(im)
    tracked_text(d, W / 2, 730, "O CAMINHO COM VIDA", FBody(38), NAVY, 6)
    if frac > 0.10:
        d.text((0, 0), "", font=FBody(10))  # noop p/ ordem de desenho
        center_text(d, W / 2, 826, "esse vídeo foi feito por inteligência artificial", FBody(38), (70, 52, 8))
    if frac > 0.52:
        s2 = pop_scale(frac, 0.52, 0.22)
        bw, bh = 640, 128
        btn = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(btn)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=64, fill=NAVY2 + (255,))
        center_text(bd, bw / 2, 34, "COMENTA  ZOVIA", FBold(52), WHITE)
        btn2 = safe_resize(btn, s2)
        if btn2 is not None:
            im.paste(btn2, ((W - btn2.width) // 2, 1000 + (bh - btn2.height) // 2), btn2)
        d = ImageDraw.Draw(im)
        center_text(d, W / 2, 1180, "e saiba como participar do piloto", FBody(36), (70, 52, 8))
    return im

RENDER = {"personagem": cena_personagem, "logo": cena_logo, "app": cena_app,
          "palavras": cena_palavras, "final": cena_final}

# ---------------- render dos segmentos ----------------
def whip(prev_last, cur_first, k, n=6):
    """k=0..n-1: prev sai pra esquerda com blur horizontal, cur entra da direita."""
    p = (k + 1) / n
    canvas = Image.new("RGB", (W, H), IVORY_T)
    off_out = int(-W * 0.55 * p)
    out = prev_last.resize((int(W * (1 + 0.10 * p)), H)).filter(ImageFilter.GaussianBlur(2 + 10 * p))
    canvas.paste(out, (off_out, 0))
    off_in = int(W * 0.55 * (1 - p))
    inn = cur_first.resize((int(W * (1 + 0.10 * (1 - p))), H)).filter(ImageFilter.GaussianBlur(2 + 10 * (1 - p)))
    canvas.paste(inn, (off_in, 0))
    return canvas

os.makedirs(os.path.join(PKG, "segs"), exist_ok=True)
prev_last_path = None
contact = []
sfx_cues = []  # (arquivo, tempo_absoluto, volume)

for idx, c in enumerate(CENAS):
    seg_path = os.path.join(PKG, "segs", f"seg-{c['id']}.mp4")
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-an", "-c:v", "libx264", "-preset", "medium",
                            "-crf", "18", "-pix_fmt", "yuv420p", seg_path], stdin=subprocess.PIPE)
    fn = RENDER[c["tipo"]]
    first_frame = None
    mid_frame = None
    for fi in range(c["n"]):
        t = fi / FPS
        frame = fn(c, t, fi)
        frame = draw_caption(frame, c["legenda"], fi)
        frame = grain(frame, fi)
        if fi == 0: first_frame = frame.copy()
        if fi == c["n"] // 2: mid_frame = frame.copy()
        if idx > 0 and fi < 6 and prev_last_path:
            prev = Image.open(prev_last_path).convert("RGB")
            frame = whip(prev, first_frame, fi)
        enc.stdin.write(frame.tobytes())
        if fi == c["n"] - 1:
            frame.save(os.path.join(PKG, "segs", f"last-{c['id']}.png"))
            prev_last_path = os.path.join(PKG, "segs", f"last-{c['id']}.png")
    enc.stdin.close(); enc.wait()
    contact.append((c["id"], mid_frame))
    # cues de SFX
    st = STARTS[idx]
    if idx > 0: sfx_cues.append((CFG["sfx"]["whoosh"], st, 1.0))
    if c["tipo"] in ("personagem", "palavras"): sfx_cues.append((CFG["sfx"]["pop"], st + 0.03, 1.0))
    if c["tipo"] == "app":
        sfx_cues.append((CFG["sfx"]["ding"], st + c["slot"] * 0.36, 0.9))
        sfx_cues.append((CFG["sfx"]["ding"], st + c["slot"] * 0.62, 0.9))
    print(f"cena {c['id']} ok ({c['n']} frames, slot {c['slot']:.2f}s)", flush=True)

# folha de contato (meio de cada cena)
cols = 3
rows = math.ceil(len(contact) / cols)
tw, th = 360, 640
sheet = Image.new("RGB", (cols * tw, rows * th), (24, 24, 24))
for i, (cid, fr) in enumerate(contact):
    th_img = fr.resize((tw, th))
    sheet.paste(th_img, ((i % cols) * tw, (i // cols) * th))
sheet.save(os.path.join(PKG, "folha-contato.png"))

# ---------------- áudio: narração com respiros + SFX ----------------
sil = os.path.join(PKG, "segs", "sil.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                "anullsrc=r=44100:cl=stereo", "-t", str(TAIL), sil], check=True)
acmd = ["ffmpeg", "-v", "error", "-y"]
for c in CENAS:
    acmd += ["-i", os.path.join(PKG, c["audio"])]
acmd += ["-i", sil]
sil_idx = len(CENAS)
afilt, alabels = [], []
for i in range(len(CENAS)):
    afilt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[v{i}]")
    afilt.append(f"[{sil_idx}:a]aresample=44100,aformat=channel_layouts=stereo[s{i}]")
    alabels += [f"[v{i}]", f"[s{i}]"]
afilt.append("".join(alabels) + f"concat=n={len(alabels)}:v=0:a=1[out]")
narr = os.path.join(PKG, "segs", "narracao-full.mp3")
acmd += ["-filter_complex", ";".join(afilt), "-map", "[out]",
         "-c:a", "libmp3lame", "-q:a", "3", narr]
subprocess.run(acmd, check=True)

vid_list = os.path.join(PKG, "segs", "vconcat.txt")
with open(vid_list, "w") as f:
    for c in CENAS:
        f.write(f"file '{os.path.join(PKG, 'segs', 'seg-' + c['id'] + '.mp4')}'\n")
vid_full = os.path.join(PKG, "segs", "video-full.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
                "-i", vid_list, "-c", "copy", vid_full], check=True)

cmd = ["ffmpeg", "-v", "error", "-y", "-i", vid_full, "-i", narr]
for path, _, _ in sfx_cues:
    cmd += ["-i", os.path.join(PKG, path)]
filt = ["[1:a]volume=1.0[narr]"]
labels = ["[narr]"]
for j, (_, when, vol) in enumerate(sfx_cues):
    filt.append(f"[{j + 2}:a]adelay={int(when * 1000)}:all=1,volume={vol}[s{j}]")
    labels.append(f"[s{j}]")
filt.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,alimiter=limit=0.95[aout]")
saida = os.path.join(PKG, CFG["saida"])
cmd += ["-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", f"{TOTAL:.3f}", saida]
subprocess.run(cmd, check=True)

dur = probe(saida)
summary = {"saida": CFG["saida"], "duracao": round(dur, 2), "esperado": round(TOTAL, 2),
           "cenas": [{"id": c["id"], "slot": c["slot"], "inicio": round(STARTS[i], 2)}
                     for i, c in enumerate(CENAS)],
           "sfx_cues": len(sfx_cues)}
json.dump(summary, open(os.path.join(PKG, "summary-criativo.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps(summary, ensure_ascii=False))
