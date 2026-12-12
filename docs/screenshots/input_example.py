''' Draws the input data format figure: a spreadsheet grid of an example file.

    Usage: python input_example.py DATA_XLSX OUT_PNG
'''
import sys

from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont

data_file, out_file = sys.argv[1], sys.argv[2]
rows = [list(r) for r in load_workbook(data_file, data_only=True).worksheets[0]
        .iter_rows(values_only=True)]
rows += [[None] * len(rows[0])] * 2          # a few empty rows below the data
ncols = len(rows[0]) + 1                     # and one empty column

S = 1.5
font = ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf', round(14 * S))
bold = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', round(14 * S))
hdr_w, col_w, row_h = round(44 * S), round(96 * S), round(26 * S)
grid, head_bg, line = '#d4d4d4', '#f3f3f3', '#9e9e9e'

width = hdr_w + col_w * ncols + 1
height = row_h * (len(rows) + 1) + 1
img = Image.new('RGB', (width, height), 'white')
d = ImageDraw.Draw(img)

# headers
d.rectangle((0, 0, width, row_h), fill=head_bg)
d.rectangle((0, 0, hdr_w, height), fill=head_bg)
for c in range(ncols):
    x = hdr_w + c * col_w
    d.text((x + col_w / 2, row_h / 2), chr(ord('A') + c), font=font,
           fill='#444444', anchor='mm')
for r in range(len(rows)):
    y = row_h * (r + 1)
    d.text((hdr_w / 2, y + row_h / 2), str(r + 1), font=font, fill='#444444',
           anchor='mm')

# grid
for c in range(ncols + 1):
    x = hdr_w + c * col_w
    d.line((x, 0, x, height), fill=grid)
for r in range(len(rows) + 2):
    y = row_h * r
    d.line((0, y, width, y), fill=grid)
d.line((hdr_w, 0, hdr_w, height), fill=line)
d.line((0, row_h, width, row_h), fill=line)

# cells: names left aligned and bold in the first row, numbers right aligned
pad = round(6 * S)
for r, row in enumerate(rows):
    y = row_h * (r + 1) + row_h / 2
    for c, value in enumerate(row):
        if value is None:
            continue
        x = hdr_w + c * col_w
        if isinstance(value, (int, float)):
            text = f'{value:g}'
            d.text((x + col_w - pad, y), text, font=font, fill='black',
                   anchor='rm')
        else:
            d.text((x + pad, y), str(value), font=bold if r == 0 else font,
                   fill='black', anchor='lm')

d.rectangle((0, 0, width - 1, height - 1), outline=line)
img.save(out_file, optimize=True)
print(out_file, img.size)
