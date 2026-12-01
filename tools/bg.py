"""Oldy backdrops: photoreal scenes rendered with exactly the radio camera (radio itself not present).
Surface the radio stands on is always at z = -1.25 (feet bottom)."""
import bpy, bmesh, math, os, json, random
from mathutils import Vector

ARGS = json.loads(os.environ.get('BG_ARGS', '{}'))
OUT = ARGS.get('out', '/home/claude/work/bgout'); os.makedirs(OUT, exist_ok=True)
HDR = '/home/claude/work/hdr/'
RES_X, RES_Y = 2800, 1284
FOCAL, CAM_D, TILT, CENTER_Z = 100.0, 142.5, 2.0, 8.6
FLOOR = -1.25
scene_name = ARGS.get('scene', 'studio')

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene; C = bpy.context
random.seed(7)

def link(ob): scene.collection.objects.link(ob); return ob
def mesh_from_bm(name, bm):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); return link(bpy.data.objects.new(name, me))
def box(name, x0, x1, y0, y1, z0, z1, mat=None, bevel=0.0, seg=3):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 + (v.co.x + .5) * (x1 - x0); v.co.y = y0 + (v.co.y + .5) * (y1 - y0); v.co.z = z0 + (v.co.z + .5) * (z1 - z0)
    ob = mesh_from_bm(name, bm)
    if bevel: m = ob.modifiers.new('b', 'BEVEL'); m.width = bevel; m.segments = seg
    if mat: ob.data.materials.append(mat)
    for p in ob.data.polygons: p.use_smooth = True
    return ob
def plane(name, x0, x1, y0, y1, z, mat=None, sub=0):
    ob = box(name, x0, x1, y0, y1, z - 0.01, z, mat)
    return ob
def mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    return m, nt.nodes, nt.links, nt.nodes['Principled BSDF']
def setin(b, k, v):
    if k in b.inputs: b.inputs[k].default_value = v

def ramp(N, L, src, stops):
    r = N.new('ShaderNodeValToRGB'); L.new(src, r.inputs['Fac'])
    cr = r.color_ramp
    while len(cr.elements) < len(stops): cr.elements.new(0.5)
    for e, (p, c) in zip(cr.elements, stops): e.position = p; e.color = (*c, 1)
    return r

def wood(name, c1, c2, rough=0.45, plank_axis='X', scale=1.0, paint=None, worn=0.0):
    m, N, L, b = mat(name)
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping')
    # stretch grain along plank axis
    mp.inputs['Scale'].default_value = (0.02 * scale, 0.35 * scale, 0.35 * scale) if plank_axis == 'X' else (0.35 * scale, 0.02 * scale, 0.35 * scale)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 2.0; nz.inputs['Detail'].default_value = 10; nz.inputs['Distortion'].default_value = 0.0
    L.new(mp.outputs['Vector'], nz.inputs['Vector'])
    wv = N.new('ShaderNodeTexWave'); wv.wave_type = 'RINGS'; wv.inputs['Scale'].default_value = 2.5
    wv.inputs['Distortion'].default_value = 6.0; wv.inputs['Detail'].default_value = 4
    L.new(mp.outputs['Vector'], wv.inputs['Vector'])
    mx = N.new('ShaderNodeMath'); mx.operation = 'MULTIPLY_ADD'; L.new(nz.outputs['Fac'], mx.inputs[0]); mx.inputs[1].default_value = 0.6; L.new(wv.outputs['Fac'], mx.inputs[2])
    mr = N.new('ShaderNodeMath'); mr.operation = 'MULTIPLY'; mr.inputs[1].default_value = 0.6; L.new(mx.outputs[0], mr.inputs[0])
    cr = ramp(N, L, mr.outputs[0], [(0.15, c1), (0.75, c2)])
    fine = N.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = 40; fine.inputs['Detail'].default_value = 8
    mp2 = N.new('ShaderNodeMapping'); mp2.inputs['Scale'].default_value = (0.08, 2.0, 2.0) if plank_axis == 'X' else (2.0, 0.08, 2.0)
    L.new(tc.outputs['Object'], mp2.inputs['Vector']); L.new(mp2.outputs['Vector'], fine.inputs['Vector'])
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.35; bump.inputs['Distance'].default_value = 0.05
    L.new(fine.outputs['Fac'], bump.inputs['Height']); L.new(bump.outputs['Normal'], b.inputs['Normal'])
    col = cr.outputs['Color']
    if paint:
        # weathered paint: mask by noise
        pn = N.new('ShaderNodeTexNoise'); pn.inputs['Scale'].default_value = 0.08; pn.inputs['Detail'].default_value = 14; pn.inputs['Roughness'].default_value = 0.7
        L.new(tc.outputs['Object'], pn.inputs['Vector'])
        pr = ramp(N, L, pn.outputs['Fac'], [(0.5 - worn * 0.2, (1, 1, 1)), (0.56 - worn * 0.2, (0, 0, 0))])
        mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'
        L.new(pr.outputs['Color'], mix.inputs['Factor']); L.new(cr.outputs['Color'], mix.inputs['A']); mix.inputs['B'].default_value = (*paint, 1)
        col = mix.outputs['Result']
    L.new(col, b.inputs['Base Color'])
    rr = N.new('ShaderNodeMapRange'); L.new(fine.outputs['Fac'], rr.inputs['Value']); rr.inputs['To Min'].default_value = rough * 0.8; rr.inputs['To Max'].default_value = rough * 1.2
    L.new(rr.outputs['Result'], b.inputs['Roughness'])
    setin(b, 'Coat Weight', 0.0 if paint else 0.25); setin(b, 'Coat Roughness', 0.2)
    return m

