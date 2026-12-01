"""Oldy radio - photoreal Blender (bpy) build + render passes.
Units: 1 BU = 1 cm. Front of radio faces -Y. Camera looks +Y.
"""
import bpy, bmesh, math, os, sys, json
from mathutils import Vector, Matrix

ARGS = json.loads(os.environ.get('RADIO_ARGS', '{}'))
OUT = ARGS.get('out', '/home/claude/work/out')
os.makedirs(OUT, exist_ok=True)
FONTS = '/home/claude/work/fonts/'
HDR = '/home/claude/work/hdr/'
TEX = '/home/claude/work/tex/'

RES_X, RES_Y = 2800, 1284
FOCAL = 100.0
CAM_D = 142.5
TILT = 2.0
CENTER_Z = 8.6

YF = -4.5  # case front plane

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
C = bpy.context

# ------------------------------------------------------------ helpers
def link(ob):
    scene.collection.objects.link(ob)
    return ob

def mesh_from_bm(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    return link(bpy.data.objects.new(name, me))

def box(name, x0, x1, y0, y1, z0, z1, mat=None, bevel=0.0, seg=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 + (v.co.x + 0.5) * (x1 - x0)
        v.co.y = y0 + (v.co.y + 0.5) * (y1 - y0)
        v.co.z = z0 + (v.co.z + 0.5) * (z1 - z0)
    ob = mesh_from_bm(name, bm)
    if bevel > 0:
        m = ob.modifiers.new('bev', 'BEVEL'); m.width = bevel; m.segments = seg
        m.limit_method = 'ANGLE'; m.harden_normals = False
    if mat: ob.data.materials.append(mat)
    smooth(ob)
    return ob

def smooth(ob):
    for p in ob.data.polygons: p.use_smooth = True
    try:
        ob.modifiers.new('ws', 'WEIGHTED_NORMAL')
    except Exception:
        pass

def boolean(ob, cutter, op='DIFFERENCE'):
    m = ob.modifiers.new('b_' + cutter.name, 'BOOLEAN')
    m.operation = op; m.object = cutter; m.solver = 'EXACT'
    cutter.hide_render = True; cutter.hide_viewport = True
    # move boolean before bevel
    while ob.modifiers.find(m.name) > 0:
        with C.temp_override(object=ob):
            bpy.ops.object.modifier_move_up(modifier=m.name)
    return m

def nodes_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    return m, nt, nt.nodes, nt.links, nt.nodes['Principled BSDF']

def setin(bsdf, key, val):
    if key in bsdf.inputs: bsdf.inputs[key].default_value = val

# ------------------------------------------------------------ materials
def plastic(name, rgb, rough=0.38, ribs=0.0, wear=True):
    m, nt, N, L, b = nodes_mat(name)
    setin(b, 'Base Color', (*rgb, 1)); setin(b, 'Roughness', rough)
    setin(b, 'Coat Weight', 0.15); setin(b, 'Coat Roughness', 0.25)
    tc = N.new('ShaderNodeTexCoord')
    # subtle colour variation & micro bump (aged plastic)
    noise = N.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 3.0
    noise.inputs['Detail'].default_value = 6
    L.new(tc.outputs['Object'], noise.inputs['Vector'])
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
    mix.inputs['Factor'].default_value = 0.10 if wear else 0.0
    mix.inputs['A'].default_value = (*rgb, 1)
    L.new(noise.outputs['Color'], mix.inputs['B'])
    L.new(mix.outputs['Result'], b.inputs['Base Color'])
    fine = N.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = 180.0
    fine.inputs['Detail'].default_value = 3
    L.new(tc.outputs['Object'], fine.inputs['Vector'])
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.04
    bump.inputs['Distance'].default_value = 0.02
    h = fine.outputs['Fac']
    if ribs > 0:
        sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs['Vector'])
        mul = N.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
        mul.inputs[1].default_value = 2 * math.pi / ribs
        L.new(sep.outputs['Z'], mul.inputs[0])
        sn = N.new('ShaderNodeMath'); sn.operation = 'SINE'; L.new(mul.outputs[0], sn.inputs[0])
        ab = N.new('ShaderNodeMath'); ab.operation = 'ABSOLUTE'; L.new(sn.outputs[0], ab.inputs[0])
        add = N.new('ShaderNodeMath'); add.operation = 'MULTIPLY_ADD'
        L.new(fine.outputs['Fac'], add.inputs[0]); add.inputs[1].default_value = 0.08
        L.new(ab.outputs[0], add.inputs[2])
        h = add.outputs[0]
        bump.inputs['Strength'].default_value = 0.35
        bump.inputs['Distance'].default_value = 0.015
    L.new(h, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m

def metal(name, rgb=(0.86, 0.86, 0.85), rough=0.12, brushed_radial_axis=None, grooves=0.0, center=(0, 0, 0)):
    m, nt, N, L, b = nodes_mat(name)
    setin(b, 'Base Color', (*rgb, 1)); setin(b, 'Metallic', 1.0); setin(b, 'Roughness', rough)
    if brushed_radial_axis:
        setin(b, 'Anisotropic', 0.85)
        tg = N.new('ShaderNodeTangent'); tg.direction_type = 'RADIAL'; tg.axis = brushed_radial_axis
        L.new(tg.outputs['Tangent'], b.inputs['Tangent'])
    if grooves > 0:
        tc = N.new('ShaderNodeTexCoord')
        sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs['Vector'])
        # radius in XZ (object local; knob axis = local Y)
        x2 = N.new('ShaderNodeMath'); x2.operation = 'MULTIPLY'; L.new(sep.outputs['X'], x2.inputs[0]); L.new(sep.outputs['X'], x2.inputs[1])
        z2 = N.new('ShaderNodeMath'); z2.operation = 'MULTIPLY'; L.new(sep.outputs['Z'], z2.inputs[0]); L.new(sep.outputs['Z'], z2.inputs[1])
        s = N.new('ShaderNodeMath'); s.operation = 'ADD'; L.new(x2.outputs[0], s.inputs[0]); L.new(z2.outputs[0], s.inputs[1])
        r = N.new('ShaderNodeMath'); r.operation = 'SQRT'; L.new(s.outputs[0], r.inputs[0])
        mul = N.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 2 * math.pi / grooves
        L.new(r.outputs[0], mul.inputs[0])
        sn = N.new('ShaderNodeMath'); sn.operation = 'SINE'; L.new(mul.outputs[0], sn.inputs[0])
        # radial-only noise (keeps rotational symmetry)
        nz = N.new('ShaderNodeTexNoise'); nz.noise_dimensions = '1D'; nz.inputs['Scale'].default_value = 60
        L.new(r.outputs[0], nz.inputs['W'])
        add = N.new('ShaderNodeMath'); add.operation = 'MULTIPLY_ADD'
        L.new(nz.outputs['Fac'], add.inputs[0]); add.inputs[1].default_value = 0.8; L.new(sn.outputs[0], add.inputs[2])
        bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.12; bump.inputs['Distance'].default_value = 0.002
        L.new(add.outputs[0], bump.inputs['Height']); L.new(bump.outputs['Normal'], b.inputs['Normal'])
        rv = N.new('ShaderNodeMapRange'); L.new(nz.outputs['Fac'], rv.inputs['Value'])
        rv.inputs['To Min'].default_value = rough * 0.8; rv.inputs['To Max'].default_value = rough * 1.3
        L.new(rv.outputs['Result'], b.inputs['Roughness'])
    return m

def simple(name, rgb, rough=0.5, metallic=0.0, emission=None):
    m, nt, N, L, b = nodes_mat(name)
    setin(b, 'Base Color', (*rgb, 1)); setin(b, 'Roughness', rough); setin(b, 'Metallic', metallic)
    return m

TEAL = (0.083, 0.300, 0.280)
M_case = plastic('teal_case', TEAL, 0.36)
M_panel = plastic('teal_panel', (0.080, 0.292, 0.272), 0.45, ribs=0.085)
M_slat = plastic('teal_slat', (0.083, 0.300, 0.280), 0.40, wear=False)
M_cloth = simple('cloth', (0.012, 0.014, 0.014), 0.9)
M_chrome = metal('chrome', (0.90, 0.90, 0.90), 0.06)
M_satin = metal('satin', (0.80, 0.80, 0.79), 0.28)
M_strip = metal('strip', (0.85, 0.86, 0.86), 0.35)
M_black = simple('badge_black', (0.008, 0.008, 0.009), 0.35)
M_paint = simple('paint', (0.78, 0.80, 0.78), 0.55)
M_needle = simple('needle', (0.75, 0.02, 0.015), 0.35)
M_shadowcav = simple('cavity', (0.02, 0.03, 0.03), 0.8)

def glass_mat():
    m, nt, N, L, b = nodes_mat('acrylic')
    setin(b, 'Base Color', (0.97, 0.99, 0.99, 1)); setin(b, 'Roughness', 0.02)
    setin(b, 'Transmission Weight', 1.0); setin(b, 'IOR', 1.49)
    return m
M_glass = glass_mat()

def dial_mat():
    m, nt, N, L, b = nodes_mat('dialcard')
    tex = N.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(TEX + 'dialcard.png')
    tex.interpolation = 'Cubic'
    L.new(tex.outputs['Color'], b.inputs['Base Color'])
    setin(b, 'Roughness', 0.38); setin(b, 'Metallic', 0.12)
    setin(b, 'Coat Weight', 0.3); setin(b, 'Coat Roughness', 0.08)
    return m
M_dial = dial_mat()

# ------------------------------------------------------------ geometry
W2 = 14.95; DEPTH = 9.0; H = 15.1
case = box('case', -W2, W2, YF, YF + DEPTH, 0, H, M_case, bevel=0.7, seg=8)
# cutouts
cut_dial = box('cut_dial', -14.3, 14.3, YF - 1, YF + 1.25, 11.65, 14.75, bevel=0.15, seg=3)
cut_panel = box('cut_panel', -14.3, 14.3, YF - 1, YF + 0.7, 0.72, 11.48, bevel=0.15, seg=3)
boolean(case, cut_dial); boolean(case, cut_panel)

# lower front panel plate (ribbed), with three grille openings
plate = box('plate', -14.24, 14.24, YF + 0.12, YF + 0.7, 0.78, 11.42, M_panel, bevel=0.08, seg=3)
GRILLES = [(-13.56, -6.94), (-6.56, -0.06), (0.36, 6.94)]
GZ0, GZ1 = 1.875, 10.875
for i, (a, bb) in enumerate(GRILLES):
    c = box(f'cut_g{i}', a, bb, YF - 1, YF + 2, GZ0, GZ1, bevel=0.08, seg=2)
    boolean(plate, c)
# cloth / cavity behind
box('cloth', -14.2, 7.2, YF + 1.6, YF + 1.7, 1.0, 11.2, M_cloth)
# slats
ROWS = 24
pitch = (GZ1 - GZ0) / ROWS
for i, (a, bb) in enumerate(GRILLES):
    for r in range(ROWS):
        z0 = GZ0 + r * pitch + pitch * 0.30
        z1 = z0 + pitch * 0.62
        box(f'slat{i}_{r}', a - 0.05, bb + 0.05, YF + 0.16, YF + 1.2, z0, z1, M_slat, bevel=0.07, seg=3)

# dial window parts
box('dial_back', -14.3, 14.3, YF + 1.05, YF + 1.25, 11.6, 14.8, M_dial)  # replaced by uv plane below
bpy.data.objects.remove(bpy.data.objects['dial_back'])
# dial card plane with UVs
bm = bmesh.new()
vs = [bm.verts.new(v) for v in [(-14.3, YF + 1.0, 11.65), (14.3, YF + 1.0, 11.65), (14.3, YF + 1.0, 14.75), (-14.3, YF + 1.0, 14.75)]]
f = bm.faces.new(vs)
uv = bm.loops.layers.uv.new()
for lp, co in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]): lp[uv].uv = co
dialcard = mesh_from_bm('dialcard', bm); dialcard.data.materials.append(M_dial)
# dial card is slightly curved (bowed) like printed metal sheet -> keep flat
glass = box('glass', -14.22, 14.22, YF + 0.06, YF + 0.30, 11.72, 14.68, M_glass, bevel=0.05, seg=2)
# chrome clips holding the glass
for x in [-13.85, -2.6, 8.9, 13.85]:
    box(f'clip_t{x}', x - 0.32, x + 0.32, YF - 0.02, YF + 0.35, 14.52, 14.82, M_chrome, bevel=0.04, seg=2)
