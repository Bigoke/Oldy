import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
PX=220.0  # px per cm
W,H=int(28.6*PX),int(3.1*PX)
X0=-14.3
def X(cm): return (cm-X0)*PX
def V(v): return H-v*PX
X88,X108=-10.0,8.0
def fx(f): return X88+(f-88)/20*(X108-X88)
rng=np.random.default_rng(3)
# brushed silver-white background
base=np.ones((H,W,3))*np.array([236,234,226])/255
streak=rng.normal(0,1,(H,1))
streak=np.repeat(streak,W,1)
from scipy.ndimage import gaussian_filter1d, gaussian_filter
n=gaussian_filter1d(rng.normal(0,1,(H,W)),40,axis=1)
img=base+ (n*0.03)[...,None]+ (gaussian_filter1d(streak,1,axis=0)*0.006)[...,None]
yy=np.linspace(0,1,H)[:,None]
img*= (1-0.10*np.exp(-((yy-1)/0.18)**2))[...,None]   # slightly darker bottom
img=np.clip(img,0,1)
im=Image.fromarray((img*255).astype(np.uint8))
d=ImageDraw.Draw(im)
ink=(38,38,40)
F='/home/claude/work/fonts/'
num=ImageFont.truetype(F+'Antonio.ttf',int(0.66*PX)); num.set_variation_by_axes([300])
small=ImageFont.truetype(F+'Antonio.ttf',int(0.19*PX)); small.set_variation_by_axes([400])
lab=ImageFont.truetype(F+'Antonio.ttf',int(0.66*PX)); lab.set_variation_by_axes([300])
tiny=ImageFont.truetype(F+'Antonio.ttf',int(0.22*PX)); tiny.set_variation_by_axes([500])
# ruler
rv=2.50
lw=max(2,int(0.018*PX))
d.line([(X(fx(88)),V(rv)),(X(fx(108)),V(rv))],fill=ink,width=lw)
for i in range(0,201):
    f=88+i*0.1
    if i%10==0: L=0.20
    elif i%5==0: L=0.13
    elif i%2==0: L=0.07
    else: continue
    x=X(fx(f)); d.line([(x,V(rv)),(x,V(rv+L))],fill=ink,width=lw)
for k in range(11):
    x=X(X88+k*(X108-X88)/10)
    d.text((x,V(rv+0.38)),str(k),font=small,fill=ink,anchor='mm')
# main numbers
for f in range(88,109,2):
    d.text((X(fx(f)),V(1.62)),str(f),font=num,fill=ink,anchor='mm')
# label
d.text((X(10.9),V(1.62)),'FM',font=tiny,fill=ink,anchor='lm')
d.text((X(11.45),V(1.62)),'MC',font=lab,fill=ink,anchor='lm')
# faint lower green line + ghost secondary scale
g=(120,168,150)
d.line([(X(-13.5),V(0.62)),(X(13.6),V(0.62))],fill=g,width=max(2,int(0.012*PX)))
ghost=(176,180,176)
gf=ImageFont.truetype(F+'Antonio.ttf',int(0.17*PX)); gf.set_variation_by_axes([400])
for i,t in enumerate(['STEREO','','','','','','','','','']):
    pass
for f in range(88,109,4):
    d.text((X(fx(f)),V(0.40)),str(f*10),font=gf,fill=ghost,anchor='mm')

im=im.filter(ImageFilter.GaussianBlur(0.6))
im.save('/home/claude/work/tex/dialcard.png')
print(im.size)