def noisy(name, c1, c2, scale=0.05, rough=0.8, bump=0.4, bscale=2.0, detail=12):
    m, N, L, b = mat(name)
    tc = N.new('ShaderNodeTexCoord')
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = detail
    L.new(tc.outputs['Object'], nz.inputs['Vector'])
    cr = ramp(N, L, nz.outputs['Fac'], [(0.3, c1), (0.7, c2)])
    L.new(cr.outputs['Color'], b.inputs['Base Color']); setin(b, 'Roughness', rough)
    fn = N.new('ShaderNodeTexNoise'); fn.inputs['Scale'].default_value = bscale; fn.inputs['Detail'].default_value = 10
    L.new(tc.outputs['Object'], fn.inputs['Vector'])
    vb = N.new('ShaderNodeBump'); vb.inputs['Strength'].default_value = bump; vb.inputs['Distance'].default_value = 0.2
    L.new(fn.outputs['Fac'], vb.inputs['Height']); L.new(vb.outputs['Normal'], b.inputs['Normal'])
    return m

def emit(name, color, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes):
        if n.type == 'BSDF_PRINCIPLED': nt.nodes.remove(n)
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value = (*color, 1); e.inputs['Strength'].default_value = strength
    nt.links.new(e.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    return m

# ---------------- world helpers
world = bpy.data.worlds.new('w'); scene.world = world; world.use_nodes = True
WN = world.node_tree.nodes; WL = world.node_tree.links
def world_hdri(fn, rot=0.0, strength=1.0):
    env = WN.new('ShaderNodeTexEnvironment'); env.image = bpy.data.images.load(HDR + fn); env.interpolation = 'Cubic'
    mp = WN.new('ShaderNodeMapping'); tc = WN.new('ShaderNodeTexCoord')
    mp.inputs['Rotation'].default_value = (0, 0, math.radians(rot))
    WL.new(tc.outputs['Generated'], mp.inputs['Vector']); WL.new(mp.outputs['Vector'], env.inputs['Vector'])
    WL.new(env.outputs['Color'], WN['Background'].inputs['Color']); WN['Background'].inputs['Strength'].default_value = strength
def world_sky(elev, azim, strength=1.0):
    sk = WN.new('ShaderNodeTexSky')
    try: sk.sky_type = 'NISHITA'
    except Exception: pass
    try:
        sk.sun_elevation = math.radians(elev); sk.sun_rotation = math.radians(azim)
        sk.altitude = 30; sk.air_density = 1.0; sk.aerosol_density = 1.0
    except Exception as e: print('sky', e)
    WL.new(sk.outputs['Color'], WN['Background'].inputs['Color']); WN['Background'].inputs['Strength'].default_value = strength
def world_color(c, s=1.0):
    WN['Background'].inputs['Color'].default_value = (*c, 1); WN['Background'].inputs['Strength'].default_value = s

def sun(elev, azim, strength, color=(1, 1, 1), angle=1.0):
    ld = bpy.data.lights.new('sun', 'SUN'); ld.energy = strength; ld.color = color; ld.angle = math.radians(angle)
    ob = link(bpy.data.objects.new('sun', ld))
    # azim measured from +Y (behind radio) clockwise seen from above
    d = Vector((math.sin(math.radians(azim)) * math.cos(math.radians(elev)), math.cos(math.radians(azim)) * math.cos(math.radians(elev)), math.sin(math.radians(elev))))
    ob.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    return ob
def area(name, loc, size, power, color=(1, 1, 1), target=(0, 0, 8)):
    ld = bpy.data.lights.new(name, 'AREA'); ld.size = size; ld.energy = power; ld.color = color
    ob = link(bpy.data.objects.new(name, ld)); ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); return ob