for x in [-11.9, -0.4, 13.0]:
    box(f'clip_b{x}', x - 0.32, x + 0.32, YF - 0.02, YF + 0.35, 11.58, 11.86, M_chrome, bevel=0.04, seg=2)
# a thin dark gap shadow under dial window top lip
needle = box('needle', -0.035, 0.035, YF + 0.78, YF + 0.84, 11.80, 14.62, M_needle, bevel=0.012, seg=2)

# bottom strip
box('strip', -14.3, 14.3, YF - 0.06, YF + 0.5, 0.80, 1.30, M_strip, bevel=0.06, seg=3)

# feet
def foot(name, cx):
    bm = bmesh.new()
    pts = [(cx - 1.0, 0.4), (cx + 1.0, 0.4), (cx + 0.72, -1.25), (cx - 0.72, -1.25)]
    y0, y1 = YF + 1.0, YF + DEPTH - 1.0
    front = [bm.verts.new((x, y0, z)) for x, z in pts]
    back = [bm.verts.new((x, y1, z)) for x, z in pts]
    bm.faces.new(front[::-1]); bm.faces.new(back)
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new([front[i], front[j], back[j], back[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = mesh_from_bm(name, bm); ob.data.materials.append(M_case)
    m = ob.modifiers.new('bev', 'BEVEL'); m.width = 0.18; m.segments = 4
    smooth(ob); return ob
foot('foot_l', -9.3); foot('foot_r', 9.3)

# handle (U shape), unioned
hb = box('handle', -8.06, 8.06, -0.7, 0.7, 17.55, 18.5, M_case)
p1 = box('hp1', -8.06, -7.12, -0.7, 0.7, 14.6, 18.5)
p2 = box('hp2', 7.12, 8.06, -0.7, 0.7, 14.6, 18.5)
for p in (p1, p2):
    m = hb.modifiers.new('u' + p.name, 'BOOLEAN'); m.operation = 'UNION'; m.object = p; m.solver = 'EXACT'
    p.hide_render = True; p.hide_viewport = True
for mm in list(hb.modifiers):
    if mm.type == 'WEIGHTED_NORMAL': hb.modifiers.remove(mm)
mb = hb.modifiers.new('bev', 'BEVEL'); mb.width = 0.32; mb.segments = 6; mb.limit_method = 'ANGLE'
hb.modifiers.new('ws', 'WEIGHTED_NORMAL')

# ------------------------------------------------------------ knobs
def knurl_knob(name, r_out, r_in, ridges, y_back, y_front, face_r, face_mat, rim_mat, cx, cz, dome=0.0):
    """Knob centred at origin in local space, axis = local Y (front = -Y). Rounded knurl ridges."""
    bm = bmesh.new()
    n = ridges * 4
    amp = r_out - r_in
    def ring(y, rfun, mat):
        return [bm.verts.new((rfun(i) * math.cos(2 * math.pi * i / n), y, rfun(i) * math.sin(2 * math.pi * i / n))) for i in range(n)]
    prof = lambda i: r_out - amp * (0.5 - 0.5 * math.cos(2 * math.pi * (i % 4) / 4))
    rings = [ring(y_back, prof, 0), ring(y_front + 0.04, prof, 0)]
    mats = [0]
    # rounded front edge of knurl
    rings.append(ring(y_front, lambda i: r_in - 0.03, 0)); mats.append(0)
    rings.append(ring(y_front - 0.05, lambda i: face_r + 0.02, 0)); mats.append(0)
    # face
    K = 26
    for k in range(K):
        rr = face_r * (1 - k / K)
        dy = y_front - 0.06 - dome * (1 - (rr / face_r) ** 2)
        rings.append(ring(dy, lambda i, rr=rr: rr, 1)); mats.append(1)
    for a in range(len(rings) - 1):
        A, B = rings[a], rings[a + 1]
        mi = 1 if a >= 3 else 0
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new([A[i], A[j], B[j], B[i]]); f.material_index = mi; f.smooth = True
    centre = bm.verts.new((0, y_front - 0.06 - dome, 0))
    last = rings[-1]
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new([last[i], last[j], centre]); f.material_index = 1; f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = mesh_from_bm(name, bm)
    ob.data.materials.append(rim_mat); ob.data.materials.append(face_mat)
    ob.location = (cx, 0, cz)
    return ob

KNOB_T = (10.64, 8.55)
KNOB_V = (10.64, 3.95)
M_knobface = metal('knobface', (0.88, 0.88, 0.87), 0.20, brushed_radial_axis='Y', grooves=0.018)
M_knobrim = metal('knobrim', (0.88, 0.88, 0.88), 0.10)
TUNE_RIDGES = 120
VOL_RIDGES = 48
kt = knurl_knob('knob_tune', 2.12, 2.07, TUNE_RIDGES, YF + 0.2, YF - 1.35, 1.92, M_knobface, M_knobrim, *KNOB_T, dome=0.08)
# shadow ring / bezel behind tuning knob
bez = bpy.data.objects.new('bezel', None)
# volume: skirt disc + knurled cap
sk = knurl_knob('vol_skirt', 1.28, 1.28, 60, YF + 0.15, YF - 0.10, 1.22, M_knobface, M_satin, *KNOB_V, dome=0.0)
kv = knurl_knob('knob_vol', 0.92, 0.885, VOL_RIDGES, YF - 0.1, YF - 1.05, 0.74, M_knobface, M_knobrim, *KNOB_V, dome=0.06)

# printed labels
def text(name, s, font, size, x, z, y=YF + 0.10, mat=M_paint, align='CENTER', spacing=1.0, extrude=0.004):
    cu = bpy.data.curves.new(name, 'FONT'); cu.body = s
    cu.font = bpy.data.fonts.load(font); cu.size = size; cu.align_x = align; cu.align_y = 'CENTER'
    cu.space_character = spacing; cu.extrude = extrude
    ob = link(bpy.data.objects.new(name, cu))
    ob.rotation_euler = (math.radians(90), 0, 0); ob.location = (x, y, z)
    ob.data.materials.append(mat)
    return ob
text('t_volume', 'VOLUME', FONTS + 'Michroma-Regular.ttf.ttf', 0.36, KNOB_V[0], KNOB_V[1] + 1.75, spacing=1.25)
text('t_off', 'OFF', FONTS + 'Michroma-Regular.ttf.ttf', 0.32, KNOB_V[0] - 2.05, KNOB_V[1] - 0.05, spacing=1.2)
# badge
box('badge_rim', -12.50, -7.80, YF - 0.05, YF + 0.30, 2.82, 3.86, M_chrome, bevel=0.06, seg=3)
box('badge', -12.40, -7.90, YF - 0.09, YF + 0.30, 2.92, 3.76, M_black, bevel=0.03, seg=2)
text('t_badge', 'SOLID STATE', FONTS + 'Michroma-Regular.ttf.ttf', 0.40, -10.15, 3.34, y=YF - 0.095, mat=M_chrome, spacing=1.3, extrude=0.008)

# ------------------------------------------------------------ BACK PANEL (settings)
YB = YF + DEPTH  # back plane (+Y)
def bx(sx): return -sx  # screen-x (seen from back) -> world x
cut_back = box('cut_back', -13.9, 13.9, YB - 0.7, YB + 1, 0.95, 14.25, bevel=0.15, seg=3)
boolean(case, cut_back)
def brushed_alu(name):
    m, nt, N, L, b = nodes_mat(name)
    setin(b, 'Base Color', (0.80, 0.80, 0.78, 1)); setin(b, 'Metallic', 1.0); setin(b, 'Roughness', 0.30)
    setin(b, 'Anisotropic', 0.7)
    tg = N.new('ShaderNodeTangent'); tg.direction_type = 'UV_MAP' if False else 'RADIAL'; tg.axis = 'Z'
    # linear brushing along X: use a noise stretched in X as bump + roughness
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.4, 60, 60)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 8; nz.inputs['Detail'].default_value = 8
    L.new(mp.outputs['Vector'], nz.inputs['Vector'])
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.08; bump.inputs['Distance'].default_value = 0.003
    L.new(nz.outputs['Fac'], bump.inputs['Height']); L.new(bump.outputs['Normal'], b.inputs['Normal'])
    rv = N.new('ShaderNodeMapRange'); L.new(nz.outputs['Fac'], rv.inputs['Value'])
    rv.inputs['To Min'].default_value = 0.22; rv.inputs['To Max'].default_value = 0.36
    L.new(rv.outputs['Result'], b.inputs['Roughness'])
    return m
M_alu = brushed_alu('alu')
M_ink = simple('ink', (0.015, 0.015, 0.016), 0.45)
M_bake = simple('bakelite', (0.012, 0.010, 0.009), 0.22)
M_inlay = simple('inlay', (0.85, 0.84, 0.80), 0.4)
M_slot = simple('slot', (0.005, 0.005, 0.005), 0.9)
M_red = simple('redink', (0.55, 0.03, 0.02), 0.5)
bplate = box('bplate', -13.82, 13.82, YB - 0.6, YB - 0.10, 1.03, 14.17, M_alu, bevel=0.05, seg=2)
PF = YB - 0.10  # plate face (facing +Y)
def btext(name, s, size, sx, z, font='ArchivoNarrow.ttf', mat=M_ink, align='CENTER', spacing=1.0, ext=0.002, var=None):
    cu = bpy.data.curves.new(name, 'FONT'); cu.body = s
    cu.font = bpy.data.fonts.load(FONTS + font); cu.size = size; cu.align_x = align; cu.align_y = 'CENTER'
    cu.space_character = spacing; cu.extrude = ext; cu.space_line = 0.95
    ob = link(bpy.data.objects.new(name, cu))
    ob.rotation_euler = (math.radians(90), 0, math.radians(180)); ob.location = (bx(sx), PF + 0.003, z)
    ob.data.materials.append(mat); return ob
def bline(name, sx0, z0, sx1, z1, w=0.02, mat=M_ink):
    import math as _m
    L_ = _m.hypot(sx1 - sx0, z1 - z0)
    ob = box(name, -L_ / 2, L_ / 2, -0.001, 0.001, -w / 2, w / 2, mat)
    ob.location = (bx((sx0 + sx1) / 2), PF + 0.002, (z0 + z1) / 2)
    ob.rotation_euler = (0, _m.atan2(-(z1 - z0), -(sx1 - sx0)), 0)
    return ob
# screws
def screw(name, sx, z):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.32, location=(bx(sx), PF, z), segments=48, ring_count=24)
    o = C.active_object; o.name = name; o.scale = (1, 0.35, 1); o.data.materials.append(M_chrome)
    for p in o.data.polygons: p.use_smooth = True
    for k in range(2):
        sl = box(name + f'_s{k}', -0.26, 0.26, -0.2, 0.2, -0.035, 0.035, M_slot)
        sl.location = (bx(sx), PF + 0.1, z); sl.rotation_euler = (0, math.radians(45 + 90 * k), 0)
for i, (sx, z) in enumerate([(-13.1, 13.5), (13.1, 13.5), (-13.1, 1.7), (13.1, 1.7)]):
    screw(f'screw{i}', sx, z)
# header
btext('b_brand', 'OLDY', 0.62, -12.2, 13.35, font='Michroma-Regular.ttf.ttf', align='LEFT', spacing=1.3, ext=0.003)
btext('b_model', 'MODEL FM-66  ·  SOLID STATE  ·  MADE IN SOUTH AFRICA', 0.30, -6.9, 13.33, align='LEFT', spacing=1.15)
btext('b_turn', 'TAP CASE TO TURN RADIO', 0.30, 12.1, 13.33, align='RIGHT', spacing=1.15)
bline('b_hl', -12.2, 12.85, 12.1, 12.85, w=0.025)

# chicken-head selector knob
def chicken(name):
    bm = bmesh.new()
    pts = []
    for h, sc in ((0.0, 1.0), (0.75, 0.86)):
        for i in range(32):
            a = 2 * math.pi * i / 32
            pts.append((0.62 * sc * math.cos(a), -h, 0.62 * sc * math.sin(a)))
        for i in range(16):
            a = 2 * math.pi * i / 16
            pts.append((0.16 * sc * math.cos(a), -h, 1.55 * sc + 0.16 * sc * math.sin(a)))
            pts.append((0.16 * sc * math.cos(a), -h, -0.75 * sc + 0.16 * sc * math.sin(a)))
    vs = [bm.verts.new(p) for p in pts]
    bmesh.ops.convex_hull(bm, input=vs)
    ob = mesh_from_bm(name, bm)
    m = ob.modifiers.new('bev', 'BEVEL'); m.width = 0.12; m.segments = 5; m.limit_method = 'ANGLE'
    sub = ob.modifiers.new('sub', 'SUBSURF'); sub.levels = 1; sub.render_levels = 2
    for p in ob.data.polygons: p.use_smooth = True
    ob.data.materials.append(M_bake)
    inl = box(name + '_inlay', -0.04, 0.04, -0.80, -0.70, 0.35, 1.45, M_inlay)
    inl.parent = ob
    base = bpy.data.objects.new(name + '_base', None)
    return ob
SEL_POS = 8
SEL_SPAN = 280.0
def sel_angle(i):  # degrees, 0 = up, clockwise positive (as seen from back)
    return -SEL_SPAN / 2 + i * SEL_SPAN / (SEL_POS - 1)
REGIONS = ['JOHANNESBURG', 'PRETORIA', 'CAPE TOWN', 'DURBAN', 'GQEBERHA', 'EAST LONDON', 'BLOEMFONTEIN', 'POLOKWANE']
SCENES = ['STUDIO', 'MORNING', 'SUNSET', 'NIGHT', 'BUSHVELD', 'BEACH', 'LOUNGE', 'MY PHOTO']
SELS = {'region': (-8.6, 9.0, 'STATION REGION', REGIONS), 'scene': (-8.6, 3.55, 'BACKDROP', SCENES)}
sel_objs = {}
for key, (sx, z, title, labels) in SELS.items():
    # skirt plate (chrome ring) + knob
    bpy.ops.mesh.primitive_cylinder_add(radius=0.95, depth=0.12, vertices=96, location=(bx(sx), PF + 0.06, z), rotation=(math.radians(90), 0, 0))
    r = C.active_object; r.name = key + '_ring'; r.data.materials.append(M_satin)
    for p in r.data.polygons: p.use_smooth = True
    kn = chicken(key + '_knob')
    kn.rotation_mode = 'XYZ'
    holder = bpy.data.objects.new(key + '_holder', None); link(holder)
    holder.location = (bx(sx), PF + 0.12, z)
    holder.rotation_euler = (0, 0, math.radians(180))  # face +Y
    kn.parent = holder
    sel_objs[key] = holder
    btext('t_' + key, title, 0.32, sx, z + 2.55, font='Michroma-Regular.ttf.ttf', spacing=1.2)
    for i, lab in enumerate(labels):
        a = math.radians(sel_angle(i))
        tx, tz = math.sin(a), math.cos(a)
        bline(f'tick_{key}{i}', sx + 1.08 * tx, z + 1.08 * tz, sx + 1.32 * tx, z + 1.32 * tz, w=0.035)
        al = 'CENTER' if abs(tx) < 0.3 else ('LEFT' if tx > 0 else 'RIGHT')
        R = 1.52
        btext(f'l_{key}{i}', lab, 0.33, sx + R * tx + ((0.05 + (0.14 if abs(tx) < 0.5 else 0)) if al == 'LEFT' else -(0.05 + (0.14 if abs(tx) < 0.5 else 0)) if al == 'RIGHT' else 0), z + R * tz + (0.12 if al == 'CENTER' else 0), align=al, spacing=1.05)
def set_sel(key, deg):
    # rotate knob about the axis pointing out of panel (+Y world)
    kn = bpy.data.objects[key + '_knob']
    kn.rotation_euler = (0, math.radians(deg), 0)

# toggles
TOG = [('TRANSISTOR\nSOUND', 'transistor'), ('POOR\nSIGNAL', 'poor'), ('VIBRATION', 'vibe'), ('DIAL\nLABELS', 'labels')]
TOG_SX = 10.9
TOG_Z = [10.55, 7.85, 5.15, 2.45]
def toggle(name, sx, z):
    parts = []
    bpy.ops.mesh.primitive_cylinder_add(radius=0.42, depth=0.14, vertices=6, location=(bx(sx), PF + 0.07, z), rotation=(math.radians(90), 0, 0))
    nut = C.active_object; nut.name = name + '_nut'; nut.data.materials.append(M_chrome)
    mb = nut.modifiers.new('bev', 'BEVEL'); mb.width = 0.03; mb.segments = 2
    bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=0.32, vertices=48, location=(bx(sx), PF + 0.22, z), rotation=(math.radians(90), 0, 0))
    bu = C.active_object; bu.name = name + '_bush'; bu.data.materials.append(M_chrome)
    for p in bu.data.polygons: p.use_smooth = True
    piv = bpy.data.objects.new(name + '_pivot', None); link(piv); piv.location = (bx(sx), PF + 0.36, z)
    # bat handle: tapered cylinder along +Y (pivot local), length 1.35
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=0.10, radius2=0.155, depth=1.35)
    for v in bm.verts: v.co.z += 0.675
    ob = mesh_from_bm(name + '_bat', bm)
    sph = bpy.ops.mesh.primitive_uv_sphere_add(radius=0.16, location=(0, 0, 1.35), segments=32, ring_count=16)
    tip = C.active_object; tip.name = name + '_tip'
    for o in (ob, tip):
        o.data.materials.append(M_chrome)
        for p in o.data.polygons: p.use_smooth = True
    holder = bpy.data.objects.new(name + '_h', None); link(holder)
    holder.parent = piv
    holder.rotation_euler = (math.radians(-90), 0, 0)  # local z -> world +Y
    ob.parent = holder; tip.parent = holder
    return piv
