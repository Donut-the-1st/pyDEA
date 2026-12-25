.. role:: math(raw)
   :format: html latex
..

Using *pyDEA* 
================

Starting *pyDEA*
------------------

There are two ways to get *pyDEA*:

-  *Windows installer or executable*: run ``pyDEA-setup.exe`` and start
   *pyDEA* from the Start menu (the installer can also create a desktop
   shortcut). Without the installer, copy the whole ``pyDEA`` folder of
   the standalone build to your computer and double-click ``pyDEA.exe``.
   Neither needs a Python installation. The project's
   `README <https://github.com/araith/pyDEA>`__ explains how to build
   them.

-  *Python package*: with Python 3.12 or later, install *pyDEA* with
   ``pip install pyDEA`` and start it by typing ``pyDEA`` in a terminal
   (or ``python -m pyDEA.main_gui``).

This will open the *pyDEA* main window, see Figure :ref:`fig-main-window`. There
are two parts in the *pyDEA* main window: the *Data/Solution* part and
the *Parameters/Weights Editor* part.

In the *Data/Solution* part, under the *Data* tab is where you load the
data (see Section :ref:`section-load-data`), select the inputs and outputs for the DEA
model (see Section :ref:`section-select-inputs-outputs`) and under the *Solution*
tab, the solution will be displayed after each run of *pyDEA*.

The *Parameters* tab under the *Parameters/Weights Editor* allows you to
configure *pyDEA* (see Section :ref:`section-run`) and the *Weights Editor* is
for the more advanced usage of *pyDEA* which allows you to manipulate
the weights of the inputs and outputs (see Section :ref:`section-advanced`).

.. _fig-main-window:

.. figure:: images/pyDEASolver.png

   *pyDEA* solver main window

Files Created by *pyDEA*
~~~~~~~~~~~~~~~~~~~~~~~~

*pyDEA* writes a log file, ``pyDEA.log``, and keeps temporary files
(``*.p``) in a ``tmp`` folder while it runs. Both are created in the
folder *pyDEA* was started from; the Windows executable uses
``%LOCALAPPDATA%\pyDEA`` instead. The temporary files are deleted when
*pyDEA* closes. If any are left behind, they can safely be deleted after
*pyDEA* is finished. If something goes wrong, the log file contains the
details of the error.

Using *pyDEA*
---------------

.. _section-load-data:

Load Input Data File
~~~~~~~~~~~~~~~~~~~~

To select the Excel (.xlsx) or CSV file that contains your input
data, click *Load*. This will open a window to select the file and click
*Open*, see Figure :ref:`fig-selection-window`. The default directory shown in the
window is folder

::

      ../Data/

Browse to the location of your data file and select it.

.. _fig-selection-window:

.. figure:: images/pyDEAFileSelected.png
   
   *pyDEA* file selection window

Note that a .xlsx or .csv file must be selected, data cannot be
read from other file formats. A file with no extension can also be
selected (choose *All files*); its format is found from its content. Also, data has to be in a very specific
format, see Section :ref:`section-input-data` for details.

After you have selected a file, you will be asked to select the
worksheet containing the data you wish to analyse (this is for Excel
file only - multiple worksheets in Excel file is now supported in
*pyDEA*). By default, the first sheet is selected, see Figure :ref:`fig-choose-worksheet`.

.. _fig-choose-worksheet:

.. figure:: images/pyDEAChooseWorksheet2.png
   :width: 350
   
   *pyDEA* - Choose worksheet

After you have clicked *OK*, the data is displayed in a spreadsheet
style format with the selected filename displayed at the top, see Figure :ref:`fig-after-file-select`.

Note that *pyDEA* cannot use a value that is not a number or is negative.
Such values are highlighted in red, and a column that has one cannot be
selected as an input or output (its checkboxes are greyed out). All numbers
must be non-negative and preferably strictly positive (no zero values). While
zero values are not preferred and are highlighted in orange, *pyDEA* can still
analyse the data with zero values, see Figure :ref:`fig-after-file-select`. For
empty cells, see the missing values option.

