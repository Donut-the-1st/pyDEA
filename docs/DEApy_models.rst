.. role:: raw-latex(raw)
   :format: latex
..

Models Used
===========

These are a selection of the various models that DEApy can run. First, we define some notation.
We assume there are :math:`m` inputs, :math:`n` outputs and :math:`s` DMUs. 
The set of inputs is :math:`I = \left \{ 1,\ldots,m \right \}`, 
the set of outputs is :math:`O = \left \{ 1,\ldots,n \right \}` and the set of DMUs is :math:`S= \left \{1,...,s \right \}`. 
The inputs are represented by a :math:`s \times m` matrix :math:`X`, where :math:`x_i` is a column vector of inputs associated with DMU :math:`i`, and :math:`x_{ij}` represents the amount the :math:`i` th  DMU uses of input :math:`j`. The outputs are represented by a :math:`s \times n` matrix :math:`Y`, where :math:`y_i` is a column  vector of outputs associated with DMU :math:`i` and :math:`y_{ij}` represents the amount the :math:`i` th DMU produces of output :math:`j`. Vector :math:`\nu` represents a row vector of input weights, and :math:`\mu` is a row vector of output weights associated  with the multiplier form of DEA. Vector :math:`\lambda` is a column vector of composite weights, associated with the envelopment form of DEA.
Let :math:`\epsilon` be a non-Archimedean element, i.e., a number smaller than any positive real number.
Let :math:`s^+_i` and :math:`s^-` be a vector of slack variables for the outputs and inputs, respectively.
Standard Models
---------------

Here are the standard, regular DEA models that can be found in any standard DEA textbook. We used [CSZ04]_ and [CCLS94]_.

Multiplier - Input Orientation

.. math::

   \begin{array}{rl}
   \label{equ:mult_in}
   max & \sum\limits_{j \in O} \mu_j y_{oj} \\ 
   st: & \sum\limits_{i \in I} \nu_i x_{oi}=1\\
   &-\sum\limits_{i \in I} \nu_i x_{ri} + \sum\limits_{j \in O} \mu_j y_{rj}\leq 0, \quad r=1,2,...,s\\
   &\mu_j,\nu_i\geq \epsilon, j \in O, i \in I. 
   \end{array}

Envelopment - Input Orientation

.. math::

   \begin{array}{rl}
   \label{eq:env_in}
   min & \theta-\epsilon(\sum\limits_{i \in I}s^- + \sum\limits_{j \in O}s^+) \\
   st: &\theta x_{oi} -\sum\limits_{r \in S} x_{ri} \lambda_r - s^-_i = 0,\text{ for } i \in I\\
    & \sum\limits_{r \in S} y_{rj}\lambda_r - s^+_j =  y_{oj},\text{ for } j \in O\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in I, j \in O.
   \end{array}

Here, we swap to output orientation - that is, we keep inputs constant, and determine what augmentation in outputs is required for a DMU is become efficient.

Multiplier - Output Orientation

.. math::

   \begin{array}{rl}
   min~~~ & \sum\limits_{i \in I} \nu_i x_{oi}\\ 
   st: ~~~& \sum\limits_{j \in O} \mu_j y_{oj}=1\\
   &\sum\limits_{i \in I} \nu_i x_{ri}-\sum\limits_{j \in O} \mu_j y_{rj}\geq 0, r\in S\\
   &\mu_j,\nu_i\geq \epsilon, j \in O, i \in I. 
   \end{array}

Envelopment - Output Orientation

.. math::

   \begin{array}{rl}
   max~~ & \phi+\epsilon(\sum\limits_{i \in I}s_i^- + \sum\limits_{j \in O}s_j^+) \\
   st: ~~&\sum\limits_{r \in S}x_{ri}\lambda_r + s_i^- = x_{oi},\text{ for } i \in I\\
   & \phi y_{oj}-\sum\limits_{r\in S} y_{rj}\lambda_r + s^+_j = 0,\text{ for } j \in O\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in I, j \in O.
   \end{array}

Variable Returns to Scale
-------------------------

Previous models assumed that all firms were operating at an optimal
scale (the *Constant Returns to Scale* assumption). Use of this
assumption in situations where it is not warranted leads to efficiency
scores that includes the effect of scale efficiencies. Hence, the
following changes are proposed to create the VRS model:

-  The addition of an extra variable to the multiplier model - the sign
   of this term can provide extra information about the returns to scale
   on the firms part of the frontier.

-  The addition of an extra constraint to the envelopment model - to
   ensure the sum of the :math:`\lambda` weights equal one.

Multiplier - Input Orientation, VRS

.. math::

   \begin{array}{rl}
   max~~~ & \sum\limits_{j \in O} \mu_j y_{oj}+\omega_o \\ 
   st: ~~~& \sum\limits_{i \in I} \nu_i x_{oi}=1\\
   &-\sum\limits_{i \in I} \nu_i x_{ri}+\sum\limits_{j \in O} \mu_j y_{rj}+\omega_o\leq 0, r \in S\\
   &\mu_j,\nu_i\geq \epsilon, j \in O, i \in I.
   \end{array}