tog_objs = {}
for (title, key), z in zip(TOG, TOG_Z):
    tog_objs[key] = toggle('tog_' + key, TOG_SX, z)
    btext('t_tog' + key, title, 0.36, TOG_SX - 1.0, z, align='RIGHT', spacing=1.08)
    btext('t_on' + key, 'ON', 0.30, TOG_SX + 0.95, z + 0.55, align='LEFT')
    btext('t_off' + key, 'OFF', 0.30, TOG_SX + 0.95, z - 0.55, align='LEFT')
def set_toggle(key, on):
    tog_objs[key].rotation_euler = (math.radians(22 if on else -22), 0, 0)
for k in tog_objs: set_toggle(k, False)
bline('b_div1', -3.6, 1.8, -3.6, 12.2, w=0.02)
bline('b_div2', 7.0, 1.8, 7.0, 12.2, w=0.02)

# graphic equaliser
EQ_BANDS = ['60', '150', '400', '1K', '2.4K', '6K', '15K']
EQ_X0, EQ_DX = -1.25, 1.22
EQ_Z0, EQ_Z1 = 3.1, 10.4   # slot travel (bottom/top of cap centre)
btext('t_eq', 'GRAPHIC EQUALIZER', 0.32, EQ_X0 + 3 * EQ_DX, 11.75, font='Michroma-Regular.ttf.ttf', spacing=1.2)
for i, lab in enumerate(EQ_BANDS):
    sx = EQ_X0 + i * EQ_DX
    c = box(f'eqcut{i}', bx(sx) - 0.07, bx(sx) + 0.07, PF - 0.4, PF + 0.5, EQ_Z0 - 0.35, EQ_Z1 + 0.35, bevel=0.06, seg=3)
    boolean(bplate, c)
    box(f'eqslot{i}', bx(sx) - 0.075, bx(sx) + 0.075, PF - 0.3, PF - 0.02, EQ_Z0 - 0.36, EQ_Z1 + 0.36, M_slot)
    btext(f't_eqf{i}', lab, 0.34, sx, EQ_Z0 - 0.95, spacing=1.05)
