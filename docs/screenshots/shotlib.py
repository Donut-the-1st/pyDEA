''' Helpers to drive the pyDEA GUI and capture screenshots of it.

    The process stays DPI-unaware, as pyDEA itself is, so the app looks as it
    does for users. Tk works in logical pixels; captures are physical pixels.
'''
import ctypes
import ctypes.wintypes as wt
import threading
import time

from PIL import Image, ImageDraw, ImageFilter, ImageGrab

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
kernel32 = ctypes.windll.kernel32
GA_ROOT = 2
DWMWA_EXTENDED_FRAME_BOUNDS = 9
WM_CLOSE = 0x0010


def window_rect(hwnd):
    rect = wt.RECT()
    dwmapi.DwmGetWindowAttribute(wt.HWND(hwnd), DWMWA_EXTENDED_FRAME_BOUNDS,
                                 ctypes.byref(rect), ctypes.sizeof(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def toplevel_hwnd(widget):
    return user32.GetAncestor(widget.winfo_id(), GA_ROOT)


def settle(widget, secs=0.5):
    end = time.time() + secs
    while time.time() < end:
        widget.update()
        time.sleep(0.05)


def grab_window(widget):
    settle(widget)
    return ImageGrab.grab(bbox=window_rect(toplevel_hwnd(widget)),
                          all_screens=True)


def grab_hwnd(hwnd):
    return ImageGrab.grab(bbox=window_rect(hwnd), all_screens=True)


def to_physical(hwnd, x, y):
    p = wt.POINT(int(x), int(y))
    user32.LogicalToPhysicalPointForPerMonitorDPI(wt.HWND(hwnd),
                                                  ctypes.byref(p))
    return p.x, p.y


def widget_box(widget, origin_widget, pad=0):
    ''' Box of widget, in pixels of the image grab_window(origin_widget). '''
    widget.update_idletasks()
    hwnd = toplevel_hwnd(origin_widget)
    left, top, _, _ = window_rect(hwnd)
    x0, y0 = widget.winfo_rootx() - pad, widget.winfo_rooty() - pad
    x1 = widget.winfo_rootx() + widget.winfo_width() + pad
    y1 = widget.winfo_rooty() + widget.winfo_height() + pad
    px0, py0 = to_physical(hwnd, x0, y0)
    px1, py1 = to_physical(hwnd, x1, y1)
    return (px0 - left, py0 - top, px1 - left, py1 - top)


def path_box(tkapp, path, origin_widget):
    ''' Like widget_box for a Tk window path without a Python wrapper. '''
    call = tkapp.tk.call
    x, y = int(call('winfo', 'rootx', path)), int(call('winfo', 'rooty', path))
    w, h = int(call('winfo', 'width', path)), int(call('winfo', 'height', path))
    hwnd = toplevel_hwnd(origin_widget)
    left, top, _, _ = window_rect(hwnd)
    px0, py0 = to_physical(hwnd, x, y)
    px1, py1 = to_physical(hwnd, x + w, y + h)
    return (px0 - left, py0 - top, px1 - left, py1 - top)


def union(*boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def find_dialog(timeout=10.0, exclude=()):
    ''' Waits for a new visible top-level window of this process. '''
    pid = kernel32.GetCurrentProcessId()
    found = []
    proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if (owner.value == pid and user32.IsWindowVisible(hwnd)
                and hwnd not in exclude):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            if name.value == '#32770':
                found.append(hwnd)
        return True

    end = time.time() + timeout
    while time.time() < end:
        found.clear()
        user32.EnumWindows(proc(cb), 0)
        if found:
            return found[0]
        time.sleep(0.2)
    return None


def capture_native_dialog_async(path, delay=2.0, on_open=None):
    ''' Grabs the next native dialog of this process, then closes it. '''
    def work():
        hwnd = find_dialog()
        if not hwnd:
            print('no dialog found')
            return
        time.sleep(delay)
        if on_open:
            on_open(hwnd)
            time.sleep(0.8)
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.3)
        grab_hwnd(hwnd).save(path)
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    t = threading.Thread(target=work, daemon=True)
    t.start()
    return t


def scroll_filename_to_start(hwnd):
    ''' Moves the caret of a file dialog's file name box to its start. '''
    edits = []
    proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(child, _):
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(child, name, 64)
        parent = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(user32.GetParent(child), parent, 64)
        if name.value == 'Edit' and parent.value == 'ComboBox':
            edits.append(child)
        return True

    user32.EnumChildWindows(hwnd, proc(cb), 0)
    for edit in edits:
        user32.SendMessageW(edit, 0x00B1, 0, 0)   # EM_SETSEL
        user32.SendMessageW(edit, 0x00B7, 0, 0)   # EM_SCROLLCARET


# ---------- composition ----------

def shadowed(img, radius=14, offset=(6, 6), border='#9a9a9a'):
    ''' Returns img with a thin border and a soft drop shadow (RGBA). '''
    img = img.convert('RGB')
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, img.width - 1, img.height - 1), outline=border)
    pad = radius * 2
    w = img.width + pad * 2 + abs(offset[0])
    h = img.height + pad * 2 + abs(offset[1])
    shadow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sx, sy = pad + offset[0], pad + offset[1]
    sd.rectangle((sx, sy, sx + img.width, sy + img.height),
                 fill=(0, 0, 0, 110))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius))
    shadow.paste(img, (pad, pad))
    return shadow, (pad, pad)


