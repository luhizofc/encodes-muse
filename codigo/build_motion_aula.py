#!/usr/bin/env python3
"""Builder genérico motion (mesmo padrão do piloto login, aula 1.2).
Uso: python3 build_motion_aula.py work/config-aula-0-1.json
Config JSON:
  slug, title, narration (mp3), segs (json), out (mp4),
  screens: [paths], seg_screen: [índices], seg_hl: [[rects...]],
  pills: [textos]
  Opcionais (gabarito v2):
  jolly_poses: [{img, resize, crop, mouth, patch}] — poses do Jolly;
  seg_jolly: [índice da pose por segmento] (sem isso, pose única legada).
  Pílula vazia ("") = segmento sem pílula (G3); pílula de apresentação
  ("Oi, eu sou o Muse") é suprimida automaticamente (G6).
Retângulos de destaque em frações da imagem original da tela.

GABARITO V2 (auditoria completa do curso, 10 dez 2026 — Parte 4, G1–G7):
  G1 faixa própria de legenda: tela em y 170..835, legenda (ASS,
     bottom-left, MarginV=130) na faixa 850..950, barra em y 962..1080 —
     nada mais ocupa a faixa da legenda.
  G2 margem superior: topo da tela (170) fica abaixo da pílula (~156).
  G3 título único: pílula vazia some; QA confere pílula x título da tela.
  G4 destaque expandido +16px: o traço contorna por fora, sem cruzar texto.
  G5 pose do Jolly por segmento via jolly_poses/seg_jolly (poses de ação
     entram por config, sem mudar o builder).
  G6 abertura sem "Oi, eu sou o Muse" (só a 0.1 se apresenta): pílula de
     apresentação suprimida + aviso quando a narração gravada contém a frase.
  G7 QA de frames por aula: work/qa_aula_frames.py (o runner da Onda 2
     extrai os frames de cada aula aprovada).
"""
import json, os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE = os.path.expanduser("~/workspace/canal-muse-em-portugues")
WORK = os.path.join(BASE, "work")
AUDIO = os.path.join(BASE, "audio")
PNG = os.path.join(BASE, "carrosseis", "work", "jolly-circuito-transparente.png")
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

W, H = 1920, 1080
FPS = 25
OPEN_S, CLOSE_S = 2.0, 5.0
TEAL = (45, 225, 194)
ORANGE = (255, 107, 26)
WHITE = (255, 255, 255)
MUTED = (180, 190, 210)

BOX_X, BOX_Y, BOX_W, BOX_H = 48, 170, 1322, 665
BAR_Y = 962
JOLLY_W, JOLLY_H, JOLLY_X, JOLLY_Y = 400, 684, 1450, 250
TW, TH = 448, 768
MCX, MCY = 207, 278
# Pose padrão (legada): sprite circuito, braços abaixados. Poses de ação
# (G5) entram por config (jolly_poses/seg_jolly) quando forem produzidas.
DEFAULT_POSE = {"img": PNG, "resize": 768, "crop": (160, 0, 608, 768),
                "mouth": (MCX, MCY), "patch": (183, 232, 264, 291)}

def build_tile(pose, bg_crop):
    """Tile (fundo + Jolly) de uma pose. pose: {img, resize, crop,
    mouth, patch} — patch = (x0, x1, y0, y1) da zona da boca a suavizar
    com gradiente (ou None). Sem pose (legado) = DEFAULT_POSE."""
    img_path = pose["img"]
    if not os.path.isabs(img_path):
        img_path = os.path.join(BASE, img_path)
    jolly = Image.open(img_path).convert("RGBA")
    r = pose.get("resize", 768)
    jolly = jolly.resize((r, r), Image.LANCZOS)
    cx0, cy0, cx1, cy1 = pose.get("crop", (160, 0, 608, 768))
    jolly = jolly.crop((cx0, cy0, cx1, cy1))
    if jolly.size != (TW, TH):
        jolly = jolly.resize((TW, TH), Image.LANCZOS)
    bg = Image.open(os.path.join(WORK, "bg.png")).convert("RGB")
    bg = bg.crop(bg_crop).resize((TW, TH), Image.LANCZOS)
    im = bg.copy()
    im.paste(jolly, (0, 0), jolly)
    patch = pose.get("patch", (183, 232, 264, 291))
    if not patch:
        return im
    x0, x1, y0, y1 = patch
    a = np.array(im).astype(float)
    above = a[y0 - 10:y0 - 1, x0:x1].reshape(-1, 3).mean(axis=0)
    below = a[y1 + 1:y1 + 10, x0:x1].reshape(-1, 3).mean(axis=0)
    for y in range(y0, y1):
        t = (y - y0) / max(1, (y1 - 1 - y0))
        a[y, x0:x1] = above * (1 - t) + below * t
    filled = Image.fromarray(a.astype("uint8"))
    mask = Image.new("L", (TW, TH), 0)
    md = ImageDraw.Draw(mask)
    md.rectangle([x0, y0, x1, y1], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(5))
    return Image.composite(filled, im, mask)

