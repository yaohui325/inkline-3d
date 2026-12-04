"""Blender 端：把烘焙好的场景包渲成「四样数据 + 一层光」，每帧存一个 npz。

用法（由 run.py 调，不手敲）：
  Blender -b -noaudio --factory-startup -P bl_render.py -- <bake_dir> <out_dir> <帧列表如 0,5,12 或 0-47> [--res 1920x1080] [--cpu] [--spp 1]

场景包（bake_dir）
  meta.json   {res:[W,H], fps, frames:F, objects:[{name, mesh, id, glow:bool, shadow:bool, dyn:bool}], lights:[{name,type}]}
  static.npz  每个网格两个数组：<mesh>__v (N,3) / <mesh>__f (M,3)，外加 <mesh>__smooth (标量)
  frames.npz  xf (F,N,4,4) 物体世界矩阵 / vis (F,N) 是否可见 / col (F,N,4) 发光物的颜色和强度
              cam (F,4,4) 相机矩阵 / lens (F,) 焦距毫米
              light_dir (F,L,3) 太阳光射来的方向（从物体指向光源）/ light_pos (F,L,3) 点光位置 / light_e (F,L) 强度
              dyn__<name> (F,V,3) 逐帧变形网格（布料、头发）的世界坐标顶点

每帧输出 out_dir/p_<帧号4位>.npz
  id (H,W) uint8      像素属于哪个物体（0 = 背景）
  n  (H,W,3) int8     表面朝向，相机空间（x 右 y 上 z 朝镜头），乘了 127
  z  (H,W) float32    离镜头多远（米，背景 = 1e4）
  light (H,W) float16 受了多少光（0 到 1 上下，白色漫反射面正对主光约为 1）
  emit (H,W,3) float16 发光物单独一层（线性光，没被遮挡的部分）
"""
import bpy, sys, os, json, time
import numpy as np
import OpenImageIO as oiio
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index('--') + 1:]
bake_dir, out_dir, frames_spec = argv[0], argv[1], argv[2]
opt = argv[3:]
use_cpu = '--cpu' in opt
spp = int(opt[opt.index('--spp') + 1]) if '--spp' in opt else 1
meta = json.load(open(os.path.join(bake_dir, 'meta.json')))
W, H = meta['res']
if '--res' in opt:
    W, H = [int(x) for x in opt[opt.index('--res') + 1].split('x')]
if '-' in frames_spec and ',' not in frames_spec:
    a, b = frames_spec.split('-')
    frames = list(range(int(a), int(b) + 1))
else:
    frames = [int(x) for x in frames_spec.split(',') if x != '']
os.makedirs(out_dir, exist_ok=True)

static = np.load(os.path.join(bake_dir, 'static.npz'))
fr = np.load(os.path.join(bake_dir, 'frames.npz'))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.resolution_percentage = 100
scene.render.use_persistent_data = True
try:
    scene.render.image_settings.media_type = 'MULTI_LAYER_IMAGE'   # Blender 5 起多层 EXR 归在这个类别下
except Exception:
    pass
scene.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'
scene.render.image_settings.color_depth = '32'
scene.render.image_settings.exr_codec = 'ZIP'
cy = scene.cycles
cy.samples = spp
cy.use_adaptive_sampling = False
cy.use_denoising = False
cy.max_bounces = 0
cy.diffuse_bounces = cy.glossy_bounces = cy.transmission_bounces = cy.volume_bounces = 0
cy.pixel_filter_type = 'BOX'
cy.filter_width = 1.0
if not use_cpu:
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == 'METAL')
        cy.device = 'GPU'
    except Exception as e:
        print('GPU_UNAVAILABLE', e)
        cy.device = 'CPU'
else:
    cy.device = 'CPU'
print('DEVICE', cy.device, 'SPP', spp, 'RES', W, H)

vl = bpy.context.view_layer
vl.use_pass_z = True
vl.use_pass_normal = True
vl.use_pass_object_index = True
vl.use_pass_diffuse_direct = True
vl.use_pass_emit = True

world = bpy.data.worlds.new('w')
world.use_nodes = True
world.node_tree.nodes['Background'].inputs[1].default_value = 0.0
scene.world = world

# 两种材质：白色漫反射（进上墨）/ 自发光（进光层，不进上墨）
mat_ink = bpy.data.materials.new('ink')
mat_ink.use_nodes = True
nt = mat_ink.node_tree
nt.nodes.clear()
o = nt.nodes.new('ShaderNodeOutputMaterial')
d = nt.nodes.new('ShaderNodeBsdfDiffuse')
d.inputs['Color'].default_value = (1, 1, 1, 1)
nt.links.new(d.outputs[0], o.inputs[0])

mat_glow = bpy.data.materials.new('glow')
mat_glow.use_nodes = True
nt = mat_glow.node_tree
nt.nodes.clear()
o = nt.nodes.new('ShaderNodeOutputMaterial')
e = nt.nodes.new('ShaderNodeEmission')
oi = nt.nodes.new('ShaderNodeObjectInfo')
nt.links.new(oi.outputs['Color'], e.inputs['Color'])
nt.links.new(oi.outputs['Alpha'], e.inputs['Strength'])
nt.links.new(e.outputs[0], o.inputs[0])
try:
    mat_glow.cycles.emission_sampling = 'NONE'   # 发光物不当光源抽样：受光那层只含太阳光和点光，不带颗粒
except Exception as ex:
    print('EMISSION_SAMPLING_UNSUPPORTED', ex)