Envelopment - Input Orientation, VRS

.. math::

   \begin{array}{rl}
   \label{eq:env_in}
   min & \theta-\epsilon(\sum\limits_{i \in I}s^- + \sum\limits_{j \in O}s^+), \\
   st: ~~&\theta x_{oi} -\sum\limits_{r \in S} x_{ri} \lambda_r - s^-_i = 0,\text{ for } i \in I\\
    & \sum\limits_{r \in S} y_{rj}\lambda_r - s^+_j = y_{oj},\text{ for } j \in O\\
    &\sum\limits_{r\in S}\lambda_r=1\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in I, j \in O.
   \end{array}

Multiplier - Output Orientation, VRS

.. math::

   \begin{array}{rl}
   min_{\mu, \nu}~~~ & \sum\limits_{i \in I} \nu_i x_{oi}+\omega_o, \\ 
   st: ~~~& \sum\limits_{j \in O} \mu_j y_{oj}=1,\\
   &\sum\limits_{i \in I} \nu_i x_{ri}-\sum\limits_{j \in O} \mu_j y_{rj} + \omega_o\geq 0, r\in S\\
   &\mu_j,\nu_i\geq \epsilon, j \in O, i \in I 
   \end{array}

Envelopment - Output Orientation, VRS

.. math::

   \begin{array}{rl}
   max~~ & \phi+\epsilon(\sum\limits_{i \in I}s_i^- + \sum\limits_{j \in O}s_j^+) \\
   st: ~~&\sum\limits_{r \in S}x_{ri}\lambda_r + s_i^- = x_{oi},\text{ for } i \in I\\
   & \phi y_{oj}-\sum\limits_{r\in S} y_{rj}\lambda_r + s^+_j = 0,\text{ for } j \in O\\
   &\sum\limits_{r\in S}\lambda_r=1\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in I, j \in O.
   \end{array}

Non-Increasing and Non-Decreasing Returns to Scale
--------------------------------------------------

Between CRS and VRS lie two models whose sum of :math:`\lambda` weights
is bounded on one side only:

-  *Non-increasing returns to scale* (NIRS): the envelopment constraint
   :math:`\sum_{r\in S}\lambda_r=1` of the VRS model is replaced by
   :math:`\sum_{r\in S}\lambda_r\leq 1`. The frontier may be scaled
   down but not up.

-  *Non-decreasing returns to scale* (NDRS): the constraint is
   replaced by :math:`\sum_{r\in S}\lambda_r\geq 1`. The frontier may
   be scaled up but not down.

In the multiplier models the variable :math:`\omega_o` is then no longer
free. It is the dual of the constraint on the sum of :math:`\lambda`
weights:

.. list-table::
   :header-rows: 1

   * - Model
     - Input orientation
     - Output orientation
   * - VRS
     - :math:`\omega_o` free
     - :math:`\omega_o` free
   * - NIRS
     - :math:`\omega_o\leq 0`
     - :math:`\omega_o\geq 0`
   * - NDRS
     - :math:`\omega_o\geq 0`
     - :math:`\omega_o\leq 0`

The CRS technology contains the NIRS and NDRS technologies, which both
contain the VRS technology, so for every DMU the CRS score is at most the
NIRS and NDRS scores, which are at most the VRS score. An optimal CRS
solution has a sum of :math:`\lambda` weights of at most one or at least
one, so the CRS score always equals the smaller of the NIRS and NDRS
scores. The ratio of the CRS and VRS scores is the scale efficiency. A
DMU that is not scale efficient (CRS score below its VRS score) operates
below its optimal scale (increasing returns to scale) if its NIRS score
equals its CRS score, and above it (decreasing returns to scale)
otherwise (Färe, Grosskopf and Lovell). H. Blum and E. O. Okwelum,
*Estimating Returns to Scale and Scale Efficiency for Energy Consuming
Appliances*, LBNL-2001109, Lawrence Berkeley National Laboratory, 2016,
apply these models to dishwashers; their data is the test case
``tests/LBNL_dishwashers.csv``. The SBM model supports NIRS and NDRS
in the same way: in its linear program the constraint
:math:`\sum_r L_r - t = 0` becomes :math:`\leq 0` or :math:`\geq 0`.

In the *InputOutputWeights* sheet, the column after the weights holds
:math:`\omega_o` (for the envelopment form, the dual of the constraint on
the sum of :math:`\lambda` weights) and is headed VRS, NIRS or NDRS.

Non-Discretionary Variables
---------------------------

