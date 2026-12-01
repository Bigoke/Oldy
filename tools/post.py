"""Turn Blender render passes into app assets + layout.json (canvas units 2800x1284)."""
import json, os, glob, shutil
import numpy as np
from PIL import Image

F = '/home/claude/work/final'
P = json.load(open('/home/claude/work/proj/proj.json'))
M = json.load(open(F + '/meta.json'))
MB = json.load(open(F + '/meta_back.json'))
OUT = '/home/claude/oldy/app/src/main/assets/gfx'
os.makedirs(OUT, exist_ok=True)
CW, CH = 2800.0, 1284.0

def R(r):  # normalized l,t,r,b -> canvas units
    return [r[0] * CW, r[1] * CH, r[2] * CW, r[3] * CH]
def pt(p): return [p[0] * CW, p[1] * CH]

def knob(key, ckey, ekey, pitch):
    c = pt(P[ckey]); e = pt(P[ekey])
    return {"rect": R(M[key]), "cx": c[0], "cy": c[1], "r": abs(e[0] - c[0]), "pitch": pitch, "frames": M['knob_frames']}

lay = {
    "radio": R(M['radio']), "shadow": R(M['shadow']), "back": R(MB['back']),
    "knob_tune": knob('knob_tune', 'knob_tune_c', 'knob_tune_e', M['tune_pitch_deg']),
    "knob_vol": knob('knob_vol', 'knob_vol_c', 'knob_vol_e', M['vol_pitch_deg']),
    "needle": R(M['needle']), "needle_x0": M['needle_x0'] * CW,
    "x88": P['x88'] * CW, "x108": P['x108'] * CW,
    "dialwin": R(M['dialwin']), "dial_label": R(P['dial_label']),
    "tick_band": [P['tick_band'][0] * CH, P['tick_band'][1] * CH],
    "badge": R(P['badge']), "plate": R(P['plate']), "cm": P['front_cm'] * CW,
    "fader": R(MB['fader']), "eq_x": [x * CW for x in P['eq_x']],
    "eq_top": P['eq_top'] * CH, "eq_bottom": P['eq_bottom'] * CH,
    "sel_positions": P['sel_positions'],
    "selectors": {}, "toggles": {},
}
for key in ('region', 'scene'):
    c = pt(P[f'sel_{key}_c'])
    lay['selectors'][key] = {"rect": R(MB[f'sel_{key}']), "cx": c[0], "cy": c[1],
                             "labels": P[f'sel_{key}_labels'], "lpos": [pt(p) for p in P[f'sel_{key}_lpos']],
                             "angles": MB['sel_angles']}
for key in ('transistor', 'poor', 'vibe', 'labels'):
    lay['toggles'][key] = {"rect": R(MB['tog_' + key]), "hit": R(P[f'tog_{key}_hit'])}
json.dump(lay, open(OUT + '/layout.json', 'w'), indent=1)

def webp(src, dst, q=90, lossless=False):
    im = Image.open(src)
    im.save(OUT + '/' + dst, 'WEBP', quality=q, lossless=lossless, method=6)

webp(F + '/radio.png', 'radio.webp', 92)
webp(F + '/back.png', 'back.webp', 92)
# shadow: keep only alpha (black), soften slightly
sh = Image.open(F + '/shadow.png').convert('RGBA')
a = np.array(sh)[..., 3]
hh, ww = a.shape
def ramp1(n, frac):
    t = np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / (n * frac), 0, 1); return t * t * (3 - 2 * t)
wx = ramp1(ww, 0.14)
wy = np.clip(np.arange(hh) / (hh * 0.30), 0, 1); wy = wy * wy * (3 - 2 * wy)
a = (a.astype(np.float32) * np.outer(wy, wx)).astype(np.uint8)
out = np.zeros((hh, ww, 4), np.uint8); out[..., 3] = a
Image.fromarray(out).save(OUT + '/shadow.webp', 'WEBP', quality=88, method=6)
for f in glob.glob(F + '/knob_*.png') + glob.glob(F + '/tog_*.png') + glob.glob(F + '/sel_*.png'):
    webp(f, os.path.basename(f).replace('.png', '.webp'), 92)
# toggle OFF crops come straight from the back plate (rendered with all switches off)
backim = Image.open(F + '/back.png'); bw, bh = backim.size; br = MB['back']
for key in ('transistor', 'poor', 'vibe', 'labels'):
    r = MB['tog_' + key]
    box = (round((r[0] - br[0]) / (br[2] - br[0]) * bw), round((r[1] - br[1]) / (br[3] - br[1]) * bh),
           round((r[2] - br[0]) / (br[2] - br[0]) * bw), round((r[3] - br[1]) / (br[3] - br[1]) * bh))
    on = Image.open(F + f'/tog_{key}_on.png')
    backim.crop(box).resize(on.size, Image.LANCZOS).save(OUT + f'/tog_{key}_off.webp', 'WEBP', quality=92, method=6)
webp(F + '/needle.png', 'needle.webp', lossless=True)
fa = np.array(Image.open(F + '/fader.png').convert('RGBA')).astype(np.float32)
al = fa[..., 3]
base = np.median(np.concatenate([al[:6].ravel(), al[-6:].ravel(), al[:, :6].ravel(), al[:, -6:].ravel()]))
al = np.clip((al - base) / max(1.0, 255 - base) * 255, 0, 255)
hh, ww = al.shape
def win(n):
    t = np.minimum(np.arange(n), np.arange(n)[::-1]) / (n * 0.32)
    t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)
wnd = np.outer(win(hh), win(ww))
lum = fa[..., :3].mean(axis=2)
cap = (al > 245)
al = np.where(cap, al, al * wnd * 0.8)
fa[..., 3] = al
Image.fromarray(fa.astype(np.uint8)).save(OUT + '/fader.webp', 'WEBP', lossless=True)
print('fader base alpha', base)
w = np.array(Image.open(F + '/dial_with_glass.png').convert('RGB')).astype(np.float32)
n = np.array(Image.open(F + '/dial_no_glass.png').convert('RGB')).astype(np.float32)
sheen = np.clip(w - 0.9 * n, 0, 255).astype(np.uint8)
Image.fromarray(sheen).save(OUT + '/dial_sheen.webp', 'WEBP', quality=90, method=6)
for f in glob.glob('/home/claude/work/bgfinal/bg_*.jpg'):
    Image.open(f).save(OUT + '/' + os.path.basename(f), 'JPEG', quality=88, optimize=True, progressive=True)
tot = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
print('assets', len(os.listdir(OUT)), 'files', round(tot / 1e6, 1), 'MB')