btext('t_hz', 'Hz', 0.26, EQ_X0 - 0.62, EQ_Z0 - 0.95, align='RIGHT')
for db, z in [('+12', EQ_Z1), ('+6', (EQ_Z0 + EQ_Z1) / 2 + (EQ_Z1 - EQ_Z0) / 4), ('0', (EQ_Z0 + EQ_Z1) / 2), ('-6', (EQ_Z0 + EQ_Z1) / 2 - (EQ_Z1 - EQ_Z0) / 4), ('-12', EQ_Z0)]:
    btext('t_db' + db, db, 0.30, EQ_X0 - 0.62, z, align='RIGHT')
    for i in range(7):
        sx = EQ_X0 + i * EQ_DX
        w = 0.035 if db == '0' else 0.02
        bline(f'eqt{db}_{i}', sx - 0.42, z, sx - 0.2, z, w=w)
        bline(f'eqt2{db}_{i}', sx + 0.2, z, sx + 0.42, z, w=w)
btext('t_db', 'dB', 0.26, EQ_X0 - 0.62, EQ_Z1 + 0.6, align='RIGHT')
# fader cap (sprite rendered separately)
def fader_cap(name):
    cap = box(name, -0.30, 0.30, -0.55, 0, -0.22, 0.22, M_bake, bevel=0.07, seg=4)
    for k in range(5):
        r = box(name + f'_r{k}', -0.31, 0.31, -0.57, -0.40, -0.17 + k * 0.085 - 0.012, -0.17 + k * 0.085 + 0.012, M_bake, bevel=0.008, seg=1)
        r.parent = cap
    ln = box(name + '_ln', -0.315, 0.315, -0.575, -0.30, -0.012, 0.012, M_inlay)
    ln.parent = cap
    stem = box(name + '_stem', -0.05, 0.05, -0.05, 0.4, -0.05, 0.05, M_chrome); stem.parent = cap
    holder = bpy.data.objects.new(name + '_h', None); link(holder)
    cap.parent = holder; holder.rotation_euler = (0, 0, math.radians(180))
    return holder