Often, the manager of a DMU will only be able to reduce consumption of some of the inputs. For example, consider the case of an electronics factory in China. It is reasonable to assume they can control the usage of variable inputs such as labour and materials, but can't easy control fixed inputs, such as their land and building size (in the short term). Hence, the question becomes - what reduction in variable input usage can be achieved, given a constant level of outputs and fixed inputs. For notation purposes, if input :math:`i` is discretionary, then :math:`i \in I_D`, else :math:`i \in I_{ND}`. If output :math:`j` is discretionary, then :math:`j \in O_D`, otherwise :math:`j \in O_{ND}`.

Multiplier - Input Orientation, non-discretionary Inputs

.. math::

   \begin{array}{rl}
   max~~~ & - \sum\limits_{i \in I_{ND}} \nu_i x_{oi} + \sum\limits_{j \in O} \mu_j y_{oj} \\ 
   st: ~~~& \sum\limits_{i \in D} \nu_i x_{oi}=1,\\
   &-\sum\limits_{i \in I_D} \nu_i x_{ri}-\sum\limits_{i \in I_{ND}} \nu_i x_{ri} + \sum\limits_{j \in O} \mu_j y_{rj}\leq 0, r \in S\\
   &\mu_j,\nu_i\geq \epsilon, j \in O, i \in \{I_D,I_{ND} \}.
   \end{array}

Envelopment - Input Orientation, non-discretionary Inputs

.. math::

   \begin{array}{rl}
   min~~ & \theta-\epsilon(\sum\limits_{i \in I_D}s^-_i + \sum\limits_{j \in O}s^+_j) \\
   st: ~~&\theta x_{oi} -\sum\limits_{r\in S} x_{ri} \lambda_r - s_i^- = 0, i \in I_{D}\\
   & -\sum\limits_{r\in S} x_{ri} \lambda_r - s_i^- = -x_{oi}, i \in I_{ND}\\
    & \sum\limits_{r\in S}y_{rj}\lambda_r - s_j^+ = y_{oj},j \in O\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in \{I_D,I_{ND} \}, j \in O.
   \end{array}

Multiplier - Output Orientation, non-discretionary Outputs

.. math::

   \begin{array}{rl}
   min~~~ & \sum\limits_{i \in I} \nu_i x_{oi} - \sum\limits_{j \in O_{ND}} \mu_j y_{oj} \\ 
    st: ~~~& \sum\limits_{j \in O} \mu_j y_{oj}=1 \\
     &\sum\limits_{i \in I} \nu_i x_{ri} - \sum\limits_{j \in \{ O_D,O_{ND} \}} \mu_j y_{rj}\geq 0, r\in S\\
    &\mu_j,\nu_i\geq \epsilon, j \in \{ O_D,O_{ND} \}, i \in I. 
   \end{array}

Envelopment - Output Orientation, non-discretionary Outputs

.. math::

   \begin{array}{rl}
   max~~ & \phi+\epsilon(\sum\limits_{i \in I}s_i^- + \sum\limits_{j \in O_D}s_j^+) \\
   st: ~~&\sum\limits_{r \in S}x_{ri}\lambda_r + s_i^- = x_{oi},\text{ for } i \in I\\
   & \phi y_{oj}-\sum\limits_{r\in S} y_{rj}\lambda_r + s^+_j = 0,\text{ for } j \in O_D\\
    &-\sum\limits_{r\in S} y_{rj}\lambda_r + s^+_j = y_{oj},\text{ for } j \in O_{ND}\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in I, j \in \{ O_D,O_{ND} \}.
   \end{array}

As in Banker and Morey (1986) and Cooper, Seiford and Tone, the
:math:`\epsilon` term, and the second phase of the two-phase model,
maximise the slacks of discretionary categories only. Slacks of
non-discretionary categories stay in the model and can be positive, but
they do not count as inefficiency. On the Targets sheet a
non-discretionary category has no radial part: the whole difference
between its target and its original value is non-radial (its slack).
At least one category on the side of the orientation (inputs for input
orientation, outputs for output orientation) must be discretionary.

A category that is both non-discretionary and weakly disposable (see
below) gives the *non-controllable* model of Cooper, Seiford and Tone:
in the envelopment form its constraint is an equality without
:math:`\theta` (or :math:`\phi`), and in the multiplier form its weight
is unrestricted in sign.

Disposable Variables
--------------------

Previous models have assumed that DMU’s can always discard excess inputs
or outputs without cost (known as the assumption of *Strong
Disposability*). This is often advantageous to a firm, as after a
certain level each additional unit of input produces a decreasing level
of output (law of diminishing returns). Indeed, after some higher level
of inputs, additional units of inputs results in a *fall* in outputs.
This is known as input/output congestion. But sometimes external
circumstances prevent firms discarding unneeded inputs, such as union
agreements preventing a reduction in labour hours. In this case, labour
hours would be known as a *weakly disposable* category, associated with
the assumption of *Weak Disposability*. To incorporate this into DEA
models, the following changes have been proposed:

-  In the multiplier model, let the weights of the weakly disposable
   categories be unrestricted in sign.