.. _fig-after-file-select:

.. figure:: images/pyDEALoaddata.png
   
   *pyDEA* variables in main window after loading data

Manipulating Loaded Data
~~~~~~~~~~~~~~~~~~~~~~~~

You can add data for new DMUs (i.e. add new rows) or you can add new
variables (i.e. add new columns) by simply adding to the empty
rows/columns or if there is no empty row/column, then click on *Add
row(s)*/*Add column(s)*. Alternately, you can delete existing
row(s)/column(s) of data by selecting the checkboxes on the left/top of
the corresponding row(s)/column(s) (outlined in red in the figure) and
clicking on the *Remove row(s)*/*Remove column(s)*. *Clear all* will remove all data. See Figure :ref:`fig-mandata`.

.. _fig-mandata:

.. figure:: images/pyDEAMandata.png
   
   *pyDEA* - manipulating data

.. _section-select-inputs-outputs:

Selecting Inputs and Outputs
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Selecting DEA Inputs and Outputs is done by selecting the *Input* or
*Output* checkboxes above each data column. After the selection is done,
you will see that the corresponding names of the selected data columns
are added to the *Input categories* or *Output categories* respectively
under the *Parameters* tab on the left part of the main window.

Similarly, names can be removed from the *Input categories* or *Output
categories* by deselecting the *Input* or *Output* checkboxes above the
conrresponding data columns.

A column whose heading contains a semicolon (``;``) cannot be selected as an
input or output: clicking one of its greyed-out checkboxes says so. Change the
heading to use it. It can be selected as the categorical variable.

A selected column stays selected if one of its values or its heading can no
longer be used. Its heading is marked, and *Run* says what is wrong instead of
solving. Correct it, or deselect the column.

.. _section-run:

Run
~~~

In order to run *pyDEA*, a few more parameters can be selected in the
*Parameters* tab on the left part of the main window, see Figure :ref:`fig-run-params`.

.. _fig-run-params:

.. figure:: images/pyDEARun.png
  
   *pyDEA* solver main window ready to run

There are five different categories to configure *pyDEA*:

#. *Return to scale* (RTS): check one or more. *pyDEA* runs the
   analysis once for each checked returns to scale and returns a set of
   results for each run. At least one must stay checked.

   -  *CRS*: Constant returns to scale model

   -  *VRS*: Variable returns to scale model

   -  *NIRS*: Non-increasing returns to scale model (sum of lambdas at
      most 1)

   -  *NDRS*: Non-decreasing returns to scale model (sum of lambdas at
      least 1)

   If both *CRS* and *VRS* are checked, the *Peers* sheets of the CRS
   and VRS runs also classify each DMU's returns to scale.

#. *Orientation*

   -  *Input*: Input-orientation model

   -  *Output*: Output-orientation model

   -  *Both*: Selects both input and output model, that is *pyDEA*
      will run the analysis twice (once under input and once under
      output orientation) and return a set of results for each run.

   -  *Non-oriented*: Non-oriented model. Only available when *SBM* is
      chosen under *Measure*.

#. *Model*

   -  *Envelopment Form*: Model is formulated and solved in its
      envelopment form.

   -  *Multiplier Form*: Model is formulated and solved in its
      multiplier form. Tolerance can be set in the *Multiplier model
      tolerance* field.

#. *Others*

   -  *Two phase*: A second phase model is run to maximise slacks. Note
      that this is only possible when the envelopment form is chosen, and
      not together with absolute or virtual weight restrictions (price
      ratio restrictions are allowed). If a slack can grow without
      limit, the second phase is *Unbounded*. A price ratio restriction
      can cause this, for example if a bound of 0 gives a category a
      weight of 0; the *Targets* sheet then has a note. The scores of the
      first phase are not affected.

   -  *Super efficiency*: Super efficiency model. If *CRS* and *VRS*
      are both checked, the returns-to-scale classification in the *Peers*
      sheet still refers to the standard CRS and VRS models: *pyDEA*
      solves these models in addition, because the super efficiency
      model excludes the evaluated DMU from its own reference set.
      On the *Targets* sheet, the targets and slacks of a DMU with
      efficiency above 1 lie on the frontier of the other DMUs; with
      *Two phase*, its non-zero slacks do not mean that it is weakly
      efficient.

   -  *Peel the onion*: A tiered DEA model is run to layer and
      rank-order DMUs into a series of nested efficient-frontier layers.
      Tiers always come from the standard (radial) model, so *Two phase*
      and *Super efficiency* do not change them. With *Super efficiency*,
      the *OnionRank* sheet also shows each DMU's super efficiency within
      its tier (see Peeling the Onion in the model description). The
      other sheets, including the second phase, show the run on all DMUs.

