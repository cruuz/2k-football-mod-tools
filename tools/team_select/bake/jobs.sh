# The passes behind data/nfl2k5_team_select/tables.bin, as they ran on 12/24: Blender with EEVEE on a graphics card; then tables.py OUT.
# head and body: the Studio's own model export (hi_head_o3c115, hi_body_o3c114), pose and light of the menu's uniform pictures.
# makes the passes on the R10's graphics card: two views of the helmet, two of the body with every set of numbers
cd ~/b81-render/mm; mkdir -p bake/out; . helm/gl.sh
../venv/bin/python - <<'P'
import json,os
B=os.path.expanduser('~/b81-render/mm/'); D=json.load(open(B+'kits/go.json'))['items'][0]; dummy=D['tex']['UNIF_jersey']; H=json.load(open(B+'helm/bl/r10_gpu.json'))['items'][0]
P='NUMBER_shoulder_A NUMBER_shoulder_B NUMBER_sleeve_A NUMBER_sleeve_B'.split(); hide=[h for h in D['hide'] if not h.startswith('NUMBER')]+['NUMBER_helmet*']; I=[]
for side,yaw in (('Q',-16),('P',16)):          # home, visitors
    for n,on in [('none',[])]+[(f'{s}{k}',([f'NUMBER_{k}'] if k=='M' else ['NUMBER_L','NUMBER_R'])+([f'{P[s-1]}_{x}' for x in ('M' if k=='M' else 'LR')] if s else [])) for s in range(5) for k in 'ML']:
        i=dict(D,tex={k:'x' for k in ('UNIF_jersey','UNIF_sleeve','UNIF_pants',*on)},hide=hide+[x for x in ['NUMBER_L','NUMBER_R','NUMBER_M']+[f'{p}_{q}' for p in P for q in 'LRM'] if x not in on],uv_scale={x:[4,2] for x in on}); i['tex']={k:B+'bake/white.png' for k in i['tex']}
        i['views']=[dict(D['views'][0],yaw=yaw,name=f'body_{side}_{n}')]; I.append(i)
json.dump(dict(head=B+'kits/models/hi_head_o3c115.gltf',body=B+'kits/models/hi_body_o3c114.gltf',arms_down=60,items=I,bake=dict(script=B+'kits/posed.py',out=B+'bake/out',tag='body')),open(B+'bake/body.json','w'))
from PIL import Image; Image.new('RGBA',(8,8),(255,)*4).save(B+'bake/white.png')
import glob; V={}
for f in glob.glob(B+'helm/bl/*.json'):
    for q in json.load(open(f))['items']: V[os.path.basename(q['tex']['HI_HELMET_C'])[2]]=q
J=[]
for s,q in V.items(): J.append(dict(q,tex={k:B+'bake/white.png' for k in q['tex']},views=[dict(q['views'][0],name=f'helm_{s}')]))
print(sorted(V),{s:q['views'][0]['yaw'] for s,q in V.items()})
json.dump(dict(head=B+'helm/head_modern/hi_head_o3c115.gltf',body=None,items=J,bake=dict(script=B+'helm/u1_blender.py',out=B+'bake/out',tag='helm')),open(B+'bake/helm.json','w'))
P
for j in helm body; do bash helm/cool.sh; date +%T; flock blender.lock nice -n 19 taskset -c 4,12 ../blender/blender -b --factory-startup -t 2 --python-exit-code 1 -P bake/passes.py -- bake/$j.json > bake/$j.log 2>&1; echo "$j exit $?"; grep -c PASS bake/$j.log; tail -2 bake/$j.log; done; date +%T; ls -la bake/out | head; du -sh bake/out
