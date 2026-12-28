"""helmet_job.py JOBS FOLDER MODEL OUT.json: the job of helmet_passes.py. JOBS = folder with an old job of the helmets (both sides), MODEL = hi_head_o3c115.gltf.
yaw 100 was the camera of 12/24, 10 degrees behind the exact side; 65 = turned 25 degrees to the front. Bars 0.6 mm fuller all round. The light stands between the two helmets."""
import glob,json,os,sys
from PIL import Image
jobs,folder,model,out=sys.argv[1:5]; folder=os.path.abspath(folder); os.makedirs(folder,exist_ok=True)
VIEW=json.loads('''{"spp":768,"light":{"ambient":0.95,"world_bottom":[0.10,0.10,0.11],"world_top":[1.2,1.25,1.3],"horizon":[0.1,0.9],"sun":2.3,"sun_cam":[28,-32],"soft":9,"helmet_roughness":0.3,"helmet_specular":0.4,"helmet_coat":0.5,"helmet_coat_roughness":0.05,"facemask_metallic":0.3},"bars_light":{"ambient":1.1,"world_bottom":[0.02,0.03,0.02],"horizon":[0.3,0.9],"soft":4,"sun":3.4,"sun_cam":[18,-30],"rim":5.0,"rim_cam":[-30,110],"facemask_roughness":0.28}}''')
V={}
for f in sorted(glob.glob(os.path.join(jobs,"*.json"))):
    for q in json.load(open(f))["items"]: V["H" if q["views"][0]["yaw"]>0 else "A"]=q
white=os.path.join(folder,"white.png"); Image.new("RGBA",(8,8),(255,)*4).save(white)
json.dump({s:q["views"][0] for s,q in V.items()},open(os.path.join(os.path.dirname(folder),"old_view.json"),"w")); items=[]
for s in "HA":
    k=1 if s=="H" else -1; q=V[s]; v=json.loads(json.dumps(VIEW))
    for x in (v["light"],v["bars_light"]):
        for n in ("sun_cam","rim_cam"):
            if n in x: x[n]=[x[n][0],k*x[n][1]]
    items.append(dict(q,tex={t:white for t in q["tex"]},views=[dict(q["views"][0],name="t25_"+s,size=[1024,1024],yaw=k*65,pitch=8,roll=k*4.5,dist=1.2,fat=.6,frame=True,**v)]))
script=os.path.join(os.path.dirname(os.path.abspath(__file__)),"../../b765/u1_blender.py")
json.dump(dict(head=os.path.abspath(model),body=None,items=items,bake=dict(script=script,out=folder,tag="helm")),open(out,"w"))