def zoom(img, box, factor):
    crop = img.crop(box)
    return crop.resize((round(crop.width * factor),
                        round(crop.height * factor)), Image.LANCZOS)


class Canvas:
    ''' White canvas that grows to fit everything pasted on it. '''

    def __init__(self, base, base_xy=(0, 0)):
        self.items = [('img', base, base_xy, False)]

    def add(self, img, xy, shadow=True):
        self.items.append(('img', img, xy, shadow))

    def rect(self, box, color='#e01b1b', width=4):
        self.items.append(('rect', box, color, width))

    def arrow(self, start, end, color='#e01b1b', width=4, head=22):
        self.items.append(('arrow', start, end, color, width, head))

    def render(self, margin=16):
        boxes = []
        prepared = []
        for item in self.items:
            if item[0] == 'img':
                _, img, (x, y), shadow = item
                if shadow:
                    simg, (ox, oy) = shadowed(img)
                    x, y = x - ox, y - oy
                    img = simg
                prepared.append(('img', img, (x, y)))
                boxes.append((x, y, x + img.width, y + img.height))
            else:
                prepared.append(item)
        x0 = min(b[0] for b in boxes) - margin
        y0 = min(b[1] for b in boxes) - margin
        x1 = max(b[2] for b in boxes) + margin
        y1 = max(b[3] for b in boxes) + margin
        out = Image.new('RGB', (x1 - x0, y1 - y0), 'white')
        d = ImageDraw.Draw(out)
        for item in prepared:
            if item[0] == 'img':
                _, img, (x, y) = item
                if img.mode == 'RGBA':
                    out.paste(img, (x - x0, y - y0), img)
                else:
                    out.paste(img, (x - x0, y - y0))
            elif item[0] == 'rect':
                _, b, color, width = item
                d.rectangle((b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0),
                            outline=color, width=width)
            elif item[0] == 'arrow':
                _, s, e, color, width, head = item
                s = (s[0] - x0, s[1] - y0)
                e = (e[0] - x0, e[1] - y0)
                draw_arrow(d, s, e, color, width, head)
        return out


def draw_arrow(d, s, e, color, width, head):
    import math
    ang = math.atan2(e[1] - s[1], e[0] - s[0])
    back = (e[0] - head * 0.8 * math.cos(ang), e[1] - head * 0.8 * math.sin(ang))
    d.line((s, back), fill=color, width=width)
    left = (e[0] - head * math.cos(ang - 0.4), e[1] - head * math.sin(ang - 0.4))
    right = (e[0] - head * math.cos(ang + 0.4), e[1] - head * math.sin(ang + 0.4))
    d.polygon((e, left, right), fill=color)