FADER = fader_cap('fader')
FADER.location = (bx(EQ_X0), PF + 0.02, (EQ_Z0 + EQ_Z1) / 2)
BACK_OBJS = [o.name for o in scene.objects if o.name.startswith(('b', 't_', 'l_', 'tick_', 'eq', 'region', 'scene', 'tog', 'screw', 'fader'))]

# ------------------------------------------------------------ ground (shadow catcher)
bpy.ops.mesh.primitive_plane_add(size=2000, location=(0, 0, -1.25))
ground = C.active_object; ground.name = 'ground'
ground.is_shadow_catcher = True
ground.data.materials.append(simple('groundmat', (0.5, 0.5, 0.5), 0.8))

# ------------------------------------------------------------ world + lights
world = bpy.data.worlds.new('w'); scene.world = world; world.use_nodes = True
wn = world.node_tree.nodes; wl = world.node_tree.links
env = wn.new('ShaderNodeTexEnvironment'); env.image = bpy.data.images.load(HDR + ARGS.get('hdr', 'san_giuseppe_bridge_2k.hdr'))
mp = wn.new('ShaderNodeMapping'); tcw = wn.new('ShaderNodeTexCoord')
mp.inputs['Rotation'].default_value = (0, 0, math.radians(ARGS.get('hdr_rot', 110)))
wl.new(tcw.outputs['Generated'], mp.inputs['Vector']); wl.new(mp.outputs['Vector'], env.inputs['Vector'])
wl.new(env.outputs['Color'], wn['Background'].inputs['Color'])
wn['Background'].inputs['Strength'].default_value = ARGS.get('hdr_strength', 0.55)

