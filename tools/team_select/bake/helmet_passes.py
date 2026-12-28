"""helmet_passes.py (Blender 4.0): the two views of the large helmets, turned to the front since 12/25.
blender -b --factory-startup -P helmet_passes.py -- JOB.json   (JOB from helmet_job.py; then helmet_light.py, then helmet_tables.py)
Writes NAME.uv.npy (u, v, number of the part in front), head.blend with only what is seen, views.json with the cameras.
Four upright bars of the cage are flat ribbons in the game's model: they get round tubes along the same line."""
import sys, json, os, tempfile
import numpy as np
J=json.load(open(sys.argv[sys.argv.index("--")+1])); BK=J["bake"]; items=J["items"]; J["items"]=[]
t=tempfile.NamedTemporaryFile("w",suffix=".json",delete=False); json.dump(J,t); t.close(); sys.argv[sys.argv.index("--")+1]=t.name
exec(compile(open(BK["script"]).read(),BK["script"],"exec")); os.unlink(t.name)
names=sorted({p["name"] for p in parts.values()}); NO={n:i+1 for i,n in enumerate(names)}; json.dump(NO,open(os.path.join(BK["out"],BK["tag"]+"_parts.json"),"w"),indent=0)
scene.render.filter_size=.01; scene.render.image_settings.file_format="OPEN_EXR"; scene.render.image_settings.color_depth="32"; scene.render.image_settings.exr_codec="NONE"
for p in parts.values():
    nt=p["mat"].node_tree; N,L=nt.nodes,nt.links; uv=N.new("ShaderNodeUVMap"); sep_=N.new("ShaderNodeSeparateXYZ"); com=N.new("ShaderNodeCombineXYZ"); com.inputs[2].default_value=NO[p["name"]]
    L.new((p["map"].outputs["Vector"] if p["map"] else uv.outputs["UV"]),sep_.inputs[0]); L.new(sep_.outputs[0],com.inputs[0]); L.new(sep_.outputs[1],com.inputs[1]); em=N.new("ShaderNodeEmission"); L.new(com.outputs[0],em.inputs[0]); p["uvem"]=em
    p["real"]=p["mixe"].inputs[2].links[0].from_socket
OLD={s:{k:q[k] for k in ("yaw","pitch","roll","dist","fov","target","shift_x","shift_y")} for s,q in json.load(open(os.path.join(os.path.dirname(BK["out"]),"old_view.json"))).items()}
def shot(item,view,kind,out):
    w,h=view["size"]; v=dict(view,size=[2*w,2*h],samples=1)
    for p in parts.values():
        b,L=p["bsdf"],p["links"]; p["mat"].blend_method="CLIP"
        for s in ("Base Color","Alpha"):
            for l in list(b.inputs[s].links): L.remove(l)
        b.inputs["Alpha"].default_value=1.; c=(1.,)*3 if kind=="light" else (0.,)*3
        if kind=="light" and (p["name"].startswith(("UNIF_jersey","UNIF_sleeve","NECKROLL"))): p["dark"].inputs[6].default_value=(1,1,1,1); L.new(p["dark"].outputs[2],b.inputs["Base Color"])
        else: b.inputs["Base Color"].default_value=(*c,1)
        L.new(p["uvem"].outputs[0] if kind=="uv" else p["real"],p["mixe"].inputs[2])
    render(item,v,out,flat=kind=="uv"); im=bpy.data.images.load(out); im.colorspace_settings.name="Non-Color"; W,H=im.size; a=np.empty(W*H*4,np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im); os.unlink(out)
    return a.reshape(H,W,4)[::-1]
# bars: grown along their normals (own mesh, so nothing else moves); frame: the turned helmet stands as high and on the same line as on 12/24
import time
from bpy_extras.object_utils import world_to_camera_view
def points(vis):
    dg=bpy.context.evaluated_depsgraph_get(); out=[]
    for key,o in objs:
        me=o.evaluated_get(dg).to_mesh(); use=set()
        for f in me.polygons:
            m=o.material_slots[f.material_index].material if o.material_slots else None
            if m and m.name in parts and vis(parts[m.name]): use.update(f.vertices)
        out+=[o.matrix_world@me.vertices[i].co for i in use]; o.evaluated_get(dg).to_mesh_clear()
    return out
def box(v,P):
    scene.render.resolution_x=scene.render.resolution_y=1024; place_camera(v); bpy.context.view_layer.update(); c=[world_to_camera_view(scene,cam,p) for p in P]
    return min(q.x for q in c),max(q.x for q in c),min(q.y for q in c),max(q.y for q in c)
GROWN={}
def grow(mm):
    for key,o in objs:
        if o in FLAT: continue
        me=o.data
        ids={i for i,s in enumerate(o.material_slots) if s.material and s.material.name.split('.')[0]=='FACEMASK12'}
        if not ids: continue
        k=o.name
        if k not in GROWN: GROWN[k]=[v.co.copy() for v in me.vertices]
        use={i for f in me.polygons if f.material_index in ids for i in f.vertices}; at={}
        # normals of welded points: the model splits its points along edges
        for f in me.polygons:
            if f.material_index in ids:
                for i in f.vertices: at.setdefault(tuple(round(x,4) for x in GROWN[k][i]),Vector()).__iadd__(f.normal*f.area)
        s=o.matrix_world.to_scale().x
        for i in use:
            n=at[tuple(round(x,4) for x in GROWN[k][i])]; me.vertices[i].co=GROWN[k][i]+(n.normalized()*(mm/1000/s) if n.length>0 else Vector())
        me.update()