meshes = {}
def get_mesh(key):
    if key in meshes:
        return meshes[key]
    v = static[key + '__v']
    f = static[key + '__f']
    me = bpy.data.meshes.new(key)
    me.vertices.add(len(v))
    me.vertices.foreach_set('co', v.astype(np.float32).ravel())
    me.loops.add(len(f) * 3)
    me.loops.foreach_set('vertex_index', f.astype(np.int32).ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set('loop_start', np.arange(0, len(f) * 3, 3, dtype=np.int32))
    me.polygons.foreach_set('loop_total', np.full(len(f), 3, dtype=np.int32))
    me.update()
    me.validate()
    sm = bool(static[key + '__smooth']) if (key + '__smooth') in static else True
    me.polygons.foreach_set('use_smooth', np.full(len(me.polygons), sm, dtype=bool))
    me.update()
    meshes[key] = me
    return me

objs = []
for i, od in enumerate(meta['objects']):
    me = get_mesh(od['mesh'])
    if od.get('dyn'):
        me = me.copy()          # 变形网格各用各的
    ob = bpy.data.objects.new(od['name'], me)
    scene.collection.objects.link(ob)
    ob.pass_index = int(od['id'])
    if od.get('glow'):
        ob.data.materials.append(mat_glow)
        ob.visible_shadow = False
    else:
        ob.data.materials.append(mat_ink)
        ob.visible_shadow = bool(od.get('shadow', True))
    objs.append(ob)

lights = []
for ld in meta.get('lights', []):
    L = bpy.data.lights.new(ld['name'], 'SUN' if ld['type'] == 'sun' else 'POINT')
    if ld['type'] == 'sun':
        L.angle = 0.0
    else:
        L.shadow_soft_size = 0.0
    lo = bpy.data.objects.new(ld['name'], L)
    scene.collection.objects.link(lo)
    lights.append((ld, L, lo))

camd = bpy.data.cameras.new('cam')
camd.sensor_width = 36.0
camd.clip_start, camd.clip_end = 0.05, 2000.0
cam = bpy.data.objects.new('cam', camd)
scene.collection.objects.link(cam)
scene.camera = cam

def read_exr(path):
    # Blender 5 把每样数据存成 EXR 里单独的一个分部（subimage），逐个读出来按通道名建索引
    inp = oiio.ImageInput.open(path)
    chans, names, i = {}, [], 0
    while inp.seek_subimage(i, 0):
        spec = inp.spec()
        px = np.asarray(inp.read_image(i, 0, 0, spec.nchannels, 'float')).reshape(spec.height, spec.width, spec.nchannels)
        for k, nme in enumerate(spec.channelnames):
            chans[nme] = px[:, :, k]
            names.append(nme)
        i += 1
    inp.close()
    def ch(*suffixes):
        out = []
        for s in suffixes:
            m = [nme for nme in names if nme.endswith(s)]
            if not m:
                raise KeyError(s + ' not in ' + ','.join(names))
            out.append(chans[m[0]])
        return np.stack(out, axis=2)
    return ch, names

tmp = os.path.join(out_dir, '_tmp.exr')
scene.render.filepath = tmp
PI = float(np.pi)
t_all = time.time()
for fi in frames:
    t0 = time.time()
    xf, vis, col = fr['xf'][fi], fr['vis'][fi], fr['col'][fi]
    for k, ob in enumerate(objs):
        v = bool(vis[k])
        ob.hide_render = not v
        if not v:
            continue
        od = meta['objects'][k]
        if od.get('dyn'):
            arr = fr['dyn__' + od['name']][fi].astype(np.float32)
            ob.data.vertices.foreach_set('co', arr.ravel())
            ob.data.update()
            ob.matrix_world = Matrix.Identity(4)
        else:
            ob.matrix_world = Matrix(xf[k].tolist())
        if od.get('glow'):
            ob.color = [float(c) for c in col[k]]
    for li, (ld, L, lo) in enumerate(lights):
        en = float(fr['light_e'][fi, li])
        if ld['type'] == 'sun':
            L.energy = en * PI           # 乘 pi：白色漫反射面正对太阳时 DiffDir = en
            dvec = Vector(fr['light_dir'][fi, li].tolist()).normalized()
            lo.rotation_mode = 'QUATERNION'
            lo.rotation_quaternion = dvec.to_track_quat('Z', 'Y')
        else:
            L.energy = en * 4 * PI * PI  # 点光：距离 1 米处正对时 DiffDir = en
            lo.location = fr['light_pos'][fi, li].tolist()
    cam.matrix_world = Matrix(fr['cam'][fi].tolist())
    camd.lens = float(fr['lens'][fi])
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)
    ch, names = read_exr(tmp)
    idv = np.rint(ch('Object Index.X')[:, :, 0]).clip(0, 255).astype(np.uint8)
    z = ch('Depth.Z')[:, :, 0].astype(np.float32)
    z = np.where((z > 9e3) | ~np.isfinite(z), 1e4, z).astype(np.float32)
    nw = ch('Normal.X', 'Normal.Y', 'Normal.Z').astype(np.float64)
    Rc = np.array(fr['cam'][fi])[:3, :3]
    nc = nw @ Rc                      # 世界法线 → 相机空间
    n8 = np.clip(np.rint(nc * 127), -127, 127).astype(np.int8)
    dd = ch('Diffuse Direct.R', 'Diffuse Direct.G', 'Diffuse Direct.B')
    light = dd.max(axis=2).astype(np.float16)
    emit = ch('Emission.R', 'Emission.G', 'Emission.B').astype(np.float16)
    np.savez_compressed(os.path.join(out_dir, 'p_%04d.npz' % fi), id=idv, n=n8, z=z, light=light, emit=emit)
    print('FRAME', fi, 'sec=%.2f' % (time.time() - t0))
    sys.stdout.flush()
try:
    os.remove(tmp)
except OSError:
    pass
print('DONE', len(frames), 'frames in %.1fs' % (time.time() - t_all))