-  In the envelopment model, remove the slack variable corresponding to the weak disposable input/output. 

For notation purposes, if input :math:`i` is strongly disposable, then :math:`i \in I_{SD}`, otherwise :math:`i \in I_{WD}`. If output :math:`j` is strongly disposable, then :math:`j \in O_{SD}`, else :math:`j \in O_{WD}`.

Multiplier - Input Orientation, Disposable Inputs/Outputs

.. math::

   \begin{array}{rl}
   max~~~ & \sum\limits_{j \in O_{SD}} \mu_j y_{oj}+\sum\limits_{j \in O_{WD}} \mu_j y_{oj}, \\ 
   st: ~~~& \sum\limits_{i \in \{ I_SD,I_WD\}} \nu_i x_{oi}=1,\\
   &-\sum\limits_{i \in \{ I_{SD},I_{WD}\}} \nu_i x_{ri}+\sum\limits_{j \in \{ O_{SD},O_{WD}\}} \mu_j y_{rj}\leq 0, r\in S\\
   &\nu_i,\mu_j\geq \epsilon ,~ i \in I_{SD},~ j \in O_{SD}\\
   & \nu_i, \mu_j \text{ unrestricted}, ~i \in I_{WD}, ~j \in O_{WD}
   \end{array}

Envelopment - Input Orientation, Disposable Inputs/Outputs

.. math::

   \begin{array}{rl}
   min~~ & \theta -\epsilon(\sum\limits_{i \in I_{SD}}s^- + \sum\limits_{j \in O_{SD}}s^+) \\
 st:  &\theta x_{oi} -\sum\limits_{r\in S}x_{ri}\lambda - s^-_i = 0, i \in I_{SD}\\
   &\theta x_{oi} -\sum\limits_{r \in S}x_{ri}\lambda = 0, i \in I_{WD}\\
    ~~& \sum\limits_{r\in S}y_{rj}\lambda_r - s^+_j = y_{oj}, j \in O_{SD}\\
   &\sum\limits_{r\in S} y_{rj}\lambda = y_{oj}, j \in O_{WD}\\
    &\lambda,s^+_j,s^-_i\geq 0,  r \in S, i \in I_{SD}, j \in O_{SD}.
   \end{array}

Weight Restrictions
-------------------

Weigth restrictions can be specified by directly adding constraints to the multipliers form. 
Assume there are :math:`K` weight restrictions. The :math:`k` th weight restriction constraint can be specified 
in this form

.. math::
    
    \sum\limits_{j \in O} R^O_{kj} \mu_j - \sum\limits_{i \in I} R^I_{ki} \nu_i \leq c_k, \quad k=1,2,...,K

in which :math:`R^O` and :math:`R^I` are the coefficient matrices for the weight constraints and vector :math:`c` 
specifies the difference between the weighted output minus weighted input. 

Multiplier model - input orientation with weight restrictions

.. math::

   \begin{array}{rl}
   max & \sum\limits_{j \in O} \mu_j y_{oj} \\ 
   st: & \sum\limits_{i \in I} \nu_i x_{oi}=1\\
   &\sum\limits_{i \in I} \nu_i x_{ri} + \sum\limits_{j \in O} \mu_j y_{rj}\leq 0, \quad r=1,2,...,s\\
    &-\sum\limits_{i \in I} \nu_i R_{ki} + \sum\limits_{j \in O} \mu_j R_{kj} \leq c_k, \quad k=1,2,...,K\\
   &\mu_j,\nu_i\geq \epsilon, j \in O, i \in I. 
   \end{array}

Let the dual variable corresponding to the :math:`K` weight restrictions be vector :math:`\gamma`. 
Then the envelopment form can be shown as follow:

Envelopment - input Orientation with weight restriction

.. math::

   \begin{array}{rl}
   min & \theta + \sum\limits_{k \in K} c_k \gamma_k -\epsilon(\sum\limits_{i \in I}s^- + \sum\limits_{j \in O}s^+) \\
   st: &\theta x_{oi} -\sum\limits_{r \in S} x_{ri} \lambda_r + \sum\limits_{k \in K} R^I_{ki} \gamma_k - s^-_i = 0,\text{ for } i \in I\\
    & \sum\limits_{r \in S} y_{rj}\lambda_r + \sum\limits_{k \in K} R^O_{kj} \gamma_k - s^+_j =  y_{oj},\text{ for } j \in O\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in I, j \in O.
   \end{array}

A bound of 0 is used like any other bound. If a weight can't be negative, an upper bound of 0
fixes it at 0, so the input or output does not count, and an upper bound of 0 on a price ratio
does this to the weight in its numerator. If this leaves out every input of an input-oriented
model, or every output of an output-oriented model, no weights satisfy the constraints and the
DMU has no score.