# ---------------- scenes
GRADE = {}
def table_planks(m, y0=-60, y1=55, x0=-260, x1=260, plank=13.0, gap=0.5, thick=3.5, axis='X'):
    # planks run along X, stacked along Y
    y = y0; i = 0
    while y < y1:
        ob = box(f'plank{i}', x0, x1, y, min(y + plank, y1), FLOOR - thick + random.uniform(-0.08, 0.0), FLOOR + random.uniform(-0.06, 0.0), m, bevel=0.35, seg=3)
        ob.rotation_euler.z = math.radians(random.uniform(-0.15, 0.15))
        y += plank + gap; i += 1

def grass_ground(z, c1=(0.05, 0.09, 0.02), c2=(0.16, 0.18, 0.05)):
    g = noisy('grass', c1, c2, scale=0.004, rough=0.9, bump=1.0, bscale=0.5)
    plane('ground', -20000, 20000, -20000, 20000, z, g)

def treeline(dist0, dist1, n, zbase, col=(0.012, 0.03, 0.008), hmin=400, hmax=1400, spread=9000):
    m = noisy('foliage', col, tuple(c * 1.6 for c in col), scale=0.01, rough=0.9, bump=0.5, bscale=0.02)
    for i in range(n):
        x = random.uniform(-spread, spread); y = random.uniform(dist0, dist1); h = random.uniform(hmin, hmax)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1, location=(x, y, zbase + h * 0.55))
        o = C.active_object; o.scale = (h * random.uniform(0.35, 0.6), h * 0.4, h * 0.5); o.data.materials.append(m)
        d = o.modifiers.new('d', 'DISPLACE'); t = bpy.data.textures.new('t', 'CLOUDS'); t.noise_scale = 0.4; d.texture = t; d.strength = 0.4

