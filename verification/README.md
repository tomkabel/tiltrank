# Frozen phase verifiers (December roadmap, phases 11–16)

Each `phaseN.py` (plus `phase13_pi.mjs`) is a frozen acceptance verifier written
before implementation of its phase. They are wired into CI and the CLAUDE.md
command battery.

Run all of them from the repository root:

```bash
python3 verification/phase11.py
python3 verification/phase12.py
python3 verification/phase13.py
node --experimental-strip-types verification/phase13_pi.mjs
python3 verification/phase14.py
python3 verification/phase15.py
python3 verification/phase16.py
```

`python3 verification/mutation_selftest.py` copies the working tree to a
temporary directory, breaks one key behaviour per phase, and asserts the
corresponding verifier fails (non-vacuity check). It needs `python3` and
`node` plus installed `extensions/node_modules` for the pi verifier.