The weight of a weakly disposable category can be negative, so an upper bound of 0 does not fix
it at 0: a lower bound of 0 is needed as well. For any category that is neither weakly disposable
nor non-discretionary, an upper bound of 0 in the multiplier model conflicts with a multiplier
tolerance above 0, so that no DMU has a score.

The following subsections show
how this general form can be used to represent absolute, virtual and price ratio constraints.

Absolute Weight Restrictions
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Let  :math:`R^O_{kj} = 0, j \in O, R^I_{ki} = 0,i \in I \setminus i^*, R^I_{ki^*} = 1`, then 

.. math::

    \nu_{i^*} \leq c_k

thus if :math:`c_k` is positive (negative), then the :math:`k` th weight constraint acts as an upper (a lower)
bound for input :math:`i^*`. The upper (lower) bonud for outputs can be specified in a similar manner.

Virtual Weight Restrictions
~~~~~~~~~~~~~~~~~~~~~~~~~~~

A virtual weight restriction on the :math:`i^*`\ th input is of the form [WJ90]_ :

  .. math:: \nu_{i^*}x_{oi^*} \leq c_k,

which can be specified by making :math:`R^O_{kj} = 0, j \in O, R^I_{ki} = 0,i \in I \setminus i^*, R^I_{ki^*} = x_{oi^*}`.
Note that to be feasible in DEA, :math:`c_k` must be less or equal to 1

The bound is a constant, not a share of the total virtual input or output as in the
proportional restrictions of [WJ90]_. For the input side of an input-oriented model the two
are the same, because the virtual input is normalised to 1.

Zero and Negative Scores with Weight Restrictions
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Weight restrictions can make the optimal value of a DMU's LP zero or, in the VRS input-oriented
models, whose free variable can then outweigh the virtual output, negative. Both happen only when
the weight restrictions let the technology produce outputs from no inputs ("free production"):
the restrictions are inconsistent with the data and need reviewing [PBC13]_. A negative value is not
an efficiency score, so pyDEA does not report it as one. The DMU's efficiency is shown as
*No valid score: weight restrictions are inconsistent with the data*, the optimal value is written
to the log, and all other DMUs are solved and written as usual. A zero score is reported as 0.

Restrictions can also contradict the data so that no weights satisfy them, for example under
constant returns to scale. The DMU's efficiency is then shown as *Infeasible* in the multiplier form and as
*Unbounded* in the envelopment form. All of this also holds for price ratio constraints.

Price Ratio Constraints
~~~~~~~~~~~~~~~~~~~~~~~

**TODO: I simply converted preice ratio contrsaints to normal contraints and applied usual restrictions as in the models above.**

When :math:`c_k = 0`, then :math:`R^O_{kj}, j\in O` and :math:`R^I_{ki}, i\in I` can be used to specify
the price ratio between the inputs and/or the outputs. 

For example, let :math:`R^O_{kj} = 0, j \in O \setminus j^*, R^O_{kj^*} = 1, R^I_{ki} = 0,i \in I \setminus i^*, R^I_{ki^*} = -q`, 
then we obtain a constraint

.. math::

     \mu_{j^*}-q\nu_{i^*} \leq 0

which specifies that the price ratio of :math:`\mu` and :math:`\nu` must not greater than :math:`q`.

Note that the ratio can be made to involve multiple inputs and/or outputs by 
putting more than one non-zero entries in :math:`R^O_{kj}, j \in O` and/or :math:`R^I_{ki},i \in I`.

A bound on A/B can't be far too large or far too small for the values of A and B. If the bound times
the largest value of A, divided by the largest value of B, is more than about 5e14 or less than about
2e-15 (a bound of 0 is allowed), *pyDEA* stops the run with a message. Then check that the bound is in
the units of the data, and correct it or remove the restriction. If DMU sizes differ greatly
(see Units of the Data), this holds for the values of each DMU. A DMU with a missing value
can then stop the run through a restriction that isn't used for it. Long before these limits (from
about 1e9 or 1e-9), the second phase of the two phase procedure can have no solution. The DMU then
shows a status instead of second-phase results.

Categorical Analysis
--------------------

Often, DMUs will not be directly comparable with each other (i.e. Retail stores in a built up urban area might find it easier than those in a semi-rural area). This requires users to put the DMU into categories, then rank the categories, from "least favourable" to "most favourable". 

The algorithm is as follows. DMUs with category 1 are considered first and compared  only to each other. Then DMUs with category 1 and 2 are considered, and so on. Hence, category 1 is least favourable, category 2 is more favourable and so on, for example, see [Cooper2007]_.

Two Phase
---------

When conducting DEA, it can be non-trivial to determine the value of :math:`\epsilon`. 
Alternatively, one can solve the DEA model in two phases without defining :math:`\epsilon`. 
The first phase solves a DEA model without slack variables to obtain an optimal efficiency score 
(:math:`\theta` or :math:`\phi`) and the 
second phase solves a DEA model with the efficiency score fixed and maximises the slack variables. 
The idea is demonstrated in the following input-oriented envelopment model. 