FLAT=[]
def tubes(radius=4.1,sides=12):
    """the bars that are flat ribbons in the game's model get a body: a round tube along the ribbon's middle"""
    for key,o in list(objs):
        me=o.data; ids=[i for i,m in enumerate(o.material_slots) if m.material and m.material.name.split('.')[0]=='FACEMASK12']
        if not ids: continue
        par={}; co={}; M=o.matrix_world
        def find(a):
            while par[a]!=a: a=par[a]
            return a
        F=[f for f in me.polygons if f.material_index in ids]; K=lambda i:tuple(round(x*1000,1) for x in M@me.vertices[i].co)
        for f in F:
            k=[K(i) for i in f.vertices]
            for q in k: par.setdefault(q,q)
            for q in k[1:]: par[find(q)]=find(k[0])
        G={}
        for q in par: G.setdefault(find(q),set()).add(q)
        verts=[]; faces=[]
        for g in G.values():
            if len(g) not in (6,14): continue
            p=sorted(g,key=lambda q:q[2]); mid=[(Vector(p[i])+Vector(p[i+1]))/2 for i in range(0,len(p),2)]; ends=(mid[0]-mid[1]).normalized()*3,(mid[-1]-mid[-2]).normalized()*2; mid[0]+=ends[0]; mid[-1]+=ends[1]
            across=(Vector(p[1])-Vector(p[0])); b=len(verts)
            for i,c in enumerate(mid):
                t=(mid[min(i+1,len(mid)-1)]-mid[max(i-1,0)]).normalized(); u=(across-t*across.dot(t)).normalized(); w=t.cross(u); r=radius+BARS
                verts+=[(c+(u*math.cos(2*math.pi*j/sides)+w*math.sin(2*math.pi*j/sides))*r)/1000 for j in range(sides)]
            for i in range(len(mid)-1):
                for j in range(sides): q=(j+1)%sides; faces.append((b+i*sides+j,b+i*sides+q,b+(i+1)*sides+q,b+(i+1)*sides+j))
            faces+=[tuple(b+j for j in range(sides))[::-1],tuple(b+(len(mid)-1)*sides+j for j in range(sides))]
        n=bpy.data.meshes.new('bars'); n.from_pydata(verts,[],faces); n.update()
        for f in n.polygons: f.use_smooth=len(f.vertices)==4
        n.uv_layers.new(name='uv'); n.materials.append(o.material_slots[ids[0]].material); x=bpy.data.objects.new('bars',n); scene.collection.objects.link(x); objs.append(('head',x)); FLAT.append(x); print('TUBES',len(verts)//sides,flush=True); return
VIEWS=[]
FIRST={}
def only_seen():
    """what is not shown is taken out of the model (path tracing would go through it layer by layer)"""
    import bmesh
    for key,o in list(objs):
        b=bmesh.new(); b.from_mesh(o.data); bad=[f for f in b.faces if not (o.material_slots and o.material_slots[f.material_index].material and parts.get(o.material_slots[f.material_index].material.name,{}).get("visible"))]
        bmesh.ops.delete(b,geom=bad,context="FACES"); b.to_mesh(o.data); b.free(); o.data.update(); print("SEEN",o.name,len(o.data.polygons))
        if not o.data.polygons: objs.remove((key,o)); bpy.data.objects.remove(o)
    for p in parts.values():
        if p["visible"]:
            nt=p["mat"].node_tree; nt.links.new(p["mixe"].outputs[0],next(n for n in nt.nodes if n.type=="OUTPUT_MATERIAL").inputs[0])
for item in items:
    set_item(item); v=item["views"][0]
    if v.get("frame") and not FIRST: only_seen()
    if v.get("frame"):
        BARS=v["fat"]; (FLAT or tubes()); P=points(lambda p:p["visible"]); grow(v["fat"]); C=[sum(p[i] for p in P)/len(P) for i in range(3)]; lo=[min(p[i] for p in P) for i in range(3)]; hi=[max(p[i] for p in P) for i in range(3)]
        side='H' if v["yaw"]>0 else 'A'; b0=FIRST.setdefault(side,box(dict(next(i for i in items if True)["views"][0],**OLD[side]),P)); v["target"]=[(a+b)/2 for a,b in zip(lo,hi)]; v["shift_x"]=v["shift_y"]=0.
        P=points(lambda p:p["visible"])
        for _ in range(6):
            b=box(v,P); v["fov"]*=(b[3]-b[2])/(b0[3]-b0[2]); b=box(v,P); v["shift_x"]+=(b[0]+b[1]-b0[0]-b0[1])/2; v["shift_y"]+=b[2]-b0[2]
        print("FRAME",v["name"],[round(x,4) for x in b0],[round(x,4) for x in box(v,P)],"fov",round(v["fov"],2),flush=True)
    # parts with a picture keep the place of their picture: set_item has set the numbers' scale
    for view in item["views"]:
        n=os.path.join(BK["out"],view["name"]); a=shot(item,view,"uv",n+".exr"); np.save(n+".uv.npy",a[...,:3])
        scene.render.resolution_x,scene.render.resolution_y=2048,2048; rot=place_camera(view); bpy.context.view_layer.update()
        VIEWS.append(dict(name=view["name"],cam=[list(r) for r in cam.matrix_world],angle=cam.data.angle,shift=[cam.data.shift_x,cam.data.shift_y],rot=[list(r) for r in rot],light=dict(item.get("light",{}),**view.get("light",{})),bars_light=view.get("bars_light"),spp=view.get("spp",64))); print("PASS",time.strftime("%T"),n,flush=True)
for p in parts.values(): p["mat"]["part"]=p["name"]
json.dump(VIEWS,open(os.path.join(BK["out"],"views.json"),"w")); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(BK["out"],"head.blend"),compress=False)