def area(name, loc, size, power, color=(1, 1, 1), target=(0, 0, 8)):
    ld = bpy.data.lights.new(name, 'AREA'); ld.size = size; ld.energy = power; ld.color = color
    ld.shape = 'RECTANGLE'; ld.size_y = size * 0.7
    ob = link(bpy.data.objects.new(name, ld)); ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return ob
LP = ARGS.get('light', 1.0)
area('key', (-90, -110, 120), 70, 2.4e6 * LP, (1.0, 0.97, 0.92))
area('fill', (130, -90, 30), 90, 0.7e6 * LP, (0.92, 0.96, 1.0))
area('rim', (40, 120, 80), 50, 1.0e6 * LP, (1, 1, 1))

# ------------------------------------------------------------ camera
cam_d = bpy.data.cameras.new('cam'); cam_d.lens = FOCAL; cam_d.sensor_fit = 'HORIZONTAL'; cam_d.sensor_width = 36
cam = link(bpy.data.objects.new('cam', cam_d))
cam.location = (0, -CAM_D, CENTER_Z + CAM_D * math.tan(math.radians(TILT)))
cam.rotation_euler = (math.radians(90 - TILT), 0, 0)
cam_d.clip_start = 1; cam_d.clip_end = 100000
scene.camera = cam

# ------------------------------------------------------------ render settings
scene.render.engine = 'CYCLES'
cy = scene.cycles
cy.device = 'CPU'
cy.samples = ARGS.get('samples', 256)
cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.008
cy.use_denoising = True
try: cy.denoiser = 'OPENIMAGEDENOISE'
except Exception: pass
cy.max_bounces = 10; cy.transmission_bounces = 10; cy.glossy_bounces = 6
scene.render.resolution_x = RES_X; scene.render.resolution_y = RES_Y
scene.render.resolution_percentage = ARGS.get('pct', 50)
scene.render.film_transparent = True
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.image_settings.color_depth = '8'
try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = ARGS.get('look', 'AgX - Medium High Contrast')
except Exception as e:
    print('cm', e)
scene.view_settings.exposure = ARGS.get('exposure', 0.0)
scene.render.threads_mode = 'AUTO'

# ------------------------------------------------------------ projection helpers
def project(p):
    from bpy_extras.object_utils import world_to_camera_view
    C.view_layer.update()
    co = world_to_camera_view(scene, cam, Vector(p))
    return co.x, co.y  # 0..1, origin bottom-left

