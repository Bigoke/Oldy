"""Offline composite of what the app draws, to verify alignment. Usage: python3 sim.py scene freq side out"""
import json, sys
from PIL import Image
G = '/home/claude/oldy/app/src/main/assets/gfx/'
L = json.load(open(G + 'layout.json'))
scene = sys.argv[1] if len(sys.argv) > 1 else 'studio'
freq = float(sys.argv[2]) if len(sys.argv) > 2 else 94.7
side = sys.argv[3] if len(sys.argv) > 3 else 'front'
out = sys.argv[4] if len(sys.argv) > 4 else '/tmp/sim.jpg'
W, H = 2772, 1272   # OnePlus 15 landscape
CW, CH = 2800.0, 1284.0
s = max(W / CW, H / CH); ox = W / 2 - CW / 2 * s; oy = H / 2 - CH / 2 * s
def rect(r, dx=0, dy=0):
    return (round(ox + (r[0] + dx) * s), round(oy + (r[1] + dy) * s), round(ox + (r[2] + dx) * s), round(oy + (r[3] + dy) * s))
canvas = Image.new('RGBA', (W, H), (0, 0, 0, 255))
bg = Image.open(G + f'bg_{scene}.jpg').convert('RGBA')
canvas.alpha_composite(bg.resize((round(CW * s), round(CH * s))), (round(ox), round(oy)))
def put(name, r, dx=0, dy=0):
    x0, y0, x1, y1 = rect(r, dx, dy)
    im = Image.open(G + name).convert('RGBA').resize((x1 - x0, y1 - y0), Image.LANCZOS)
    canvas.alpha_composite(im, (x0, y0))
put('shadow.webp', L['shadow'])
if side == 'front':
    put('radio.webp', L['radio'])
    tune_angle = (freq - 87.5) / (20 / 1080)
    def frame(a, pitch, n):
        p = a % pitch; return round(((pitch - p) % pitch) / pitch * n) % n
    put(f"knob_tune_{frame(tune_angle, L['knob_tune']['pitch'], 8)}.webp", L['knob_tune']['rect'])
    put(f"knob_vol_{frame(150, L['knob_vol']['pitch'], 8)}.webp", L['knob_vol']['rect'])
    nx = L['x88'] + (freq - 88) / 20 * (L['x108'] - L['x88'])
    put('needle.webp', L['needle'], nx - L['needle_x0'])
else:
    put('back.webp', L['back'])
    for k, t in L['toggles'].items(): put(f'tog_{k}_on.webp', t['rect'])
    for k, sel in L['selectors'].items(): put(f"sel_{k}_{sel['angles'][len(sel['angles'])//2]}.webp", sel['rect'])
    trav = (L['eq_bottom'] - L['eq_top']) / 2
    for i, x in enumerate(L['eq_x']):
        put('fader.webp', L['fader'], x - L['eq_x'][0], -[3, 6, 2, 0, -3, 4, 8][i] / 12 * trav)
canvas.convert('RGB').save(out, quality=92)
print('ok', out)
