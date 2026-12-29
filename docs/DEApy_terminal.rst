Running *pyDEA* from Terminal
===============================

Once *pyDEA* is installed (see `packages to be installed`_), run the
following from a terminal:

::

    python -m pyDEA.main param_file output_file_format output_dir sheet_name

where

#. ``param_file`` is path to file with parameters (see the sample
   below; you can also generate your own with *Save parameters* in the
   *pyDEA* GUI)

#. ``output_file_format`` possible values: xlsx and csv. The
   default value is xlsx (optional, this value is used only if auto was
   set for OUTPUT\_FILE in parameters file)

#. ``output_dir`` is output directory (optional, if not specified,
   output is written to current directory)

#. ``sheet_name`` is sheet name from which data should be read
   (optional, if not specified, data is read from the first sheet)

Note: if you want to specify the sheet name, but not the output
directory use an empty string as the third argument, for example:

::

    python -m pyDEA.main param_file "" "" sheet_name

Note: if the file path contains spaces use quotes.

The exit code is 0 if the run shows no error, also when it shows warnings,
and 1 if it shows one. A *peel the onion* run that stops early still writes
its results, and returns 1.

The run stops before anything is solved if a weight restriction can't be used,
for example because it names a column that isn't an input or output. The message
lists each such restriction with the reason.

Sample parameter file
---------------------

File ``DEA_example_data_params.txt``:

::

    <ABS_WEIGHT_RESTRICTIONS> {}
    <DATA_FILE> {Data\DEA_example_data.xlsx}
    <USE_SUPER_EFFICIENCY> {}
    <OUTPUT_CATEGORIES> {O1;O2}
    <NON_DISCRETIONARY_CATEGORIES> {ND1}
    <OUTPUT_FILE> {auto}
    <CATEGORICAL_CATEGORY> {}
    <VIRTUAL_WEIGHT_RESTRICTIONS> {}
    <PRICE_RATIO_RESTRICTIONS> {}
    <WEAKLY_DISPOSAL_CATEGORIES> {}
    <MULTIPLIER_MODEL_TOLERANCE> {0}
    <MAXIMIZE_SLACKS> {}
    <INPUT_CATEGORIES> {ND1;I2;I1}
    <PEEL_THE_ONION> {}
    <RETURN_TO_SCALE> {CRS;VRS}
    <DEA_FORM> {env}
    <ORIENTATION> {input}
    <MODEL_TYPE> {radial}

Each line holds one parameter, as ``<NAME> {value}``. ``#`` starts a
comment that runs to the end of the line, except between the braces, where
it is part of the value, so that names and file paths can contain it (for
example ``<INPUT_CATEGORIES> {# Doctors;Nurses} # the staff``). A ``}``
inside a value ends the part in which ``#`` is protected, so a ``#`` after it
starts a comment.

``<RETURN_TO_SCALE>`` holds one or more of ``CRS``, ``VRS``, ``NIRS`` and
``NDRS``, separated by semicolons (for example ``{CRS;VRS;NIRS}``). One
model is solved for each. ``both``, used by older parameter files, means
``CRS;VRS``.

``<MODEL_TYPE>`` is ``radial`` (the default, also used when it is empty or
missing) or ``SBM`` for the slacks-based measure. With ``SBM``,
``<ORIENTATION>`` can also be ``non`` (non-oriented).

packages to be installed
------------------------

Required packages for *pyDEA*

-  python 3.12 or later

-  pulp package, version 4.3 or later, with its HiGHS interface
   (pulp[highs])

-  highspy package, version 1.16 (the HiGHS solver)

-  tkinter package: python3-tk

-  openpyxl and numpy packages

``pip install pyDEA`` installs all of them except tkinter, which comes
with the Python installers for Windows; on Linux, install it with the
system package manager (for example ``python3-tk``). There are other
packages for unit tests and documentation, but they are not required
for running *pyDEA*.