def build_base(bg_crop):
    return build_tile(DEFAULT_POSE, bg_crop)

def draw_mouth(im, openness, mcx=MCX, mcy=MCY):
    d = ImageDraw.Draw(im, "RGBA")
    if openness < 0.08:
        d.arc([mcx - 19, mcy - 12, mcx + 19, mcy + 10], start=15, end=165,
              fill=(40, 28, 20, 255), width=3)
        return
    w = 66 + 30 * openness
    h = 8 + 46 * openness
    d.ellipse([mcx - w/2 - 2, mcy - h/2 - 2, mcx + w/2 + 2, mcy + h/2 + 2],
              fill=(58, 32, 18, 255))
    d.ellipse([mcx - w/2, mcy - h/2, mcx + w/2, mcy + h/2],
              fill=(74, 43, 26, 255))
    if openness > 0.30:
        th = h * 0.45 * min(1.0, (openness - 0.30) / 0.5)
        d.ellipse([mcx - w*0.32, mcy + h/2 - th - 1, mcx + w*0.32, mcy + h/2 - 1],
                  fill=(214, 110, 96, 255))

def envelope(audio_path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", audio_path,
                        "-ar", "16000", "-ac", "1", "-f", "s16le", "-"],
                       capture_output=True, check=True)
    y = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    win = int(16000 * 0.04)
    n = len(y) // win
    rms = np.array([np.sqrt(np.mean(y[i*win:(i+1)*win]**2)) for i in range(n)])
    k = np.ones(3) / 3
    sm = np.convolve(rms, k, mode="same")
    return np.clip((sm - 0.02) / 0.14, 0, 1)

def talking_jolly(audio_path, out_path, tiles, timings=None):
    """tiles: lista de (tile, (mx, my)) — 1 item = pose única (legado);
    N itens = uma pose por segmento (G5), escolhida pelo tempo do frame
    segundo timings [(início, fim)] absolutos do vídeo por segmento."""
    op = envelope(audio_path)
    print(f"  jolly: frames={len(op)} dur={len(op)/FPS:.2f}s poses={len(tiles)} "
          f"openness min={op.min():.2f} max={op.max():.2f} mean={op.mean():.2f} "
          f"frac_closed={(op < 0.08).mean():.2f}")
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{TW}x{TH}",
           "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-pix_fmt", "yuv420p", "-r", str(FPS), out_path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    if len(tiles) == 1:
        base, (mx, my) = tiles[0]
        for i in range(len(op)):
            im = base.copy()
            draw_mouth(im, float(op[i]), mx, my)
            p.stdin.write(im.tobytes())
    else:
        bounds = [(s - OPEN_S, e - OPEN_S) for (s, e) in timings]
        for i in range(len(op)):
            t = i / FPS
            k = len(bounds) - 1
            for j, (s, e) in enumerate(bounds):
                if s <= t < e:
                    k = j
                    break
            base, (mx, my) = tiles[k]
            im = base.copy()
            draw_mouth(im, float(op[i]), mx, my)
            p.stdin.write(im.tobytes())
    p.stdin.close()
    p.wait()
    if p.returncode != 0:
        sys.exit(1)
    print("  OK", out_path)

def font(size, bold=True):
    return ImageFont.truetype(FONT_B if bold else FONT_R, size)

def text_size(draw, s, f):
    b = draw.textbbox((0, 0), s, font=f)
    return b[2] - b[0], b[3] - b[1]

