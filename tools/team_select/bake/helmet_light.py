"""helmet_light.py -- FOLDER (Blender 5.2, Cycles with OptiX): brightness of a white part and what a black part still shows, for every view of views.json. The bars have lights of their own."""
import bpy,json,math,os,sys,time,numpy as np
from mathutils import Matrix
O=os.path.join(sys.argv[sys.argv.index("--")+1],""); bpy.ops.wm.open_mainfile(filepath=O+"head.blend"); scene=bpy.context.scene; V=json.load(open(O+"views.json"))
for o in list(scene.objects):
    if o.type=="LIGHT": bpy.data.objects.remove(o)
pr=bpy.context.preferences.addons["cycles"].preferences; pr.compute_device_type="OPTIX"; pr.get_devices()
for x in pr.devices: x.use=x.type=="OPTIX"
scene.render.engine="CYCLES"; c=scene.cycles; c.device="GPU"; c.use_adaptive_sampling=False; c.use_denoising=False; c.pixel_filter_type="BOX"; c.filter_width=.01; c.max_bounces=3; c.diffuse_bounces=1; c.glossy_bounces=1; c.sample_clamp_indirect=4; c.caustics_reflective=c.caustics_refractive=False
r=scene.render; r.resolution_x=r.resolution_y=2048; r.resolution_percentage=100; r.film_transparent=True; r.image_settings.file_format="OPEN_EXR"; r.image_settings.color_depth="32"; r.image_settings.exr_codec="NONE"; r.use_persistent_data=True; scene.view_settings.view_transform="Standard"; r.threads_mode="FIXED"; r.threads=2
LIGHT={"ambient":1.0,"world_bottom":[.05]*3,"world_top":[1.]*3,"horizon":[-1.,1.],"sun":2.,"sun_cam":[20,-25],"rim":0.,"rim_cam":[30,150],"helmet_roughness":.3,"helmet_specular":.5,"helmet_coat":1.,"helmet_coat_roughness":.03,"facemask_metallic":.3,"facemask_roughness":.35,"soft":4.}
M={}
for m in bpy.data.materials:
    if "part" not in m: continue
    m.use_nodes=True; t=m.node_tree; t.nodes.clear(); b=t.nodes.new("ShaderNodeBsdfPrincipled"); u=t.nodes.new("ShaderNodeOutputMaterial"); t.links.new(b.outputs[0],u.inputs[0]); M[m["part"]]=b
w=bpy.data.worlds.new("w2"); scene.world=w; w.use_nodes=True; N,L=w.node_tree.nodes,w.node_tree.links; bg=N["Background"] if "Background" in N else N.new("ShaderNodeBackground")
co=N.new("ShaderNodeTexCoord"); se=N.new("ShaderNodeSeparateXYZ"); mr=N.new("ShaderNodeMapRange"); mx=N.new("ShaderNodeMix"); mx.data_type="RGBA"
L.new(co.outputs["Generated"],se.inputs[0]); L.new(se.outputs["Z"],mr.inputs["Value"]); L.new(mr.outputs["Result"],mx.inputs[0]); L.new(mx.outputs[2],bg.inputs[0])
S={k:bpy.data.objects.new(k,bpy.data.lights.new(k,"SUN")) for k in ("sun","rim")}
for o in S.values(): scene.collection.objects.link(o)
def look(light,rot,white):
    q=dict(LIGHT,**light); bg.inputs[1].default_value=q["ambient"]; mx.inputs[6].default_value=(*q["world_bottom"],1); mx.inputs[7].default_value=(*q["world_top"],1); mr.inputs["From Min"].default_value,mr.inputs["From Max"].default_value=q["horizon"]
    for k,o in S.items(): o.data.energy=q[k]; o.data.angle=math.radians(q["soft"]); x,y=q[k+"_cam"]; o.rotation_euler=(rot@Matrix.Rotation(math.radians(x),4,"X")@Matrix.Rotation(math.radians(y),4,"Y")).to_euler()
    for n,b in M.items():
        bar=n.startswith("FACEMASK"); I=b.inputs; I["Base Color"].default_value=(*((1.,)*3 if white else (0.,)*3),1); I["Metallic"].default_value=q["facemask_metallic"] if bar else 0.
        I["Roughness"].default_value=q["facemask_roughness"] if bar else q["helmet_roughness"]; I["Specular IOR Level"].default_value=.5 if bar else q["helmet_specular"]; I["Coat Weight"].default_value=0. if bar else q["helmet_coat"]; I["Coat Roughness"].default_value=q["helmet_coat_roughness"]
def shot():
    r.filepath=O+"l.exr"; bpy.ops.render.render(write_still=True); i=bpy.data.images.load(O+"l.exr",check_existing=False); i.colorspace_settings.name="Non-Color"; a=np.empty(2048*2048*4,np.float32); i.pixels.foreach_get(a); bpy.data.images.remove(i); return a.reshape(2048,2048,4)[::-1][...,:3].copy()
ids=json.load(open(O+"helm_parts.json"))["FACEMASK12"]
for v in V:
    cam=scene.camera; cam.matrix_world=Matrix(v["cam"]); cam.data.angle=v["angle"]; cam.data.shift_x,cam.data.shift_y=v["shift"]; rot=Matrix(v["rot"]); c.samples=v["spp"]; out=[]
    for light in [{}]+([v["bars_light"]] if v["bars_light"] else []):
        for white in (1,0): look(dict(v["light"],**light),rot,white); out.append(shot())
    l,g=out[0]-out[1],out[1]
    if len(out)>2: m=np.round(np.load(O+v["name"]+".uv.npy",mmap_mode="r")[...,2])==ids; l[m]=(out[2]-out[3])[m]; g[m]=out[3][m]
    np.save(O+v["name"]+".light.npy",l.clip(0)); np.save(O+v["name"]+".gloss.npy",g); print("LIT",time.strftime("%T"),v["name"],flush=True)