def set_border(xmin, xmax, zmin, zmax, y=YF - 0.5):
    pts = [project((x, y, z)) for x in (xmin, xmax) for z in (zmin, zmax)]
    pts += [project((x, YF + DEPTH, z)) for x in (xmin, xmax) for z in (zmin, zmax)]
    u0 = max(0, min(p[0] for p in pts)); u1 = min(1, max(p[0] for p in pts))
    v0 = max(0, min(p[1] for p in pts)); v1 = min(1, max(p[1] for p in pts))
    r = scene.render
    # snap to pixel grid at final res
    W = RES_X * r.resolution_percentage / 100; Hh = RES_Y * r.resolution_percentage / 100
    u0 = math.floor(u0 * W) / W; u1 = math.ceil(u1 * W) / W
    v0 = math.floor(v0 * Hh) / Hh; v1 = math.ceil(v1 * Hh) / Hh
    r.use_border = True; r.use_crop_to_border = True
    r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = u0, u1, v0, v1
    return (u0, 1 - v1, u1, 1 - v0)  # left, top, right, bottom in normalized image coords (top-left origin)

def render(path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)

def hide(names, flag=True):
    for n in names:
        o = bpy.data.objects.get(n)
        if o: o.hide_render = flag

meta = {}
mode = ARGS.get('mode', 'preview')
if mode.startswith('back'):
    cam.location = (0, CAM_D, CENTER_Z + CAM_D * math.tan(math.radians(TILT)))
    cam.rotation_euler = (math.radians(90 - TILT), 0, math.radians(180))
    for o in scene.objects:
        if o.type == 'LIGHT':
            o.location.y = -o.location.y; o.location.x = -o.location.x
            d = Vector((0, 0, 8)) - o.location
            o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
radio_objs = [o.name for o in scene.objects if o.type in ('MESH', 'FONT') and o.name != 'ground' and not o.hide_render]

if mode == 'preview':
    scene.render.use_border = False
    hide(['needle'], False)
    needle.location.x = (-10.0 + (94.7 - 88) / 20 * 18.0)
    scene.render.film_transparent = ARGS.get('transparent', False)
    if not scene.render.film_transparent:
        ground.is_shadow_catcher = False
        ground.data.materials[0] = simple('studio', (0.75, 0.75, 0.74), 0.9)
    if 'border' in ARGS: set_border(*ARGS['border'])
    render(OUT + '/preview.png')

elif mode == 'layers':
    # 1) radio layer (no needle). Floor stays in the scene for reflections/bounce but is invisible to camera.
    hide(['needle'])
    ground.is_shadow_catcher = False
    ground.data.materials[0] = simple('studiofloor', (0.75, 0.75, 0.74), 0.9)
    ground.visible_camera = False
    box_ = set_border(-15.2, 15.2, -1.4, 18.7)
    meta['radio'] = box_
    render(OUT + '/radio.png')
    # 2) shadow layer: radio invisible to camera but casts shadows
    ground.visible_camera = True; ground.is_shadow_catcher = True
    for n in radio_objs:
        o = bpy.data.objects[n]; o.visible_camera = False
    sb = set_border(-24, 24, -3.0, 6.0, y=-6)
    meta['shadow'] = sb
    render(OUT + '/shadow.png')
    for n in radio_objs:
        bpy.data.objects[n].visible_camera = True
    ground.visible_camera = False; ground.is_shadow_catcher = False
    # 3) knob frames
    FR = ARGS.get('knob_frames', 8)
    kb = set_border(KNOB_T[0] - 2.35, KNOB_T[0] + 2.35, KNOB_T[1] - 2.35, KNOB_T[1] + 2.35)
    meta['knob_tune'] = kb
    for i in range(FR):
        kt.rotation_euler.y = -math.radians(360 / TUNE_RIDGES) * i / FR
        render(OUT + f'/knob_tune_{i}.png')
    kt.rotation_euler.y = 0
    vb = set_border(KNOB_V[0] - 1.7, KNOB_V[0] + 1.7, KNOB_V[1] - 1.7, KNOB_V[1] + 1.7)
    meta['knob_vol'] = vb
    for i in range(FR):
        a = -math.radians(360 / VOL_RIDGES) * i / FR
        kv.rotation_euler.y = a
        sk.rotation_euler.y = a
        render(OUT + f'/knob_vol_{i}.png')
    kv.rotation_euler.y = 0; sk.rotation_euler.y = 0
    meta['tune_pitch_deg'] = 360 / TUNE_RIDGES
    meta['vol_pitch_deg'] = 360 / VOL_RIDGES
    meta['knob_frames'] = FR
    # 4) needle sprite (needle + its shadow on dial card), at x=0
    hide(radio_objs)
    hide(['needle', 'dialcard'], False)
    dialcard.is_shadow_catcher = True
    needle.location.x = 0
    nb = set_border(-0.5, 0.5, 11.65, 14.75, y=YF + 1.0)
    meta['needle'] = nb
    render(OUT + '/needle.png')
    dialcard.is_shadow_catcher = False
    hide(radio_objs, False); hide(['needle'])
    # dial window region for mapping freq -> x
    meta['dial_x88'] = project((-10.0, YF + 1.0, 13.2))[0]
    meta['dial_x108'] = project((8.0, YF + 1.0, 13.2))[0]
    meta['needle_x0'] = project((0.0, YF + 1.0, 13.2))[0]
    # 5) glass sheen over needle: render dial region with and without glass
    gb = set_border(-14.3, 14.3, 11.65, 14.75, y=YF + 0.2)
    meta['dialwin'] = gb
    render(OUT + '/dial_with_glass.png')
    hide(['glass'])
    render(OUT + '/dial_no_glass.png')
    hide(['glass'], False)
    meta['res'] = [RES_X, RES_Y]
    meta['pct'] = scene.render.resolution_percentage
    meta['floor_v'] = 1 - project((0, 0, -1.25))[1]
    with open(OUT + '/meta.json', 'w') as f: json.dump(meta, f, indent=1)