def build(name):
    g = {'exposure': 0.0}
    if name == 'studio':
        paper = noisy('paper', (0.52, 0.50, 0.47), (0.56, 0.54, 0.51), scale=0.02, rough=0.95, bump=0.05, bscale=1.0)
        # cyclorama sweep
        bm = bmesh.new(); R = 120.0; Y0 = 60.0
        prof = []
        for i in range(30): prof.append((-400 + i * (Y0 + 400) / 30, FLOOR))
        for i in range(31):
            a = math.radians(90 * i / 30)
            prof.append((Y0 + R * math.sin(a), FLOOR + R * (1 - math.cos(a))))
        prof.append((Y0 + R, 2000))
        rows = []
        for xx in (-3000, 3000):
            rows.append([bm.verts.new((xx, y, z)) for y, z in prof])
        for i in range(len(prof) - 1):
            bm.faces.new([rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]])
        ob = mesh_from_bm('cyc', bm); ob.data.materials.append(paper)
        for p in ob.data.polygons: p.use_smooth = True
        world_color((0.02, 0.02, 0.02))
        area('soft', (-160, -140, 220), 180, 3.5e6, (1, 0.97, 0.93))
        area('fill', (220, -60, 80), 160, 1.0e6, (0.95, 0.97, 1))
        area('bg', (0, 30, 260), 220, 2.4e6, (1, 0.98, 0.95), target=(0, 200, 0))
    elif name == 'morning':
        world_hdri('san_giuseppe_bridge_2k.hdr', rot=ARGS.get('rot', 0), strength=1.0)
        wm = wood('oldwood', (0.20, 0.15, 0.10), (0.42, 0.33, 0.24), 0.6, paint=(0.82, 0.82, 0.78), worn=0.5)
        table_planks(wm, y0=-60, y1=50)
        sun(30, 210, 3.5, (1.0, 0.95, 0.86), 1.5)
    elif name == 'sunset':
        world_hdri('venice_sunset_1k.hdr', rot=ARGS.get('rot', -97), strength=1.0)
        stone = noisy('stone', (0.42, 0.38, 0.33), (0.58, 0.54, 0.47), scale=0.06, rough=0.85, bump=0.6, bscale=0.6)
        box('ledge', -400, 400, -60, 38, FLOOR - 30, FLOOR, stone, bevel=1.2, seg=4)
        sun(4, 145, 3.0, (1.0, 0.62, 0.35), 1.0)
    elif name == 'night':
        world_hdri('moonless_golf_1k.hdr', rot=ARGS.get('rot', -7), strength=1.6)
        wm = wood('teak', (0.025, 0.012, 0.006), (0.09, 0.045, 0.02), 0.3, plank_axis='X')
        table_planks(wm, plank=11.0, gap=0.35)
        grass_ground(-76, (0.004, 0.006, 0.003), (0.01, 0.014, 0.006))
        bulb = emit('bulb', (1.0, 0.55, 0.22), 25.0)
        # string lights in a few catenaries behind
        for row, (yy, ang, sag, n) in enumerate([(380, 3.6, 1.6, 16), (700, 2.4, 1.0, 20), (1100, 1.6, 0.6, 22)]):
            for i in range(n):
                t = i / (n - 1); x = -(yy + 142) * 0.45 + (yy + 142) * 0.9 * t
                z = 13.6 + (yy + 142) * math.tan(math.radians(ang - sag * 4 * t * (1 - t)))
                bpy.ops.mesh.primitive_uv_sphere_add(radius=0.9 + row * 0.5, location=(x + random.uniform(-6, 6), yy, z), segments=12, ring_count=8)
                C.active_object.data.materials.append(bulb)
        area('lantern', (140, -40, 60), 40, 1.5e6, (1.0, 0.68, 0.38))
        area('moon', (-200, 100, 400), 200, 4e5, (0.6, 0.7, 1.0))
        g['exposure'] = 0.0
    elif name == 'bushveld':
        world_hdri('spruit_sunrise_1k.hdr', rot=ARGS.get('rot', -112), strength=1.0)
        wm = wood('crate', (0.16, 0.12, 0.08), (0.36, 0.29, 0.21), 0.75)
        table_planks(wm, y0=-60, y1=42, plank=16, gap=1.2)
        sun(6, 150, 3.5, (1.0, 0.78, 0.55), 1.0)
    elif name == 'beach':
        world_sky(28, 200, ARGS.get('skys', 0.12))
        sand = noisy('sand', (0.62, 0.50, 0.34), (0.78, 0.66, 0.48), scale=0.03, rough=0.95, bump=0.9, bscale=0.9, detail=14)
        bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, FLOOR - 0.6))
        sp = C.active_object; sp.scale = (8000, 2400, 1); sp.location.y = -200 + 1200
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        sp.data.materials.append(sand)
        # wet sand band and ocean
        wet = noisy('wetsand', (0.30, 0.26, 0.20), (0.38, 0.33, 0.26), scale=0.01, rough=0.15, bump=0.1, bscale=0.2)
        plane('wet', -40000, 40000, 2200, 2600, -40, wet)
        bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -38))
        oc = C.active_object; oc.scale = (60000, 60000, 1)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        oc.location = (0, 2400 + 30000, -38)
        m, N, L, b = mat('water')
        setin(b, 'Base Color', (0.01, 0.06, 0.08, 1)); setin(b, 'Roughness', 0.06); setin(b, 'IOR', 1.33)
        tcw = N.new('ShaderNodeTexCoord'); wv = N.new('ShaderNodeTexNoise'); wv.inputs['Scale'].default_value = 0.01; wv.inputs['Detail'].default_value = 8
        L.new(tcw.outputs['Object'], wv.inputs['Vector'])
        bw = N.new('ShaderNodeBump'); bw.inputs['Strength'].default_value = 0.6; L.new(wv.outputs['Fac'], bw.inputs['Height']); L.new(bw.outputs['Normal'], b.inputs['Normal'])
        oc.data.materials.append(m)
        sun(28, 200, 4.0, (1.0, 0.96, 0.9), 0.8)
        g['exposure'] = 0.0
    elif name == 'lounge':
        world_color((0.01, 0.01, 0.012))
        wm = wood('sideboard', (0.10, 0.04, 0.015), (0.32, 0.15, 0.06), 0.3)
        box('sideboard', -260, 260, -55, 70, FLOOR - 4, FLOOR, wm, bevel=0.5)
        # wallpaper: 60s geometric
        m, N, L, b = mat('wallpaper')
        tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (0.09, 0.09, 0.09)
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        sep = N.new('ShaderNodeSeparateXYZ'); L.new(mp.outputs['Vector'], sep.inputs['Vector'])
        comb = N.new('ShaderNodeCombineXYZ'); L.new(sep.outputs['X'], comb.inputs['X']); L.new(sep.outputs['Z'], comb.inputs['Y'])
        vor = N.new('ShaderNodeTexVoronoi'); vor.inputs['Scale'].default_value = 1.0; vor.voronoi_dimensions = '2D'
        try: vor.inputs['Randomness'].default_value = 0.0
        except Exception: pass
        L.new(comb.outputs['Vector'], vor.inputs['Vector'])
        cr = ramp(N, L, vor.outputs['Distance'], [(0.30, (0.36, 0.24, 0.06)), (0.34, (0.62, 0.55, 0.38)), (0.48, (0.62, 0.55, 0.38)), (0.52, (0.20, 0.22, 0.12))])
        L.new(cr.outputs['Color'], b.inputs['Base Color']); setin(b, 'Roughness', 0.8)
        box('wall', -600, 600, 115, 125, -200, 500, m)
        # lamp (right) and plant (left), both out of focus
        shade = emit('shade', (1.0, 0.75, 0.45), 6.0)
        bpy.ops.mesh.primitive_cone_add(radius1=16, radius2=11, depth=18, location=(36, 85, 22), vertices=64)
        C.active_object.data.materials.append(shade)
        brass = bpy.data.materials.new('brass'); brass.use_nodes = True
        bb = brass.node_tree.nodes['Principled BSDF']; bb.inputs['Base Color'].default_value = (0.8, 0.55, 0.25, 1); bb.inputs['Metallic'].default_value = 1; bb.inputs['Roughness'].default_value = 0.25
        bpy.ops.mesh.primitive_cylinder_add(radius=0.8, depth=22, location=(36, 85, 4)); C.active_object.data.materials.append(brass)
        leaf = noisy('leaf', (0.02, 0.07, 0.02), (0.06, 0.16, 0.05), scale=0.5, rough=0.5, bump=0.3, bscale=1)
        for i in range(26):
            a = random.uniform(0, 2 * math.pi); r = random.uniform(0, 14)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(-38 + r * math.cos(a), 85 + r * math.sin(a) * 0.5, 8 + random.uniform(0, 36)))
            o = C.active_object; o.scale = (random.uniform(6, 10), 1.2, random.uniform(2.5, 4)); o.rotation_euler = (random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1))
            o.data.materials.append(leaf)
        pot = noisy('pot', (0.55, 0.30, 0.18), (0.62, 0.36, 0.22), scale=1, rough=0.6, bump=0.1, bscale=1)
        bpy.ops.mesh.primitive_cylinder_add(radius=10, depth=16, location=(-38, 85, 6.75)); C.active_object.data.materials.append(pot)
        area('window', (-260, -60, 120), 160, 2.2e6, (0.85, 0.92, 1.0))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=4, location=(36, 85, 22)); lb = C.active_object
        lb.data.materials.append(emit('bulb2', (1, 0.7, 0.4), 30))
        pl = bpy.data.lights.new('lamp', 'POINT'); pl.energy = 6e5; pl.color = (1.0, 0.72, 0.42); pl.shadow_soft_size = 8
        po = link(bpy.data.objects.new('lamp', pl)); po.location = (36, 85, 22)
        g['exposure'] = 0.3
    return g

