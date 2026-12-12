''' Drives the pyDEA GUI and saves raw screenshots plus widget boxes.

    Usage: python capture.py OUT_DIR DATA_DIR
    Run from the repository root with PYTHONPATH set to it.
'''
import functools
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shotlib as sl  # noqa: E402

from importlib.resources import as_file, files  # noqa: E402
from tkinter import Tk, Toplevel, END  # noqa: E402
from tkinter.ttk import Style  # noqa: E402

from openpyxl import load_workbook  # noqa: E402

import pyDEA.core.gui_modules.data_tab_frame_gui as dtf  # noqa: E402
from pyDEA.main_gui import MainFrame  # noqa: E402
from pyDEA.core.utils.dea_utils import bg_color, PACKAGE  # noqa: E402

OUT, DATA_DIR = sys.argv[1], sys.argv[2]
EXAMPLE = os.path.join(DATA_DIR, 'DEA_example_data.xlsx').replace('\\', '/')
ORIGINAL = os.path.join(OUT, 'DEA_example_data_original.xlsx')
boxes = {}


def save(img, name):
    img.save(os.path.join(OUT, name + '.png'))
    print('saved', name, img.size)


def write_variant():
    ''' Zero, negative and empty values to show how they are flagged. '''
    book = load_workbook(ORIGINAL)
    sheet = book.worksheets[0]
    sheet['B5'] = 0      # D, I1
    sheet['F7'] = -39    # F, O2
    sheet['E8'] = None   # G, O1
    book.save(EXAMPLE)


def restore_original():
    shutil.copyfile(ORIGINAL, EXAMPLE)


def new_app():
    root = Tk()
    with as_file(files(PACKAGE).joinpath('pyDEAlogo.ico')) as f:
        root.wm_iconbitmap(bitmap=str(f))
    Style().configure('.', background=bg_color)
    app = MainFrame(root)
    root.geometry('1250x820+60+40')
    sl.settle(root, 1.0)
    return root, app


def load(app, path, choose_sheet=True):
    tab = app.data_frame.data_tab
    if choose_sheet:
        tab.call_dialog = lambda names: names[0]
    tab._call_open_file_dialogue = lambda: path
    tab.load_file()


def column_boxes(app, col):
    ''' (column checkbox, input, output) buttons of a data column. '''
    frame = app.data_frame.data_tab.table.frames[col]
    get = lambda r: frame.grid_slaves(row=r, column=0)[0]
    return get(0), get(1), get(2)


def set_io(app, inputs=(), outputs=()):
    for col in inputs:
        column_boxes(app, col)[1].invoke()
    for col in outputs:
        column_boxes(app, col)[2].invoke()