def word_count(s):
    return len(re.findall(r"[A-Za-zÀ-ÿ0-9'\u2019-]+", s))

def pill(text, fsize, pad_x=46, pad_y=22, border=TEAL, fill=(10, 18, 44, 215)):
    f = font(fsize)
    tmp = Image.new("RGBA", (10, 10)); d = ImageDraw.Draw(tmp)
    tw, th = text_size(d, text, f)
    w, h = tw + pad_x*2, th + pad_y*2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w-1, h-1], radius=h//2, fill=fill, outline=border, width=3)
    d.text(((w-tw)/2, (h-th)/2 - 2), text, font=f, fill=WHITE)
    return img

def wrap(draw, s, f, maxw):
    lines, cur = [], ""
    for word in s.split():
        t = (cur + " " + word).strip()
        if text_size(draw, t, f)[0] <= maxw:
            cur = t
        else:
            lines.append(cur); cur = word
    if cur: lines.append(cur)
    return lines

def make_open(path, title):
    img = Image.open(os.path.join(WORK, "bg.png")).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([760, 300, 1160, 308], radius=4, fill=TEAL)
    f1 = font(118)
    tw, th = text_size(d, "Muse Brasil Oficial", f1)
    w_muse, _ = text_size(d, "Muse ", f1)
    x0 = (W - tw)//2
    d.text((x0, 340), "Muse ", font=f1, fill=TEAL)
    d.text((x0 + w_muse, 340), "Brasil Oficial", font=f1, fill=WHITE)
    f2 = font(58)
    lines = wrap(d, title, f2, 1500)
    y = 560
    for ln in lines:
        lw, lh = text_size(d, ln, f2)
        d.text(((W-lw)/2, y), ln, font=f2, fill=MUTED)
        y += lh + 12
    img.save(path)

def make_close(path):
    img = Image.open(os.path.join(WORK, "bg.png")).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([810, 330, 1110, 338], radius=4, fill=TEAL)
    f1 = font(96)
    t = "Se inscreva no canal"
    tw, th = text_size(d, t, f1)
    d.text(((W-tw)/2, 380), t, font=f1, fill=WHITE)
    f2 = font(56)
    t2 = "Muse Brasil Oficial"
    tw2, _ = text_size(d, t2, f2)
    d.text(((W-tw2)/2, 560), t2, font=f2, fill=TEAL)
    f3 = font(40, bold=False)
    t3 = "Tutoriais do assistente de IA Muse"
    tw3, _ = text_size(d, t3, f3)
    d.text(((W-tw3)/2, 680), t3, font=f3, fill=MUTED)
    img.save(path)

def make_lowerbar(path, title):
    img = Image.new("RGBA", (W, 118), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 118], fill=(5, 8, 20, 178))
    d.rectangle([0, 0, W, 4], fill=TEAL)
    f = font(44)
    tw, th = text_size(d, title, f)
    d.text(((W-tw)/2, (118-th)/2 - 2), title, font=f, fill=WHITE)
    img.save(path)

def srt_to_ass(srt_path, ass_path):
    def conv(t):
        m = re.match(r"(\d+):(\d+):(\d+),(\d+)", t)
        h, mi, s, ms = (int(x) for x in m.groups())
        return f"{h}:{mi:02d}:{s:02d}.{ms // 10:02d}"
    entries, cur = [], None
    # Parse em blocos separados por linha em branco: uma linha só de dígitos
    # dentro do texto (ex.: "6") não pode virar número de cue.
    blocks, cur_block = [], []
    for line in open(srt_path).read().splitlines():
        if not line.strip():
            if cur_block:
                blocks.append(cur_block); cur_block = []
        else:
            cur_block.append(line.strip())
    if cur_block:
        blocks.append(cur_block)
    for block in blocks:
        cur = {"text": []}
        for line in block:
            if line.isdigit() and "start" not in cur and not cur["text"]:
                continue  # número do cue
            elif "-->" in line:
                a, b = line.split("-->")
                cur["start"] = conv(a.strip()); cur["end"] = conv(b.strip())
            else:
                cur["text"].append(line)
        if "start" in cur:
            entries.append(cur)
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,42,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,1,48,120,130,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(ass_path, "w") as f:
        f.write(header)
        for e in entries:
            f.write(f"Dialogue: 0,{e['start']},{e['end']},Default,,0,0,0,,{'\\N'.join(e['text'])}\n")
    print(f"  {len(entries)} falas -> {ass_path}")

