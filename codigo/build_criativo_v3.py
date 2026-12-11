#!/usr/bin/env python3
"""Builder genérico de criativo vertical formato "anúncio de app" (estilo Cobrô)
— V2 (padrão Cobrô v2 do Muse): TODOS os gatilhos de entrada de elemento são
resolvidos pelo TEMPO DA PALAVRA FALADA a partir de alinhamento.json do pacote
(faster-whisper, word_timestamps); a boca do personagem mascote abre só com
voz (portão de amplitude rígido portado do render do Cobrô/Muse v2: RMS sob
o limiar => abertura exatamente 0, boca fechada e parada nas pausas).
Novos tipos de cena: "beneficios" (painéis por palavra) e cartões múltiplos
por palavra em "personagem". Áudio montado com apad/atrim por slot (sem a
dessincronia progressiva do concat por cópia).

Uso: python3 build_criativo_v2.py <dir-do-pacote>
O pacote precisa de: config.json, alinhamento.json, narracao/fast/*.mp3,
personagens/*.png, fontes/*.ttf, sfx/*.wav. Saídas no próprio pacote: o mp4
de config["saida"], folha-contato.png e summary-criativo.json (com os tempos
resolvidos de cada gatilho, para QA).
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
    c["slot"] = round((c["dur"] + float(c.get("tail", TAIL))) * FPS) / FPS
    c["n"] = int(round(c["slot"] * FPS))
STARTS = []
_acc = 0.0
for c in CENAS:
    STARTS.append(_acc); _acc += c["slot"]
TOTAL = _acc

# ---------------- alinhamento por palavra (padrão Cobrô v2) ----------------
ALINH = {}
_al_path = os.path.join(PKG, "alinhamento.json")
if os.path.exists(_al_path):
    ALINH = json.load(open(_al_path))

def tempo_palavra(seg_id, palavra, ocorrencia=1):
    """Início (s, dentro da cena) da n-ésima ocorrência da palavra no segmento.
    'palavra' já normalizada (minúsculas, sem acento/pontuação — igual ao
    campo 'n' do alinhamento.json). Levanta erro se não achar: gatilho sem
    palavra falada correspondente é defeito de roteiro, não se chuta tempo."""
    hits = [w for w in ALINH.get(seg_id, []) if w["n"] == palavra]
    if len(hits) < ocorrencia:
        raise ValueError(f"palavra '{palavra}' (ocorr. {ocorrencia}) não "
                         f"encontrada no alinhamento da cena {seg_id}")
    return float(hits[ocorrencia - 1]["inicio"])

def t_trig(c, spec):
    """Resolve um gatilho: {'palavra': ..., 'ocorrencia': n} -> segundos;
    {'em': fracao} -> fração do slot (legado, só p/ compatibilidade)."""
    if "palavra" in spec:
        return tempo_palavra(c["id"], spec["palavra"], spec.get("ocorrencia", 1))
    return float(spec.get("em", 0.0)) * c["slot"]

# ---------------- boca com portão de voz rígido (port do Cobrô/Muse v2) ----
def envelope(mp3, n_frames):
    """Abertura da boca por quadro: fatiamento por índices cumulativos exatos;
    piso de ruído do próprio segmento (p5 do RMS); RMS <= limiar => abertura
    EXATAMENTE 0 (boca fechada e parada nas pausas); sem média móvel; amplitude
    normalizada pelo p95 do segmento; zona morta <8% zerada."""
    SR = 16000
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", mp3, "-ac", "1",
                          "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True).stdout
    y = np.frombuffer(raw, dtype=np.int16).astype(float) / 32768.0
    rms = np.zeros(n_frames)
    for i in range(n_frames):
        a = int(round(i * SR / FPS)); b = int(round((i + 1) * SR / FPS))
        if a < len(y):
            seg = y[a:min(b, len(y))]
            if len(seg): rms[i] = np.sqrt(np.mean(seg ** 2))
    n_audio = int(min(n_frames, np.ceil(len(y) / SR * FPS))) if len(y) else 0
    base = rms[:n_audio] if n_audio else rms
    floor = float(np.percentile(base, 5)) if len(base) else 0.0
    thr = min(0.03, max(0.018, floor * 1.8))
    above = base[base > thr]
    ref = float(np.percentile(above, 95)) if len(above) else 0.15
    if ref <= thr: ref = thr + 0.1
    out = np.where(rms > thr, np.clip((rms - thr) / (ref - thr), 0, 1), 0.0)
    out = np.where(out < 0.08, 0.0, out)
    return out

def erase_mouth(pose, mx, my, mw):
    a = np.array(pose.convert("RGB")).astype(float)
    x0, x1 = int(mx - mw * 0.62), int(mx + mw * 0.62)
    y0, y1 = int(my - mw * 0.36), int(my + mw * 0.36)
    x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(a.shape[1], x1), min(a.shape[0], y1)
    above = a[max(0, y0 - 12):y0 - 2, x0:x1].reshape(-1, 3).mean(axis=0)
    below = a[y1 + 2:y1 + 12, x0:x1].reshape(-1, 3).mean(axis=0)
    for yy in range(y0, y1):
        t = (yy - y0) / max(1, (y1 - 1 - y0))
        a[yy, x0:x1] = above * (1 - t) + below * t
    filled = Image.fromarray(a.astype("uint8")).convert("RGBA")
    filled.putalpha(pose.split()[3])
    mask = Image.new("L", pose.size, 0)
    ImageDraw.Draw(mask).rectangle([x0, y0, x1, y1], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(14))
    return Image.composite(filled, pose, mask)

def draw_mouth(im, mx, my, mw, o):
    d = ImageDraw.Draw(im, "RGBA")
    if o < 0.08:
        d.arc([mx - mw * 0.38, my - mw * 0.22, mx + mw * 0.38, my + mw * 0.20],
              start=15, end=165, fill=(40, 28, 20, 255), width=max(2, int(mw * 0.045)))
        return
    w = mw * (0.55 + 0.45 * o); h = mw * (0.10 + 0.40 * o)
    d.ellipse([mx - w / 2 - 2, my - h / 2 - 2, mx + w / 2 + 2, my + h / 2 + 2], fill=(58, 32, 18, 255))
    d.ellipse([mx - w / 2, my - h / 2, mx + w / 2, my + h / 2], fill=(120, 45, 38, 255))
    if o > 0.30:
        th = h * 0.45 * min(1.0, (o - 0.30) / 0.5)
        d.ellipse([mx - w * 0.32, my + h / 2 - th - 1, mx + w * 0.32, my + h / 2 - 1],
                  fill=(226, 120, 110, 255))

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
    elif entrada == "pop":
        # v3: só escala no lugar, SEM deslocamento vertical — o personagem
        # nunca desce/cruza a faixa de legenda durante a entrada (correção
        # do bug da moeda atrás da legenda na cena de benefícios da v2).
        s = 0.55 + 0.45 * ease_out_back(ent)
        rise = 0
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

def draw_title(base, linhas, t, cena=None):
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
        t0 = t_trig(cena, ln) if (cena is not None and "palavra" in ln) else 0.06 + i * 0.10
        s = pop_scale(t, t0)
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
def draw_aviso_card(ct, s):
    """Cartãozinho branco de aviso (preço/cancelamento), escalado pelo pop."""
    card = Image.new("RGBA", (560, 150), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([4, 4, 556, 146], radius=26, fill=(255, 255, 255, 255),
                         outline=(230, 220, 198, 255), width=2)
    if ct.get("icone") == "seta":
        cd.ellipse([26, 40, 96, 110], fill=GOLD)
        cd.polygon([(61, 48), (82, 82), (68, 82), (68, 104), (54, 104), (54, 82), (40, 82)],
                   fill=WHITE)
    else:  # X vermelho (padrão)
        cd.ellipse([26, 40, 96, 110], fill=RED)
        cd.line([44, 58, 78, 92], fill=WHITE, width=11)
        cd.line([78, 58, 44, 92], fill=WHITE, width=11)
    cd.text((118, 34), ct["titulo"], font=FBold(40), fill=NAVY)
    cd.text((118, 86), ct["sub"], font=FBody(31), fill=MUTED_TXT)
    return safe_resize(card, s)

def cena_personagem(c, t, fi):
    im = BG.copy()
    im = draw_title(im, c["titulo"], t, c)
    char = Image.open(os.path.join(PKG, c["personagem"])).convert("RGBA")
    im = paste_char(im, char, W // 2, int(c.get("char_base_y", 1505)),
                    int(c.get("char_w", 800)), t, c.get("entrada", "baixo"), c.get("treme", False))
    # cartões de aviso: cada um entra no tempo da sua palavra (padrão v2);
    # compatível com o "cartao" único legado da v1 (fração do slot)
    cartoes = c.get("cartoes")
    if cartoes is None and "cartao" in c:
        ct = dict(c["cartao"]); ct["_frac"] = True
        cartoes = [ct]
    for j, ct in enumerate(cartoes or []):
        if "_frac" in ct:
            s = pop_scale(t / c["slot"], ct["em"], 0.30)
        else:
            s = pop_scale(t, t_trig(c, ct), 0.30)
        if s > 0:
            card2 = draw_aviso_card(ct, s)
            if card2 is not None:
                y = int(ct.get("y", 560 + j * 190))
                im.paste(card2, (W - 70 - card2.width, y), card2)
    return im

def cena_beneficios(c, t, fi):
    """Painéis de benefício (pontos / convite) entrando nas suas palavras,
    com o personagem da cena abaixo."""
    im = BG.copy()
    if "titulo" in c:
        im = draw_title(im, c["titulo"], t, c)
    y = int(c.get("paineis_y", 640))
    for p in c["paineis"]:
        s = pop_scale(t, t_trig(c, p), 0.30)
        if s > 0:
            bw, bh = 800, 170
            pan = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pan)
            pd.rounded_rectangle([2, 2, bw - 3, bh - 3], radius=30,
                                 fill=(255, 255, 255, 255), outline=(230, 220, 198, 255), width=2)
            pd.ellipse([30, 45, 110, 125], fill=GOLD)
            center_text(pd, 70, 62, p.get("icone", "★"), FBold(52), WHITE)
            pd.text((136, 30), p["titulo"], font=FBold(46), fill=NAVY)
            pd.text((136, 92), p["sub"], font=FBody(34), fill=MUTED_TXT)
            pan2 = safe_resize(pan, s)
            if pan2 is not None:
                im.paste(pan2, ((W - pan2.width) // 2, y + (bh - pan2.height) // 2), pan2)
        y += 205
    char = Image.open(os.path.join(PKG, c["personagem"])).convert("RGBA")
    im = paste_char(im, char, W // 2, int(c.get("char_base_y", 1640)),
                    int(c.get("char_w", 560)), t, c.get("entrada", "baixo"), False)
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
    # o logo estoura na palavra "ZOVIA" da narração (padrão v2)
    try:
        t_logo = tempo_palavra(c["id"], "zovia")
    except Exception:
        t_logo = 0.32
    s = pop_scale(t, t_logo)
    if s > 0:
        f = FTitle(215)
        tmp = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        center_text(td, W / 2, 20, "ZOVIA", f, NAVY + (255,))
        tmp2 = safe_resize(tmp, s)
        if tmp2 is not None:
            im.paste(tmp2, (int(W/2 - tmp2.width/2), int(830 - tmp2.height/2)), tmp2)
        if t > t_logo + 0.25:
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
    # cartão do Motora (entra na palavra do gatilho — padrão v2)
    g = c.get("gatilhos_app", {})
    if t > t_trig(c, g.get("cartao", {"palavra": "motora"})):
        s = pop_scale(t, t_trig(c, g.get("cartao", {"palavra": "motora"})), 0.30)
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
    # selo verificado (entra na palavra "selo")
    if t > t_trig(c, g.get("selo", {"palavra": "selo"})):
        s = pop_scale(t, t_trig(c, g.get("selo", {"palavra": "selo"})), 0.30)
        bw, bh = 452, 74
        badge = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(badge)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=37, fill=GREEN + (255,))
        bd.text((30, 17), "✓ Verificado pela igreja", font=FBold(36), fill=WHITE)
        badge2 = safe_resize(badge, s)
        if badge2 is not None:
            ph_img.paste(badge2, ((pw - badge2.width) // 2, 800), badge2)
    # faixa corrida de culto grátis (entra na palavra "grátis")
    if t > t_trig(c, g.get("faixa", {"palavra": "gratis"})):
        s = pop_scale(t, t_trig(c, g.get("faixa", {"palavra": "gratis"})), 0.30)
        bw, bh = pw - 72, 152
        ban = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(ban)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=24, fill=GOLD_L + (255,))
        bd.text((28, 18), "Corrida de culto", font=FBold(36), fill=NAVY2)
        bd.text((28, 68), "GRÁTIS pra você", font=FTitle(34), fill=NAVY2)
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

_ENV_CACHE = {}
_ERASED_CACHE = {}

def cena_palavras(c, t, fi):
    im = BG.copy()
    d = ImageDraw.Draw(im)
    y = 190
    for p in c["palavras"]:
        # cada palavra do slogan estoura no tempo em que é FALADA (padrão v2)
        t0 = t_trig(c, p) if "palavra" in p else p["em"] * c["slot"]
        s = pop_scale(t, t0, 0.24)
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
    a_t0 = t_trig(c, a) if "palavra" in a else a["em"] * c["slot"]
    if t > a_t0:
        d = ImageDraw.Draw(im)
        tracked_text(d, W / 2, y + 26, a["t"], FBold(40), GOLD, 4)
    # personagem mascote: boca com portão de voz (abre só enquanto há fala)
    char = Image.open(os.path.join(PKG, c["personagem"])).convert("RGBA")
    if "boca" in c:
        if c["id"] not in _ENV_CACHE:
            _ENV_CACHE[c["id"]] = envelope(os.path.join(PKG, c["audio"]), c["n"])
            b = c["boca"]
            mx = b["fx"] * char.width; my = b["fy"] * char.height; mw = b["fw"] * char.width
            _ERASED_CACHE[c["id"]] = (erase_mouth(char, mx, my, mw), mx, my, mw)
        char, mx, my, mw = _ERASED_CACHE[c["id"]]
        char = char.copy()
        draw_mouth(char, mx, my, mw, float(_ENV_CACHE[c["id"]][min(fi, c["n"] - 1)]))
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
    logo_cy = 470 if "extras" in c else 560
    if s > 0:
        tmp = Image.new("RGBA", (W, 320), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        center_text(td, W / 2, 20, "ZOVIA", FTitle(235), NAVY + (255,))
        tmp2 = safe_resize(tmp, s)
        if tmp2 is not None:
            im.paste(tmp2, (int(W/2 - tmp2.width/2), int(logo_cy - tmp2.height/2)), tmp2)
    d = ImageDraw.Draw(im)
    tracked_text(d, W / 2, logo_cy + 170, "O CAMINHO COM VIDA", FBody(38), NAVY, 6)
    if "extras" not in c:  # comportamento legado da v1
        if frac > 0.10:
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
    # ---- v2: elementos finais entram nas suas palavras ----
    ex = c["extras"]
    if t > t_trig(c, ex["cidades"]):
        d = ImageDraw.Draw(im)
        center_text(d, W / 2, 800, ex["cidades"]["t"], FBold(41), NAVY)
    if t > t_trig(c, ex["selo"]):
        s2 = pop_scale(t, t_trig(c, ex["selo"]), 0.30)
        bw, bh = 520, 92
        pil = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pil)
        pd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=46, fill=NAVY2 + (255,))
        center_text(pd, bw / 2, 24, ex["selo"]["t"], FBold(40), GOLD_PALE)
        pil2 = safe_resize(pil, s2)
        if pil2 is not None:
            im.paste(pil2, ((W - pil2.width) // 2, 920 + (bh - pil2.height) // 2), pil2)
    if t > t_trig(c, ex["botao"]):
        s2 = pop_scale(t, t_trig(c, ex["botao"]), 0.30)
        bw, bh = 640, 128
        btn = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(btn)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=64, fill=NAVY2 + (255,))
        center_text(bd, bw / 2, 34, "COMENTA  ZOVIA", FBold(52), WHITE)
        btn2 = safe_resize(btn, s2)
        if btn2 is not None:
            im.paste(btn2, ((W - btn2.width) // 2, 1090 + (bh - btn2.height) // 2), btn2)
        d = ImageDraw.Draw(im)
        center_text(d, W / 2, 1270, "e entra na lista do piloto", FBody(38), (70, 52, 8))
    center_text(d, W / 2, 1420, "esse vídeo foi feito por inteligência artificial", FBody(43), (70, 52, 8))
    return im

RENDER = {"personagem": cena_personagem, "logo": cena_logo, "app": cena_app,
          "palavras": cena_palavras, "final": cena_final,
          "beneficios": cena_beneficios}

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
    # cues de SFX: nos tempos das palavras (padrão v2) + extras da config
    st = STARTS[idx]
    if idx > 0: sfx_cues.append((CFG["sfx"]["whoosh"], st, 1.0))
    if c["tipo"] in ("personagem", "palavras", "beneficios"):
        sfx_cues.append((CFG["sfx"]["pop"], st + 0.03, 1.0))
    for ct in (c.get("cartoes") or []):
        if "palavra" in ct:
            sfx_cues.append((CFG["sfx"]["pop"], st + t_trig(c, ct), 0.8))
    if c["tipo"] == "app":
        g = c.get("gatilhos_app", {})
        for key in ("selo", "faixa"):
            if key in g:
                sfx_cues.append((CFG["sfx"]["ding"], st + t_trig(c, g[key]), 0.9))
    for p in (c.get("paineis") or []):
        sfx_cues.append((CFG["sfx"]["ding"], st + t_trig(c, p), 0.8))
    for sx in (c.get("sfx_extra") or []):
        sfx_cues.append((CFG["sfx"][sx.get("som", "ding")],
                         st + t_trig(c, sx), float(sx.get("vol", 0.9))))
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
# cada segmento é estendido com apad até a duração EXATA do slot e cortado
# com atrim — sem o respiro separado e sem deriva acumulada entre A e V
acmd = ["ffmpeg", "-v", "error", "-y"]
for c in CENAS:
    acmd += ["-i", os.path.join(PKG, c["audio"])]
afilt, alabels = [], []
for i, c in enumerate(CENAS):
    afilt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,"
                 f"apad,atrim=0:{c['slot']:.3f}[v{i}]")
    alabels.append(f"[v{i}]")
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
def _gatilhos(c):
    out = {}
    for ln in (c.get("titulo") or []):
        if "palavra" in ln: out[f"titulo:{ln['t']}"] = round(t_trig(c, ln), 3)
    for ct in (c.get("cartoes") or []):
        if "palavra" in ct: out[f"cartao:{ct['titulo']}"] = round(t_trig(c, ct), 3)
    for k, g in (c.get("gatilhos_app") or {}).items():
        out[f"app:{k}"] = round(t_trig(c, g), 3)
    for p in (c.get("paineis") or []):
        out[f"painel:{p['titulo']}"] = round(t_trig(c, p), 3)
    for p in (c.get("palavras") or []):
        if "palavra" in p: out[f"palavra:{p['t']}"] = round(t_trig(c, p), 3)
    for k, e in (c.get("extras") or {}).items():
        out[f"final:{k}"] = round(t_trig(c, e), 3)
    return out
summary = {"saida": CFG["saida"], "duracao": round(dur, 2), "esperado": round(TOTAL, 2),
           "cenas": [{"id": c["id"], "slot": round(c["slot"], 3), "inicio": round(STARTS[i], 2),
                      "gatilhos": _gatilhos(c)}
                     for i, c in enumerate(CENAS)],
           "sfx_cues": len(sfx_cues)}
json.dump(summary, open(os.path.join(PKG, "summary-criativo.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps(summary, ensure_ascii=False))