These three options can be used together.

#. *Measure*

   -  *Radial*: The radial (CCR / BCC) efficiency score, as in all
      models above.

   -  *SBM*: The slacks-based measure of Tone. The score includes all
      slacks, so it is never higher than the radial score of the same
      orientation. SBM works with all four returns to scale, all
      orientations, *Peel the onion*, categorical variables, weak
      disposability and non-discretionary variables. It cannot be used
      with the multiplier form, *Two phase*, *Super efficiency* or weight
      restrictions; choosing *SBM* switches these off. See Slacks-Based
      Measure in the model description.

At least one returns to scale and one of each of the next two
categories need to be selected. Category
4 (*Others*) is optional. *Measure* is *Radial* unless *SBM* is chosen.

There are also additional settings such as weight restrictions,
categorical variables, weak disposability and non-discretionary
variables that will be discussed later in Section :ref:`section-advanced`.

Select *Run …* to run. Some parameters cannot be chosen in combination
with each other, if that is the case, an error message should appear.
Otherwise, *pyDEA* runs the DEA analysis. Progress is shown in the
progress bar next to the *Run …* button.

When a run is finished, the *Solution* tab on the right part of the main
window displays the obtained efficiency scores, see Figure :ref:`fig-eff-window`. Scores are given for all DMUs under all different run
options. The figure shows an example where the analysis was run under
VRS model and input orientation. You can also view other DEA results
such as the Peer reference set, Targets, Weighted data etc.by clicking
on the corresponding result tabs next to the *EfficiencyScores* tab. The
filename of the data used in the analysis is displayed just above the
efficiency scores. You can alternately click on the *Data* and
*Solution* tabs to view the data and solution respectively. You can copy
out partial results (e.g. just the efficiency scores) and paste into an
Excel spreadsheet or simply close the window without saving the results.

.. _fig-eff-window:

.. figure:: images/pyDEASolution.png

   *pyDEA* *Solution* tab displaying the efficiency score window after a successful run

Note that running the analysis may take a while. This depends mainly on
how many DMUs there are in your input file. The more DMUs, the longer
the runtime. Also, when you check more than one returns to scale or select *Both*
under orientation, it will run multiple DEA analyses under the different
settings, and hence runtime increases.

Saving Results
~~~~~~~~~~~~~~

*pyDEA* gives you the option of saving results to Excel (xlsx) and
CSV formats. Choose the format with the *\*.xlsx* and *\*.csv* buttons
below *Save solution* on the *Solution* tab, then click *Save solution*.
For Excel, enter a suitable output filename e.g.
inputFilename\_results.xlsx; for CSV, choose the folder that the CSV
files are written to. The complete set of results of the DEA run will be
saved. The \* in the *Solution\** tab will disappear upon
successful save.

You can also save the parameters with the *Save parameters* button in
the *Parameters* tab if you are mostly using the same DEA settings for
your data.

Multiple Runs
~~~~~~~~~~~~~

Make as many DEA runs as you’d like.

Quit
~~~~

There is no special button to quit *pyDEA*. Simply click the *X*
button on the top right corner of the main window.

.. _section-advanced:

Advanced
--------

There are further settings for DEA inputs and outputs. Some of them are
available under *Parameters* and others under *Weights Editor*.

Non-discretionary and Disposability
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