if mode == 'back_layers':
    ground.is_shadow_catcher = False
    ground.data.materials[0] = simple('studiofloor', (0.75, 0.75, 0.74), 0.9)
    ground.visible_camera = False
    FADER_objs = [o for o in scene.objects if o.name.startswith('fader')]
    for o in FADER_objs: o.hide_render = True
    for k in tog_objs: set_toggle(k, False)
    for k in SELS: set_sel(k, sel_angle(0))
    meta['back'] = set_border(-15.2, 15.2, -1.4, 18.7, y=YB)
    render(OUT + '/back.png')
    # toggles ON crops
    for (title, key), z in zip(TOG, TOG_Z):
        set_toggle(key, True)
        meta['tog_' + key] = set_border(bx(TOG_SX) - 0.8, bx(TOG_SX) + 0.8, z - 1.55, z + 1.55, y=YB)
        render(OUT + f'/tog_{key}_on.png')
        set_toggle(key, False)
        meta['tog_' + key + '_off'] = meta['tog_' + key]
    # selector frames
    angs = list(range(-140, 141, ARGS.get('sel_step', 20)))
    meta['sel_angles'] = angs
    for key, (sx, z, title, labels) in SELS.items():
        meta['sel_' + key] = set_border(bx(sx) - 1.9, bx(sx) + 1.9, z - 1.9, z + 1.9, y=YB)
        meta['sel_' + key + '_centre'] = list(project((bx(sx), YB, z)))
        meta['sel_' + key + '_labels'] = labels
        for a in angs:
            set_sel(key, a)
            render(OUT + f'/sel_{key}_{a}.png')
        set_sel(key, sel_angle(0))
    meta['sel_positions'] = [sel_angle(i) for i in range(SEL_POS)]
    # fader cap sprite with shadow on plate
    for o in FADER_objs: o.hide_render = False
    keep = set(o.name for o in FADER_objs) | {'bplate'}
    for o in scene.objects:
        if o.type in ('MESH', 'FONT') and o.name not in keep: o.hide_render = True
    bplate.is_shadow_catcher = True
    zc = (EQ_Z0 + EQ_Z1) / 2
    FADER.location = (bx(EQ_X0), PF + 0.02, zc)
    meta['fader'] = set_border(bx(EQ_X0) - 0.75, bx(EQ_X0) + 0.75, zc - 0.75, zc + 0.75, y=YB)
    render(OUT + '/fader.png')
    meta['eq_x'] = [project((bx(EQ_X0 + i * EQ_DX), PF, zc))[0] for i in range(7)]
    meta['eq_top'] = 1 - project((bx(EQ_X0), PF, EQ_Z1))[1]
    meta['eq_bottom'] = 1 - project((bx(EQ_X0), PF, EQ_Z0))[1]
    meta['eq_mid'] = 1 - project((bx(EQ_X0), PF, zc))[1]
    meta['res'] = [RES_X, RES_Y]; meta['pct'] = scene.render.resolution_percentage
    with open(OUT + '/meta_back.json', 'w') as f: json.dump(meta, f, indent=1)

if mode == 'front_dial':
    hide(['needle'])
    ground.is_shadow_catcher = False
    ground.data.materials[0] = simple('studiofloor', (0.75, 0.75, 0.74), 0.9)
    ground.visible_camera = False
    set_border(-15.2, 15.2, -1.4, 18.7)
    render(OUT + '/radio.png')
    set_border(-14.3, 14.3, 11.65, 14.75, y=YF + 0.2)
    render(OUT + '/dial_with_glass.png')
    hide(['glass'])
    render(OUT + '/dial_no_glass.png')
    hide(['glass'], False)

if mode == 'proj':
    def P(x, y, z):
        u, v = project((x, y, z)); return [u, 1 - v]
    out = {}
    out['knob_tune_c'] = P(KNOB_T[0], YF - 1.35, KNOB_T[1]); out['knob_tune_e'] = P(KNOB_T[0] + 2.12, YF - 1.35, KNOB_T[1])
    out['knob_vol_c'] = P(KNOB_V[0], YF - 1.05, KNOB_V[1]); out['knob_vol_e'] = P(KNOB_V[0] + 1.28, YF - 1.05, KNOB_V[1])
    out['badge'] = P(-12.5, YF, 3.86) + P(-7.8, YF, 2.82)
    out['dialwin'] = P(-14.3, YF + 1.0, 14.75) + P(14.3, YF + 1.0, 11.65)
    out['dial_label'] = P(-14.0, YF + 1.0, 14.55) + P(-10.7, YF + 1.0, 11.85)
    out['tick_band'] = [P(0, YF + 1.0, 12.75)[1], P(0, YF + 1.0, 12.38)[1]]
    out['x88'] = P(-10.0, YF + 1.0, 13)[0]; out['x108'] = P(8.0, YF + 1.0, 13)[0]
    out['front_cm'] = P(1, YF, 8)[0] - P(0, YF, 8)[0]
    # back panel (camera from back)
    cam.location = (0, CAM_D, CENTER_Z + CAM_D * math.tan(math.radians(TILT)))
    cam.rotation_euler = (math.radians(90 - TILT), 0, math.radians(180))
    out['plate'] = P(bx(-13.82), PF, 14.17) + P(bx(13.82), PF, 1.03)
    out['back_cm'] = P(bx(1), PF, 8)[0] - P(bx(0), PF, 8)[0]
    for key, (sx, z, title, labels) in SELS.items():
        out['sel_' + key + '_c'] = P(bx(sx), PF + 0.5, z)
        out['sel_' + key + '_labels'] = labels
        out['sel_' + key + '_lpos'] = []
        for i, lab in enumerate(labels):
            a = math.radians(sel_angle(i)); out['sel_' + key + '_lpos'].append(P(bx(sx + 1.6 * math.sin(a)), PF, z + 1.6 * math.cos(a)))
    out['sel_positions'] = [sel_angle(i) for i in range(SEL_POS)]
    for (title, key), z in zip(TOG, TOG_Z):
        out['tog_' + key + '_hit'] = P(bx(TOG_SX - 3.6), PF, z + 1.1) + P(bx(TOG_SX + 1.4), PF, z - 1.1)
    out['eq_x'] = [P(bx(EQ_X0 + i * EQ_DX), PF, 6)[0] for i in range(7)]
    out['eq_top'] = P(bx(EQ_X0), PF, EQ_Z1)[1]; out['eq_bottom'] = P(bx(EQ_X0), PF, EQ_Z0)[1]
    with open(OUT + '/proj.json', 'w') as f: json.dump(out, f, indent=1)

if mode == 'back_preview':
    scene.render.use_border = False
    scene.render.film_transparent = ARGS.get('transparent', False)
    for k, v in ARGS.get('toggles', {}).items(): set_toggle(k, v)
    for k, v in ARGS.get('sels', {}).items(): set_sel(k, v)
    if 'fader' in ARGS: FADER.location.z = ARGS['fader']
    if not scene.render.film_transparent:
        ground.is_shadow_catcher = False
        ground.data.materials[0] = simple('studio', (0.75, 0.75, 0.74), 0.9)
    if 'border' in ARGS: set_border(*ARGS['border'], y=YB)
    render(OUT + '/back_preview.png')
print('DONE')