Phase 1:

.. math::

   \begin{array}{rl}
   \label{eq:env_in_phase1}
   min & \theta \\
   st: &\theta x_{oi} -\sum\limits_{r \in S} x_{ri} \lambda_r \geq 0,\text{ for } i \in I\\
    & \sum\limits_{r \in S} y_{rj}\lambda_r \geq y_{oj},\text{ for } j \in O\\
   &\lambda_r \geq 0, r \in S.
   \end{array}

By solving the phase 1 problem, we obtain the efficiency score :math:`\theta^*`. 
In phase 2, the efficiency score is fixed and the slack values are maximised.

Phase 2:

.. math::

   \begin{array}{rl}
   \label{eq:env_in_phase2}
   \max & \sum\limits_{i \in I}s^- + \sum\limits_{j \in O}s^+ \\
   st: &\theta^* x_{oi} -\sum\limits_{r \in S} x_{ri} \lambda_r - s^-_i = 0,\text{ for } i \in I\\
    & \sum\limits_{r \in S} y_{rj}\lambda_r - s^+_j =  y_{oj},\text{ for } j \in O\\
   &\lambda_r,s^+_j,s^-_i\geq 0, r \in S, i \in I, j \in O.
   \end{array}

Super Efficiency
----------------

**The algorithm that I use is very simple: go through all DMUs as usual, but before solving DEA model, remove DMU from the list of DMUs, and add it back after solving. I cannot find the reference where this algorithm come from, most likely from a book that I borrowed from Andrea or from the library.**

For a variety of reasons, super efficiency is implemented differently in the multiplier method than the envelopment method. This is obviously not preferable, and will be changed in later versions. First we define some notation. If a DMU is efficient, there are two cases: either there exists a convex combination of other DMUs that performs no worse than it (in which case the DMU is said to be "efficient but no extreme efficient"), or there exists no convex combination, in which case the DMU is said to be "Super efficient". Below we identify methods to determine which category the DMU belongs in.

In the envelopment method, super efficiency is implemented through the  scaling method outlined in [LR03]_. They use the standard scaling method given below, but their contribution is to provide a method to identify a lower bound for a scaling factor :math:`\alpha`, such that increasing :math:`\alpha` past this bound makes no difference to the results. Refer to the scaling method below.

This method is not preferred for a couple of reasons. Primarily, when weight restrictions are applied, the right hand sides of these must be scaled in non obvious ways. Secondly, when weak disposability is implemented, this scaling of inputs can result in a firm being scaled from the part of the frontier that bends backwards to a part that does not, affecting the efficiency score. Below is an alternate method, which can be found in any standard DEA textbook.


Peeling the Onion
-----------------

When a DMU is not efficient it might be interesting to investigate if it
is close to being efficient in the sense that it becomes efficient when
all currently efficient solutions are removed. Peeling the onion
refers to iteratively resolving the DEA problems and removing currently
efficient solutions after each iteration. One obtains a ranking of tiers
of DMUs, rank 1 refers to a DMU that is efficient. DMUs that become
efficient when those of rank 1 are removed are rank 2. Rank 3 DMUs are
efficient when rank 1 and 2 DMUs are removed, etc. This is described in
[BDS00]_ and [SZ03]_. The process is outlined below:

- **Input:** Set of DMUs, inputs, outputs
- **Output:** efficiency scores, peel-the-onion ranking
- #. :math:`S` = set of DMUs
  #. `CurrentRank = 1`
  #. | **While** :math:`S \neq \emptyset`
     |     Solve DEA for each of the DMUs in :math:`S` with DMU set in :math:`S`
     |     **Foreach** :math:`DMU \in S` **do**
     |         **If** `DMU` is efficient **then**
     |             Record rank of `DMU` as `CurrentRank`
     |             Remove `DMU` from :math:`S`
     |         **End**
     |      **End**
     |      `CurrentRank = CurrentRank + 1`
     | **End**

A DMU is efficient in this procedure if it is radially efficient in the
standard model: its efficiency score is 1 or its own lambda variable is
positive. Two phase and super efficiency do not change the tiers. With
two phase, tiers are radial, so a weakly efficient DMU (score 1 with
non-zero slacks) stays in its tier, and second phase results are given for
the run on all DMUs only.

With super efficiency, each DMU also gets its super efficiency within its
tier, as in PIONEER [BDS00]_: its super efficiency score against the DMUs
of its own tier and of lower tiers. Tier membership itself is not decided
with super efficiency. Under VRS the super efficiency model can be
infeasible for an efficient DMU at an extreme of the frontier, because no
convex combination of the other DMUs can produce it; such a DMU is shown
as *Extreme efficient (super efficiency infeasible)*.


Slacks-Based Measure
--------------------

