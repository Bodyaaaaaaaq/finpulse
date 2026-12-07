import sys, numpy as np
from PIL import Image
from scipy import ndimage as ndi
src, out = sys.argv[1], sys.argv[2]
names = ["coin","lantern","scales","key","scroll","parrot","watch","chest"]
im = np.asarray(Image.open(src).convert("RGB")).astype(np.int32)
r,g,b = im[...,0],im[...,1],im[...,2]
# magenta distance: high R, high B, low G
mag = (r>170)&(b>170)&(g<140)&(np.abs(r-b)<90)
fg = ~mag
fg = ndi.binary_opening(fg, iterations=2)
fg = ndi.binary_fill_holes(fg)
lab, n = ndi.label(fg)
sizes = ndi.sum(fg, lab, range(1,n+1))
keep = [i+1 for i,s in sorted(enumerate(sizes), key=lambda t:-t[1])[:8]]
objs = ndi.find_objects(lab)
boxes = []
for k in keep:
    sl = objs[k-1]; boxes.append((sl[0].start, sl[1].start, k, sl))
# order: row-major (2 rows x 4 cols)
boxes.sort(key=lambda t:(0 if (t[0]+t[3][0].stop)/2 < im.shape[0]/2 else 1, t[1]))
rgb = np.asarray(Image.open(src).convert("RGB"))
for name,(y,x,k,sl) in zip(names, boxes):
    mask = ndi.binary_fill_holes(lab[sl]==k)
    c = im[sl]
    loose = (c[...,0]>140)&(c[...,2]>140)&(c[...,1]<175)&((c[...,0]-c[...,1])>45)&((c[...,2]-c[...,1])>45)
    loose = ndi.binary_dilation(loose, iterations=1)
    mask = mask & ~loose
    mask = ndi.binary_opening(mask, iterations=1)
    # soft edge: erode 1px to drop magenta fringe, then feather
    m = ndi.binary_erosion(mask, iterations=1).astype(float)
    a = ndi.gaussian_filter(m, 0.8)
    crop = rgb[sl].astype(float).copy()
    # decontaminate fringe pixels: pull toward neighbor interior colors
    edge = (a<0.98)&(a>0)
    out_rgba = np.dstack([crop, a*255]).astype(np.uint8)
    out_rgba[a<=0.02,3]=0
    Image.fromarray(out_rgba,"RGBA").save(f"{out}/{name}.png")
    print(name, out_rgba.shape[1],"x",out_rgba.shape[0])
