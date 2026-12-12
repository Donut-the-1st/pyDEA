# Documentation screenshots

These scripts make the figures in `docs/images`. `capture.py` drives the real
pyDEA GUI and saves raw screenshots, `compose.py` adds the zoomed callouts,
red outlines and arrows, and `input_example.py` draws the input data figure.

They run on Windows only (they use the Win32 API to find and grab windows).
The pyDEA window opens on screen while they run, so leave the mouse and
keyboard alone until the script exits.

## Steps

Run these from the repository root in PowerShell. The scripts need Pillow, so
use a separate virtual environment rather than the project's `.venv`:

```powershell
python -m venv $env:TEMP\pydea-shots
& $env:TEMP\pydea-shots\Scripts\python -m pip install -r requirements.txt pillow
```

The example data must sit in a folder whose path shows nobody's user name,
because the path appears in the screenshots:

```powershell
$data = 'C:\Users\Public\Documents\pyDEA\Data'
New-Item -ItemType Directory -Force $data
Copy-Item tests\DEA_example_data.xlsx, tests\DEA_example2_data.xlsx, tests\categorical_test.xlsx $data
```

Then capture, compose and copy the figures into `docs/images`:

```powershell
$py = "$env:TEMP\pydea-shots\Scripts\python"
$env:PYTHONPATH = (Get-Location).Path
New-Item -ItemType Directory -Force $env:TEMP\pydea-shots\raw, $env:TEMP\pydea-shots\out
& $py docs\screenshots\capture.py $env:TEMP\pydea-shots\raw $data
& $py docs\screenshots\compose.py $env:TEMP\pydea-shots\raw $env:TEMP\pydea-shots\out
& $py docs\screenshots\input_example.py tests\DEA_example_data.xlsx $env:TEMP\pydea-shots\out\inputExample.png
Copy-Item $env:TEMP\pydea-shots\out\*.png docs\images
```

## Notes

- `capture.py` temporarily overwrites `DEA_example_data.xlsx` in the data
  folder with a copy that has a zero, a negative and an empty value (for the
  data loading figure), and restores it afterwards.
- The process stays DPI-unaware, as pyDEA itself is, so the figures show the
  app as users see it at the display scaling of the machine that takes them.
  The current figures were taken at 150 % scaling.
- The file selection dialog shows the folders of whoever takes the
  screenshot in its navigation pane, so `compose.py` blanks that pane. Check
  the other figures for personal details before committing them.
- The callout positions in `compose.py` are tuned to a 1250 x 820 window at
  150 % scaling. At other scalings, check the composed figures and adjust the
  positions if needed.
