> Historical first experiment. See [current profiles](PROFILES36.md) for the revised flag and measurements.

# v3.6 development experiment · inline power

Build compare/full.root with Python 3.12.14 and --compact-errors, selecting
--range-opt for the reference and --inline-power for the experiment. The new
flag implies the reference profile and consumes the accumulator directly in
r6, keeping the squared base in r7. The helper still rounds after every
multiply and square. The zero shortcut is valid because both summands are
nonnegative and their sum fits the scale. This layout needs new translation
validation before release. The v3.5 certificate does not cover it.

Use the same decisions and rejections commands and input CSVs as replay35.sh.
The SHA-256 values of both input files match range35.json. Each lane has
10,000 cases per operation across 14 operations. Accepted seed 350035,
rejection seed 350036. This run compares Rootbit builds only.

| Profile | Mean CU | P95 | Max | ELF bytes |
|---|---:|---:|---:|---:|
| range | 139.96325 | 359 | 616 | 8392 |
| inline power | 139.66016 | 357 | 562 | 8352 |

Only selector 8 changed its mean, from 154.2274 to 149.9842 CU.
All 140,000 accepted output tuples matched. All 140,000 rejected cases
returned compact error 1 on the prototype.

Prototype SHA-256
`94f4e6751979889b96b117d6a4a5ea6fcbdf86dc01c64d13de8ac28bec94a144`