def narr_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip())

def fit_screen(path):
    im = Image.open(path)
    iw, ih = im.size
    s = min(BOX_W / iw, BOX_H / ih)
    return int(iw * s), int(ih * s), int((BOX_W - iw * s) / 2), int((BOX_H - ih * s) / 2)

def make_screen_composite(path, out_path):
    iw, ih, ox, oy = fit_screen(path)
    img = Image.new("RGBA", (BOX_W, BOX_H), (0, 0, 0, 0))
    scr = Image.open(path).convert("RGB").resize((iw, ih), Image.LANCZOS)
    img.paste(scr, (ox, oy))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([ox, oy, ox + iw - 1, oy + ih - 1], radius=28,
                        outline=(255, 255, 255, 110), width=4)
    img.save(out_path)
    return iw, ih, ox, oy

def make_highlight(path, rects_frac, fit, out_path):
    iw, ih, ox, oy = fit
    img = Image.new("RGBA", (BOX_W, BOX_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # G4: expande o retângulo 16px para fora — o traço (22px centrado +
    # 8px interno) contorna o elemento sem cruzar nenhuma palavra.
    padx, pady = 16 / iw, 16 / ih
    for (fx0, fy0, fx1, fy1) in rects_frac:
        fx0 = max(0.0, fx0 - padx); fy0 = max(0.0, fy0 - pady)
        fx1 = min(1.0, fx1 + padx); fy1 = min(1.0, fy1 + pady)
        x0 = ox + fx0 * iw
        y0 = oy + fy0 * ih
        x1 = ox + fx1 * iw
        y1 = oy + fy1 * ih
        # Pillow 10.2: rounded_rectangle com radius=40 e width=22 exige
        # altura >= 2*(radius+1); retângulos curtos (ex.: caixa de tarefa
        # de 2 linhas, ~82px) invertiam as bordas e quebravam o build.
        r = max(2, min(40, int(min(y1 - y0, x1 - x0) / 2) - 2))
        d.rounded_rectangle([x0, y0, x1, y1], radius=r,
                            outline=ORANGE + (90,), width=22)
        d.rounded_rectangle([x0, y0, x1, y1], radius=r,
                            outline=ORANGE + (255,), width=8)
    img.save(out_path)

def main():
    cfg_path = sys.argv[1]
    cfg = json.load(open(cfg_path))
    slug = cfg["slug"]
    title = cfg["title"]
    print(f"=== motion {slug}: {title} ===")
    narr = os.path.join(BASE, cfg["narration"])
    narr_d = narr_duration(narr)
    total = round(OPEN_S + narr_d + CLOSE_S, 2)
    body_end = OPEN_S + narr_d
    print(f"  narr={narr_d}s total={total}s")

    SEGS = json.load(open(os.path.join(BASE, cfg["segs"])))
    PILLS = cfg["pills"]
    SCREENS = [os.path.join(BASE, p) for p in cfg["screens"]]
    SEG_SCREEN = cfg["seg_screen"]
    SEG_HL = cfg["seg_hl"]
    assert len(SEGS) == len(PILLS) == len(SEG_SCREEN) == len(SEG_HL), \
        f"tamanhos divergentes: segs={len(SEGS)} pills={len(PILLS)} screens={len(SEG_SCREEN)} hl={len(SEG_HL)}"
    assert all(0 <= s < len(SCREENS) for s in SEG_SCREEN)

    print("  gabarito: v2 (auditoria G1–G7)")
    tot_words = sum(word_count(s["text"]) for s in SEGS)
    cum = 0; timings = []
    for i, s in enumerate(SEGS):
        start = OPEN_S + (cum / tot_words) * narr_d
        end = (OPEN_S + ((cum + word_count(s["text"])) / tot_words) * narr_d
               if i + 1 < len(SEGS) else body_end)
        timings.append((round(start, 2), round(end, 2)))
        cum += word_count(s["text"])
    print(f"  segmentos: {timings}")

    # G6: apresentação só na 0.1 — nas demais, avisa se a narração
    # gravada ainda contém a frase (a correção é na fonte: texto+áudio).
    PRES_PAT = re.compile(r"oi,?\s+eu sou o muse", re.I)
    if slug != "aula-0-1-boas-vindas":
        for i, s in enumerate(SEGS):
            if PRES_PAT.search(s["text"]):
                print(f"  AVISO G6: narração do segmento {i} contém "
                      f"'Oi, eu sou o Muse' — corrigir na fonte")

    # G5: pose única (legado) ou uma pose por segmento (seg_jolly).
    bg_crop = (JOLLY_X, JOLLY_Y, JOLLY_X + JOLLY_W, JOLLY_Y + JOLLY_H)
    seg_jolly = cfg.get("seg_jolly")
    poses_cfg = cfg.get("jolly_poses") or [None]

    def pose_of(idx):
        d = dict(DEFAULT_POSE)
        if poses_cfg[idx]:
            d.update(poses_cfg[idx])
        return d

    if seg_jolly:
        assert len(seg_jolly) == len(SEGS), "seg_jolly deve ter 1 item por segmento"
        assert all(0 <= k < len(poses_cfg) for k in seg_jolly)
        jolly = os.path.join(WORK, f"jolly-{slug}-poses.mp4")
        if not os.path.exists(jolly):
            tiles = []
            for k in seg_jolly:
                pose = pose_of(k)
                tiles.append((build_tile(pose, bg_crop), pose["mouth"]))
            talking_jolly(narr, jolly, tiles, timings)
        else:
            print("  jolly já existe:", jolly)
    else:
        jolly = os.path.join(WORK, f"jolly-{slug}.mp4")
        if not os.path.exists(jolly):
            pose = pose_of(0)
            talking_jolly(narr, jolly,
                          [(build_tile(pose, bg_crop), pose["mouth"])])
        else:
            print("  jolly já existe:", jolly)

    open_png = os.path.join(WORK, f"open-{slug}.png")
    close_png = os.path.join(WORK, f"close-{slug}.png")
    badge_png = os.path.join(WORK, "badge-v2.png")
    bar_png = os.path.join(WORK, f"bar-{slug}.png")
    make_open(open_png, title)
    make_close(close_png)
    assert os.path.exists(badge_png), "badge-v2.png ausente"
    badge_small = os.path.join(WORK, f"badge-{slug}-small.png")
    Image.open(badge_png).convert("RGBA").resize((420, 50), Image.LANCZOS).save(badge_small)
    badge_png = badge_small
    make_lowerbar(bar_png, title)

    scr_paths = {}
    for n, sp in enumerate(SCREENS):
        p = os.path.join(WORK, f"screen-{slug}-{n}.png")
        fit = make_screen_composite(sp, p)
        scr_paths[n] = (p, fit)
    hl_paths = {}
    for i, rects in enumerate(SEG_HL):
        if not rects:
            continue
        n = SEG_SCREEN[i]
        p = os.path.join(WORK, f"hl-{slug}-{i}.png")
        make_highlight(p, rects, scr_paths[n][1], p)
        hl_paths[i] = p
    pill_pngs = {}  # segmento -> png (só pílulas exibidas)
    for i, name in enumerate(PILLS):
        if not name or not name.strip():
            print(f"  G3: segmento {i} sem pílula (vazia no config)")
            continue
        if PRES_PAT.search(name):
            print(f"  G6: pílula de apresentação suprimida no segmento {i} "
                  f"— o config deve trazer o tema do segmento")
            continue
        p = os.path.join(WORK, f"pill-{slug}-{i}.png")
        pill(name, 52).save(p)
        pill_pngs[i] = p

    ass = os.path.join(WORK, f"legendas-{slug}.ass")
    srt_to_ass(os.path.join(WORK, f"legendas-{slug}.srt"), ass)

    inputs = []
    def img_in(p):
        return ["-loop", "1", "-framerate", str(FPS), "-t", str(total), "-i", p]
    inputs += img_in(os.path.join(WORK, "bg.png"))          # 0
    inputs += ["-stream_loop", "-1", "-i", jolly]           # 1
    scr_idx, hl_idx, pill_idx = {}, {}, {}
    k = 2
    for i, n in enumerate(SEG_SCREEN):
        if n not in scr_idx:
            inputs += img_in(scr_paths[n][0])
            scr_idx[n] = k; k += 1
    for i, p in hl_paths.items():
        inputs += img_in(p)
        hl_idx[i] = k; k += 1
    for i in sorted(pill_pngs):
        inputs += img_in(pill_pngs[i])
        pill_idx[i] = k; k += 1
    idx_badge = k; inputs += img_in(badge_png); k += 1
    idx_bar = k; inputs += img_in(bar_png); k += 1
    idx_open = k; inputs += img_in(open_png); k += 1
    idx_close = k; inputs += img_in(close_png); k += 1
    inputs += ["-i", narr]
    aidx = k

    fc = []
    fc.append(f"[0:v]trim=0:{total},setpts=PTS-STARTPTS,fps={FPS}[bg]")
    fc.append(f"[1:v]tpad=start_duration=2,scale={JOLLY_W}:{JOLLY_H},fps={FPS},format=yuv420p,setsar=1[j]")
    fc.append(f"[bg][j]overlay={JOLLY_X}:{JOLLY_Y}:enable='between(t,{OPEN_S},{body_end})'[base]")
    cur = "base"
    for i, n in enumerate(SEG_SCREEN):
        s, e = timings[i]
        # Sem overscan: o scale 1.09+crop antigo cortava ~30px do topo
        # da tela (o cabeçalho "Conexões" saía fatiado — parte do D2).
        # O composto já nasce em BOX_W x BOX_H.
        fc.append(f"[{scr_idx[n]}:v]format=yuva420p,setsar=1[sc{i}]")
        fc.append(f"[{cur}][sc{i}]overlay={BOX_X}:{BOX_Y}:enable='between(t,{s},{e})'[t{i}]")
        cur = f"t{i}"
        if i in hl_idx:
            fc.append(f"[{hl_idx[i]}:v]format=rgba,setsar=1[hl{i}]")
            fc.append(f"[{cur}][hl{i}]overlay={BOX_X}:{BOX_Y}:enable='between(t,{s},{e})'[h{i}]")
            cur = f"h{i}"
    for i in sorted(pill_pngs):
        w, h = Image.open(pill_pngs[i]).size
        # Centraliza na faixa livre à direita do badge (x 480..1920);
        # antes, pílulas longas centradas em 1920 invadiam o badge.
        x = 480 + max(0, (1440 - w) // 2)
        s, e = timings[i]
        fc.append(f"[{cur}][{pill_idx[i]}:v]overlay={x}:48:enable='between(t,{s},{e})'[p{i}]")
        cur = f"p{i}"
    fc.append(f"[{cur}][{idx_badge}:v]overlay=40:42:enable='between(t,{OPEN_S},{body_end})'[b1]"); cur = "b1"
    fc.append(f"[{cur}][{idx_bar}:v]overlay=0:{BAR_Y}:enable='between(t,{OPEN_S},{body_end})'[b2]"); cur = "b2"
    fc.append(f"[{cur}][{idx_open}:v]overlay=0:0:enable='between(t,0,{OPEN_S})'[o]"); cur = "o"
    fc.append(f"[{cur}][{idx_close}:v]overlay=0:0:enable='between(t,{body_end},{total})'[vout]")
    fc.append(f"[vout]ass='{ass}'[vsub]")
    fade_out_start = OPEN_S + narr_d - 0.5
    fc.append(
        f"[{aidx}:a]adelay=2000:all=1,afade=t=in:st={OPEN_S}:d=0.5,"
        f"afade=t=out:st={fade_out_start}:d=0.5,apad,atrim=0:{total},"
        f"aresample=48000[aout]"
    )
    out = os.path.join(BASE, cfg["out"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = ["ffmpeg", "-y"] + inputs + [
        "-filter_complex", ";".join(fc),
        "-map", "[vsub]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k", "-ac", "2",
        "-t", str(total), "-movflags", "+faststart", out,
    ]
    print(f"  inputs={k+1} filtros={len(fc)}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:]); sys.exit(1)
    print(f"  OK {out}")
    json.dump({"file": out, "total": total, "narr": narr_d,
               "segments": [{"pill": PILLS[i], "screen": SEG_SCREEN[i],
                             "start": timings[i][0], "end": timings[i][1]}
                            for i in range(len(SEGS))]},
              open(os.path.join(WORK, f"summary-{slug}.json"), "w"),
              ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