The slacks-based measure (SBM) of Tone [Tone01]_ puts all slacks into the
efficiency score instead of reporting them next to a radial score. For
DMU :math:`o` the non-oriented score is

.. math::

   \begin{array}{rl}
   \rho^* = \min & \dfrac{1 - \frac{1}{m}\sum\limits_{i \in I} s^-_i / x_{oi}}{1 + \frac{1}{s}\sum\limits_{j \in O} s^+_j / y_{oj}} \
   st: & x_{oi} = \sum\limits_{r \in S} x_{ri} \lambda_r + s^-_i,\text{ for } i \in I\
    & y_{oj} = \sum\limits_{r \in S} y_{rj}\lambda_r - s^+_j,\text{ for } j \in O\
   &\lambda_r, s^-_i, s^+_j \geq 0.
   \end{array}

*pyDEA* solves it as one linear program with the Charnes-Cooper
transformation (a scalar :math:`t > 0`, :math:`\Lambda = t\lambda`,
:math:`S = ts`). The input-oriented score drops the output term
(:math:`\rho = 1 - \frac{1}{m}\sum s^-_i / x_{oi}`), the output-oriented
score drops the input term (:math:`\rho = 1 / (1 + \frac{1}{s}\sum s^+_j /
y_{oj})`). Under VRS, :math:`\sum \lambda_r = 1`.

How to read the results:

-  :math:`0 < \rho \le 1`. The non-oriented :math:`\rho = 1` exactly when
   the DMU is efficient with zero slacks, that is, when the two-phase
   model gives an efficiency score of 1 and no slacks. The input-oriented
   score ignores output slacks and the output-oriented score ignores input
   slacks.

-  An oriented :math:`\rho` is never higher than the radial score of the
   same orientation, and the non-oriented :math:`\rho` is never higher
   than either oriented one; the difference is the mix inefficiency that
   the radial score leaves in the slacks.

-  The score does not depend on the units of the data.

-  Targets are :math:`x_o - s^-` and :math:`y_o + s^+`. They are the
   *furthest* efficient point in the sense of the largest slacks, not the
   nearest one, so they can ask for larger changes than radial targets.

-  The weights (*InputOutputWeights*) are the duals :math:`v, u` of the
   linear program. They are strictly positive for the categories in the
   averages, and :math:`\rho = 1 - \sum v_i x_{oi} + \sum u_j y_{oj}`
   (plus the dual of the VRS constraint under VRS). The score is not
   weighted outputs over weighted inputs, so *WeightedData* is not written.

-  No returns-to-scale classification is given for SBM runs. Run the
   radial CRS and VRS models to get it.

Weakly disposable categories have no slack (their constraint is an
equality) and are left out of the averages. Non-discretionary categories
keep their slack, but are left out of the averages, so they do not change
the score. A category whose value is zero for the evaluated DMU is left
out of that DMU's averages only (:math:`m` or :math:`s` is one smaller for
that DMU), following Tone; its constraint stays, and a note on the
*Targets* sheet names it. A shortfall in an output whose value is zero is
therefore not counted for that DMU.


Missing Values
--------------

A blank cell means "not recorded". The missing values option
(``MISSING_VALUES`` in a parameters file) says what happens to a DMU that has
no value for a category the model uses:

-  *leave out* (the default): the DMU is left out of the run. It gets no score
   and is no peer of the others.

-  *dummy values*: the DMU stays in the run and is scored without the missing
   value. A missing output counts as 0 [Kuosmanen09]_. A missing input is left
   out of the model of the DMU that lacks it: its constraint is empty, or its
   weight is 0 in the multiplier form, also with a tolerance above 0. Weight
   restrictions on a missing value do not apply to that DMU [Kuosmanen02]_.

With *dummy values*:

-  A DMU that lacks an input is no peer of a DMU that has it. It can be a peer
   of a DMU that lacks the same input. A DMU with a gap that would have been a
   peer therefore no longer counts, which can raise the score of a DMU with
   complete data.

-  A DMU with a gap is scored on fewer inputs or outputs than the others, so
   its score is not fully comparable with theirs.

-  A DMU with no value for any discretionary input, or for any discretionary
   output, is left out of the run.

-  A DMU that lacks an input, and whose other discretionary inputs are all 0,
   is left out of the run too, because nothing is left to reduce. The same goes
   for a DMU that lacks an output, and whose other discretionary outputs are all
   0. A warning names these DMUs. They are left out in both orientations, also
   where they could get a score, so that every model of a run has the same DMUs.
   A DMU whose inputs or outputs are all recorded as 0 stays in the run.

-  The categorical variable and weakly disposable categories cannot have
   missing values. The run stops and names the DMU.

Neither a blank nor a 0 is a full answer for an input that a DMU really does
not have. With a blank, the DMU gets no credit for doing without the input,
and it is no peer of the DMUs that use it. With a 0, only DMUs that also have
a 0 can be its peers, so it can be efficient whatever its other values are.