grade = build(scene_name)

# ---------------- camera with DOF
cam_d = bpy.data.cameras.new('cam'); cam_d.lens = FOCAL; cam_d.sensor_fit = 'HORIZONTAL'; cam_d.sensor_width = 36
cam = link(bpy.data.objects.new('cam', cam_d))
cam.location = (0, -CAM_D, CENTER_Z + CAM_D * math.tan(math.radians(TILT)))
cam.rotation_euler = (math.radians(90 - TILT), 0, 0)
cam_d.clip_start = 1; cam_d.clip_end = 1e6
cam_d.dof.use_dof = True; cam_d.dof.focus_distance = CAM_D - 4.5; cam_d.dof.aperture_fstop = ARGS.get('fstop', 2.8) * 0.01  # scene is in cm
cam_d.dof.aperture_blades = 7
scene.camera = cam
scene.render.engine = 'CYCLES'; cy = scene.cycles; cy.device = 'CPU'
cy.samples = ARGS.get('samples', 128); cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02
cy.use_denoising = True
scene.render.resolution_x = RES_X; scene.render.resolution_y = RES_Y; scene.render.resolution_percentage = ARGS.get('pct', 100)
scene.render.film_transparent = False
scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'AgX - Punchy'
scene.view_settings.exposure = grade.get('exposure', 0.0) + ARGS.get('exposure', 0.0)
scene.render.image_settings.file_format = 'JPEG'; scene.render.image_settings.quality = 93
scene.render.filepath = OUT + f'/bg_{scene_name}.jpg'
bpy.ops.render.render(write_still=True)
print('DONE', scene_name)
