..

Output Data Format
==================

Output Settings
---------------

You have the option to save the results into Excel (.xlsx) or CSV
files. The Excel results file contains the following worksheets with
information of all runs (if multiple runs were selected by checking
several returns to scale or using *Both* for orientation) whereas for the CSV results, the following items are
individual .csv files.

DMU names and other text are written as they are in the data, so *001*,
*1* and *1e3* stay different. Numbers have six decimals in CSV files. A
DMU name that is a number is written without them (*2019*), and stays a
number in the Excel file. Excel itself shows *001* in a CSV file as 1;
the Excel results file does not have this limit.

In Excel files, text is always stored as text, also in saved input data: a
name such as *=1+1* is not run as a formula.

CSV results are written as UTF-8 with the marker (U+FEFF) that Excel looks
for, so that macrons and accents show correctly. Older versions of *pyDEA*
may misread such files.

-  *Efficiency Scores – always first sheet*: Lists efficiency scores of
   all DMUs on sheet *EfficiencyScores* and slacks on sheet *Slacks*. If
   missing values were replaced by dummy values, the last column, *Missing
   values*, says which categories a DMU has no value for (*No value for O1,
   x2*). It is empty for the other DMUs.

-  *Parameters – always last sheet*: Sheet *Parameters* lists all
   information of parameters selected for the results. This might be
   very useful as a reminder.

-  *Weights*: Inserts sheets *InputOutputWeights* and *WeightedData*.
   For SBM runs only *InputOutputWeights* is written: the SBM score is
   not weighted outputs over weighted inputs, so *WeightedData* would be
   misleading.

-  *Peers*: Inserts sheets *Peers* and *PeerCount*. *PeerCount* has a
   column for each DMU that is efficient or is a peer, with the lambdas and
   the number of DMUs it is a peer of. With some options, such as super
   efficiency or absolute weight restrictions, a peer can score below 1 or
   have no score. A note above the table then names these peers.

-  *Targets*: Inserts sheet *Targets* containing input / output targets
   for all DMUs. With super efficiency, each block starts with a note:
   targets and slacks of a DMU with efficiency above 1 refer to the
   frontier of the other DMUs. For SBM runs the *Radial* column is 0,
   because the whole gap is slack, and each zero value that SBM leaves
   out of a DMU's averages is listed in a note row.

-  *OnionRank*: With peel the onion, lists each DMU's tier (the run in
   which it became efficient) for every model. With super efficiency, it
   also lists each DMU's super efficiency within its tier.