[Kuosmanen09]_ replaces a missing input by a very large number instead. When
two DMUs lack the same input, that number is in the constraint for both, so
the score of one depends on the other. *pyDEA* leaves the input out, so its
scores differ from Table 2 of the article. In Example 2 (constant returns to
scale, input orientation) DMUs A and E have no value for the second input:

=====  =======  =======  ======  =======  =======
DMU    Input 1  Input 2  Output  *pyDEA*  Table 2
=====  =======  =======  ======  =======  =======
D      30       40       1       0.67     0.64
E      40                1       0.25     0.44
=====  =======  =======  ======  =======  =======

E is compared with A on the first input only: 10 / 40 = 0.25. D has no gap,
so A and E are not its peers, and B gives it 20 / 30 = 0.67.


Units of the Data
-----------------

The solver works with fixed tolerances, so *pyDEA* divides each input and output by a
power of 2 close to its largest value before it solves the models, and converts
the results back. All results are shown in the units of the data.

If the largest value of an input or output is more than 10,000 times its
smallest one, *pyDEA* scales by the values of each DMU itself instead of the
largest values. Such runs take longer. These values don't count here: zeros,
missing values, values of about 1e-14 times the largest one or less, and a
value of 1e-9 or less that is also at least about a billion times smaller than
the DMU's other values suggest.

If DMU sizes differ by 10 million times or more, a score in the multiplier form
can very rarely be wrong (less rarely if a very large DMU has missing values), so
check such data with the envelopment form. From about 10 billion times, both forms
can be wrong.

-  Scores do not depend on the units. The bounds of absolute weight restrictions
   and price ratios, and the multiplier tolerance, are in the units of the data,
   so they must be converted when the units change. There is one exception: the
   1e-9 above is in the units of the data, so if a column has one very large
   value, scores can depend on the units.

-  Two phase maximises the sum of the slacks in the units of the data, so its
   peers and targets can depend on the units. Where the largest values of
   two columns are more than about a million times apart, slacks in the smaller
   column count more, because the solver could miss them otherwise.

-  Where several peers or weights are equally right, others may be shown than in
   earlier versions of *pyDEA*.


Limits on models
----------------

Some combinations of features are not yet functional. These include the following. Any of the multiplier models cannot run with two-phase.

Two phase, super efficiency and peel the onion can be combined in any way
(two phase needs the envelopment form).

Two phase cannot be combined with absolute or virtual weight
restrictions, because its peers and targets would be wrong. It can be
combined with price ratio restrictions.

SBM is solved in the envelopment form and cannot be combined with two
phase (it already maximises the slacks), super efficiency (Tone's
super-efficiency SBM is a different model) or weight restrictions.


References
----------

.. [Cooper2007] W. W. Cooper, L. M. Seiford and K. Tone. Data Envelopment Analysis. A Comprehensive Text with Models, Applications, References and DEA-Solver Software. Second Edition. Springer US, 492 p., 2007.

.. [CSZ04] W. W. Cooper,  L. M. Seiforda and J. ZhuJ. Handbook on data envelopment analysis. Kluwer Academic, Boston, 2004.

.. [CCLS94] A. Charnes, W. W. Cooper, A. Y. Lewin and L. M. Seiford. Data Envelopment Analysis: Theory, Methodology and Applications. Kluwer Academic Publishers Group, Dordrecht, 1994.

.. [LR03] C. A. K. Lovell and A. P. B. Rouse. Equivalent standard DEA models to provide super-efficiency scores. Journal of the Operational Research Society, 54, pp. 101-108, 2003.

.. [BDS00] R. S. Barr, M. L. Durchholz and L. Seiford. Peeling the DEA Onion: Layering and Rank-Ordering DMUs Using Tiered DEA. Southern Methodist University, Dallas, TX; i2 Technologies, Irving, TX; University of Massachusetts at Amherst, Amherst, MA, 2000.

.. [SZ03] L. M. Seiford and J. Zhu. Context-dependent data envelopment analysis -Measuring attractiveness and progress. Omega, 31, pp. 397-408, 2003.

.. [Tone01] K. Tone. A slacks-based measure of efficiency in data envelopment analysis. European Journal of Operational Research, 130(3), pp. 498-509, 2001.

.. [WJ90] Y.-HB. Wong and J.E. Beasley. Restricting weight flexibility in data envelopment analysis. Journal of the Operational Research Society 41-9 pp. 829-835, 1990.

.. [PBC13] V. V. Podinovski and T. Bouzdine-Chameeva. Weight restrictions and free production in data envelopment analysis. Operations Research, 61(2), pp. 426-437, 2013.

.. [Kuosmanen02] T. Kuosmanen. Modeling blank data entries in data envelopment analysis. Working paper, EconWPA 0210001, 2002.

.. [Kuosmanen09] T. Kuosmanen. Data envelopment analysis with missing data. Journal of the Operational Research Society, 60, 2009.
