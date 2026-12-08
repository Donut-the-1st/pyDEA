Third-party licences for the software bundled with the pyDEA Windows build
=========================================================================

pyDEA itself is licensed under the terms in License.txt (one folder up).

The Windows build (pyDEA.exe and its installer) also contains the
packages below. Their licence texts were copied from the installed wheels
named here; update them when the pinned versions in requirements.txt change.

HiGHS (highspy 1.16.1) - the linear programming solver
    HiGHS-LICENSE.txt               MIT
    HiGHS-THIRD_PARTY_NOTICES.md    third-party code compiled into HiGHS

pybind11 - compiled into highspy's extension module
    pybind11-LICENSE.txt            BSD-3-Clause (from the pybind11 3.1.0 wheel)

PuLP (pulp 4.3.1) - the modelling layer pyDEA uses to build its LPs
    PuLP-LICENSE.txt                MIT
    PuLP-rust-core-sbom.cyclonedx.json
                                    Rust crates compiled into PuLP's
                                    extension module, with their licences

NumPy (numpy 2.5.5) - required by highspy
    numpy/                          NumPy's own licence (LICENSE.txt, which
                                    also covers the bundled OpenBLAS, LAPACK
                                    and GCC runtime) and its vendored
                                    components
