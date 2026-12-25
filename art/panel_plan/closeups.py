"""The plan from the same places as the four pictures of today's lines."""
from no_blender import OUT
import os, sys, numpy as np, draw as D
from plan import m
from PIL import Image
starts=lambda *p: (lambda n: np.any([np.char.startswith(n,q) for q in p],0))
off=starts('nacelle','pylon','strut','wing','flap','aileron','spoiler','navlight')
top=12.02
e=np.isin(D.d['part'],[list(D.partn).index('nacelle_6')]); q=D.P[e].reshape(-1,3); lip=q[:,1].min(); z=q[q[:,1]<lip+.4][:,2]
print('lip',lip,'z',z.min(),z.max(),'top',top)
zb=z.min()-(1100-987)/150
V={'side':((0,1,0),(0,0,1),(1,0,0),(20.46,48.46,top-11,top),67.5,lambda n:~off(n)),
   'cowl':((0,-1,0),(0,0,1),(-1,0,0),(-(lip+8.5),-(lip-1.0),zb,zb+7),150,starts('nacelle_6','pylon_6')),
   'tail':((-1,0,0),(0,-1,0),(0,0,1),(-14,14,-75.36,-50.36),60,None),
   'corner':((-1,0,0),(0,-1,0),(0,0,1),(-9.5,1.5,-32.5,-24.5),130,None),
   'wing':((-1,0,0),(0,-1,0),(0,0,1),(-6,17,-42.45,-22.45),75,None)}
for k in sys.argv[1:]:
    r,u,t,b,px,keep=V[k]; n='c_'+k; D.VIEWS[n]=(r,u,t,b,0)
    if keep: D.KEEP[n]=keep
    if k=='side': D.COVERED.add(n)
    c=OUT + '/g_%s_%d.npz'%(n,px)
    if os.path.exists(c): os.remove(c)
    Image.fromarray(D.paint(n,('plan',),px)['plan']).save(OUT + '/%s.png'%n); print(k)