def main():
    shutil.copyfile(EXAMPLE, ORIGINAL)

    # 1. main window at start-up, and the file selection dialog
    root, app = new_app()
    save(sl.grab_window(root), 'solver')

    real_ask = dtf.askopenfilename
    dtf.askopenfilename = functools.partial(
        real_ask, initialdir=DATA_DIR, initialfile='DEA_example_data.xlsx')
    sl.capture_native_dialog_async(os.path.join(OUT, 'file_dialog.png'),
                                   on_open=sl.scroll_filename_to_start)
    app.data_frame.data_tab.load_file()   # cancelled by the capture thread
    dtf.askopenfilename = real_ask

    # 2. sheet name dialog
    def grab_sheet_dialog():
        for w in root.winfo_children():
            if isinstance(w, Toplevel):
                save(sl.grab_window(w), 'sheet_dialog')
                w.winfo_children()[0].ok()
    root.after(1200, grab_sheet_dialog)
    tab = app.data_frame.data_tab
    tab._call_open_file_dialogue = lambda: EXAMPLE
    tab.load_file()
    sl.settle(root)

    # 3. zero, negative and empty values
    write_variant()
    load(app, EXAMPLE)
    set_io(app, inputs=(0, 1))
    img = sl.grab_window(root)
    save(img, 'loaddata')
    table = tab.table
    boxes['loaddata_panel'] = sl.widget_box(tab.panel, root)
    boxes['loaddata_table'] = sl.widget_box(table, root)
    boxes['loaddata_row_k'] = sl.widget_box(table.cells[11][0], root)
    boxes['loaddata_col_o2'] = sl.widget_box(table.cells[11][5], root)
    restore_original()

    # 4. manipulating data and the run parameters
    load(app, EXAMPLE)
    set_io(app, inputs=(0, 1, 2), outputs=(3, 4))
    pf = app.params_frame
    save(sl.grab_window(root), 'mandata')
    boxes['col_checkboxes'] = sl.union(
        *[sl.widget_box(column_boxes(app, c)[0], root, pad=3)
          for c in range(5)])
    row_cbs = [cb for cb, _ in table.row_checkboxes if cb is not None]
    boxes['row_checkboxes_all'] = sl.union(
        *[sl.widget_box(w, root, pad=3) for w in row_cbs[:12]])
    boxes['modifier'] = sl.widget_box(tab.table_modifier_frame, root, pad=4)
    boxes['options'] = sl.widget_box(pf.options_frame, root, pad=4)
    boxes['run_btn'] = sl.widget_box(app.run_btn, root, pad=10)
    boxes['input_categories'] = sl.widget_box(pf.input_categories_frame, root)
    boxes['data_notebook'] = sl.widget_box(app.data_frame, root)
    boxes['params_notebook'] = sl.widget_box(pf, root)
    boxes['data_tab_header'] = sl.union(sl.widget_box(tab.panel, root))

    # 5. run, solution tab
    app.run()
    app.data_frame.select(1)
    sl.settle(root, 1.0)
    save(sl.grab_window(root), 'solution')
    st = app.data_frame.solution_tab
    boxes['solution_tab'] = sl.widget_box(st, root)
    boxes['solution_notebook'] = sl.widget_box(st.solution_tab, root)
    app.data_frame.select(0)

    # 6. categorical: I1 input, O1 and O2 outputs, I2 and ND1 free
    load(app, EXAMPLE)
    set_io(app, inputs=(0,), outputs=(3, 4))
    sl.settle(root)
    cb = pf.options_frame.categorical_box
    root.tk.call('ttk::combobox::Post', cb)
    sl.settle(root, 0.8)
    save(sl.grab_window(root), 'categorical')
    hdr_first = sl.widget_box(column_boxes(app, 0)[0], root)
    boxes['cat_header'] = sl.union(
        sl.widget_box(table.cells[0][1], root),
        sl.widget_box(table.cells[1][5], root),
        (hdr_first[0], hdr_first[1] - 6, hdr_first[2], hdr_first[3]))
    boxes['cat_nd1'] = sl.widget_box(table.cells[0][3], root)
    boxes['cat_combo'] = sl.widget_box(cb, root)
    tol_frame = cb.master
    boxes['cat_frame'] = sl.widget_box(tol_frame, root)
    popdown = root.tk.call('ttk::combobox::PopdownWindow', cb)
    boxes['cat_popdown'] = sl.path_box(root, str(popdown), root)
    root.tk.call('ttk::combobox::Unpost', cb)

    # 7. weights editor
    load(app, EXAMPLE)
    set_io(app, inputs=(0, 1, 2), outputs=(3, 4))
    pf.select(1)
    sl.settle(root)
    save(sl.grab_window(root), 'weights')
    wt = pf.weight_tab
    wt.abs_weights.text.insert(END, 'I1 <= 0.02')
    wt.virtual_weights.text.insert(END, 'I1 > 0.4')
    wt.price_ratio_weights.text.insert(END, 'I1/O2 <= 5')
    wt.on_validate_weights()
    sl.settle(root)
    save(sl.grab_window(root), 'validate')
    boxes['weights_status'] = sl.widget_box(app.weights_status_lbl, root)
    boxes['params_notebook'] = sl.widget_box(pf, root)

    with open(os.path.join(OUT, 'boxes.json'), 'w') as f:
        json.dump(boxes, f, indent=1)
    root.destroy()


main()
