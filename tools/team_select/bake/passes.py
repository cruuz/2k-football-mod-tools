"""passes.py (Blender): what a picture of a uniform or helmet needs besides the uniform's own textures.
blender -b -P passes.py -- JOB.json   JOB = u1_blender's, plus "bake": {"script": posed.py or u1_blender.py, "out": folder, "sets": {name: {...item changes}}}
For every set and view, at twice the size, one sample point in the middle of every point:
  NAME.uv.npy   u, v (after the part's own scale), number of the part in front (0 = nothing)
  NAME.light.npy  brightness of a white part, NAME.gloss.npy  what a black part still shows (both linear)"""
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
def shot(item,view,kind,out):
    w,h=view["size"]; v=dict(view,size=[2*w,2*h],samples=1 if kind=="uv" else 16)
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
for item in items:
    set_item(item)
    # parts with a picture keep the place of their picture: set_item has set the numbers' scale
    for view in item["views"]:
        n=os.path.join(BK["out"],view["name"]); a=shot(item,view,"uv",n+".exr"); np.save(n+".uv.npy",a[...,:3])
        l=shot(item,view,"light",n+".exr"); g=shot(item,view,"gloss",n+".exr"); np.save(n+".light.npy",(l-g)[...,:3].astype(np.float32)); np.save(n+".gloss.npy",g[...,:3].astype(np.float32)); print("PASS",n,a[...,2].max(),l[...,:3].max(),flush=True)
