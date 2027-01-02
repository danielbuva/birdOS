# CG3 fresh-checkout host evidence

**Host, partial.** A new depth-one checkout of public `main` at
`3620ac29de842a2d55d60a48ca7a4492a2ed3f58` was used, separate from the
review branch and without importing cached source or generated output.
Linux used GCC 14.2.0 (Debian 14.2.0-19) and Python 3.12.16. Clang, CMake
and QEMU were not on the default PATH. This is not a clean operating-system
installation or an exhaustive documented-package validation.

From that checkout the first ordinary host selection was:

```sh
BIRD_TEST_JOBS=4 ./run-host-tests.sh test-calculator-screen-size.py test-clock-screen-size.py test-files-screen-size.py test-free-games-screen-size.py test-notes-screen-size.py test-radio-screen-size.py test-shortcuts-screen-size.py test-tv-screen-size.py test-doc-links.py test-screen-words.py
```

Nine entrypoints passed. Files screen-size did not compile with the default
GCC warning gate. Repeating only that entrypoint with the existing separately
extracted Clang 19.1.7 on PATH passed its original 30 exact default pictures
and 30 narrow readouts. No warning was disabled or source/test changed in
that comparison. GCC remains unresolved, rather than counting the alternative
compiler as a default-tool pass.

A second six-entrypoint ordinary selection passed with the default tools:

```sh
BIRD_TEST_JOBS=4 ./run-host-tests.sh test-calculator-hint-fit.py test-calculator-idle-poll.py test-app-kit-sizes.py test-battery-screen-size.py test-welcome-screen-size.py test-terminal-screen-size.py
```

In total: 15 passed and one compile failure on the default compiler, with
that one passing separately on Clang. The selected tests exercise synthetic
pictures, text, idle polling and documentation only. No device, release,
whole host suite, network, update or failure-mode validation is claimed.
The fresh checkout and its temporary logs were discarded after the run.

## CI3 unused-code review (analysis)

A bounded source-reference review of 40 C/header files in 11 ordinary apps
considered 468 candidate static definitions; none had a single name
occurrence. A textual occurrence is not proof of runtime reachability.
Further checks found real callers and serialized-value contracts among the
apparent candidates; shared kit APIs cannot be classified as unused from
this limited scope. No deletion was justified. This does not cover all
apps, compiler analysis or external consumers.
