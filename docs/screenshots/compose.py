''' Builds the documentation figures from the raw captures.

    Usage: python compose.py RAW_DIR OUT_DIR
'''
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw  # noqa: E402
import shotlib as sl  # noqa: E402

RAW, OUT = sys.argv[1], sys.argv[2]
B = json.load(open(os.path.join(RAW, 'boxes.json')))


def raw(name):
    return Image.open(os.path.join(RAW, name + '.png')).convert('RGB')


def out(img, name):
    img.save(os.path.join(OUT, name), optimize=True)
    print(name, img.size)


def grow(box, dx, dy=None):
    dy = dx if dy is None else dy
    return (box[0] - dx, box[1] - dy, box[2] + dx, box[3] + dy)


def mapped(point, box, factor, dest):
    ''' Position of an original point inside a zoomed callout. '''
    return (dest[0] + (point[0] - box[0]) * factor,
            dest[1] + (point[1] - box[1]) * factor)


# main window at start-up
out(raw('solver'), 'pyDEASolver.png')

# file selection dialog
img = raw('file_dialog')
# blank the navigation pane: it lists the folders of whoever took the shot
ImageDraw.Draw(img).rectangle((0, 177, 236, 946), fill=(25, 25, 25))
out(img, 'pyDEAFileSelected.png')

# sheet name dialog
out(raw('sheet_dialog'), 'pyDEAChooseWorksheet2.png')

# data loaded, with zero, negative and empty values
img = raw('loaddata')
box = (B['loaddata_panel'][0], B['loaddata_panel'][1] - 4,
       B['loaddata_panel'][2], B['loaddata_row_k'][3] + 8)
f = 1.3
c = sl.Canvas(img, (260, 240))
c.add(sl.zoom(img, box, f), (0, 0))
out(c.render(), 'pyDEALoaddata.png')

# manipulating data
img = raw('mandata')
c = sl.Canvas(img)
c.rect(grow(B['col_checkboxes'], 2), width=3)
rows = B['row_checkboxes_all']
row_k = B['loaddata_row_k']
c.rect((rows[0] - 2, rows[1] - 1, row_k[0] - 1, row_k[3] + 3), width=3)
f = 2.0
mod = B['modifier']
c.add(sl.zoom(img, mod, f), (920, 40))
out(c.render(), 'pyDEAMandata.png')

# ready to run: options and Run button
img = raw('mandata')
c = sl.Canvas(img)
f = 1.3
opt = grow(B['options'], 4)
c.add(sl.zoom(img, opt, f), (img.width - 880, 520))
run = B['run_btn']
fr = 1.8
rw, rh = (run[2] - run[0]) * fr, (run[3] - run[1]) * fr
cx, cy = (run[0] + run[2]) / 2, (run[1] + run[3]) / 2
c.add(sl.zoom(img, run, fr), (round(cx - rw / 2), round(cy - rh / 2)))
out(c.render(), 'pyDEARun.png')

# solution tab
img = raw('solution')
st = B['solution_tab']
box = (st[0], st[1], st[2], 690)
c = sl.Canvas(img, (300, 220))
c.add(sl.zoom(img, box, 1.25), (0, 0))
out(c.render(), 'pyDEASolution.png')

# categorical variable
img = raw('categorical')
base = (60, 0)
c = sl.Canvas(img, base)
f = 1.6
hdr = grow(B['cat_header'], 6)
hdr = (hdr[0] - 60, hdr[1], hdr[2], hdr[3])
hdr_dest = (0, 70)
c.add(sl.zoom(img, hdr, f), hdr_dest)
cat = sl.union(B['cat_frame'], B['cat_popdown'])
cat = grow(cat, 8)
cat_dest = (base[0] + img.width - round((cat[2] - cat[0]) * f) + 80, 860)
c.add(sl.zoom(img, cat, f), cat_dest)
nd1 = B['cat_nd1']
start = mapped(((nd1[0] + nd1[2]) / 2, nd1[3] - 4), hdr, f, hdr_dest)
pop = B['cat_popdown']
line_h = (pop[3] - pop[1]) / 3
end = mapped((pop[0] - 4, pop[1] + line_h * 1.5), cat, f, cat_dest)
c.arrow(start, end)
out(c.render(), 'pyDEACategorical.png')

# weights editor tab
img = raw('weights')
pn = B['params_notebook']
out(img.crop(grow(pn, 10)), 'pyDEAWeights.png')

# validated weight restrictions, with the status next to Run
img = raw('validate')
out(img.crop((pn[0] - 10, pn[1] - 10, img.width, img.height)),
    'pyDEAValidate.png')