When an input or output is selected in the *Data* tab, it is possible to
make it weakly disposable or non-discretionary by selecting the
corresponding option in the checkboxes in the *Input* and *Output
categories* under the *Parameters* tab.

.. _sec-categorical:

Categorical Variable
~~~~~~~~~~~~~~~~~~~~

An input or output can't also be the categorical variable. Variables (Data
columns) that are not selected as an input or output can be set as a
categorical variable. To set a variable as categorical, select the
variable in the *Categorical* dropdown menu at the bottom of the
*Options* in the *Parameters* tab. Figure
:ref:`fig-categorical-select` shows the variables that can be selected as a
categorical variable.

-  If you tick the categorical variable as an input or output, the
   *Categorical* choice is cleared and you are told. The same happens when a
   parameters file names one column in both roles; on the command line the
   run stops with a message.

-  Categories are represented by numbers. If they are not integers,
   values will be rounded to the nearest integer.

-  A value of :math:`1` represents the least favourable category, or in
   general: the smaller the number the less favourable the category.

.. _fig-categorical-select:

.. figure:: images/pyDEACategorical.png
   
   Categorical option under *Parameters* tab

.. _fig-weight-editor:

.. figure:: images/pyDEAWeights.png
   
   *Weights editor* tab

.. _fig-validate:

.. figure:: images/pyDEAValidate.png
   
   Validating weight restrictions

Weight Restrictions
~~~~~~~~~~~~~~~~~~~

Under *Weights editor*, weight restrictions can be entered. The *Weights
editor* tab is shown in Figure :ref:`fig-weight-editor`.

To show the weight editor, first click *Weights editor* tab on the top
left part of the main window. There are three different types of weight
restrictions: Absolute, virtual, and price ratio, see Figure
:ref:`fig-weight-editor`. Decide on the required type(s) of weight restrictions
and enter the corresponding restriction(s) according to the format shown
in the examples. Then click on *Validate weight restrictions* at the top
of the tab. A restriction can't be used if:

- it can't be read, for example because of a wrong relational operator, or
  its bound isn't a number;
- it names a column that isn't in the data, or that isn't chosen as an input
  or output;
- it names a column whose heading contains a ``/``, which stands for a price
  ratio;
- it is a price ratio among the absolute or virtual restrictions, or it isn't
  one among the price ratio restrictions.

Such a restriction is shown in red with the reason next to it, and a message
appears next to the *Run* button. Figure :ref:`fig-validate` shows a case of a
wrong operator.

*Run* makes the same check. If a restriction can't be used, it stops before
anything is solved and lists each one with the reason. Correct or delete them,
then run again. What was typed stays in the editor until it is deleted there,
also if it can't be used. When a chosen column is renamed, its restrictions get
the new name. Restrictions that already used that name for another column are
left out, with a message. Loading new data empties the editor.

Loading a parameters file with its data shows all its restrictions, and saving
the parameters saves all lines of the editor. In both cases, a message names
the restrictions that can't be used.

Note that *Validate weight restrictions* does not check for conflicting
weight restrictions. Hence, you might get infeasible solutions! If that
happens and you have weight restrictions, carefully review those.

If there are two lower or two upper bounds of the same type on the same
category or price ratio, the stricter is used: the larger lower bound or the
smaller upper bound. A price ratio whose denominator is weakly disposable is
the exception. The weight in the denominator can be negative, and then the
other bound can be the stricter one, so all bounds on such a ratio are used.

Application Colour
~~~~~~~~~~~~~~~~~~

In order to change the background colour of the entire application, it is sufficient to modify constant ``bg_color`` in the file ``pyDEA/core/utils/dea_utils.py``. A new colour must be specified in hex format (default colour is #E8E9FA). 

A Note of Warning
-----------------

This is newly developped software and it may have some minor bugs. If
there are any problems with the software, let Andrea know by sending an
email to `a.raith@auckland.ac.nz <a.raith@auckland.ac.nz>`__. Send
command window output, name and version of your operating system, a
screenshot of the solver window, the data file you used and any
information you can about special settings (ideally save the parameter
file and send it along), etc.
