# Building

## What is here

`src/film-sd/` is the SD film implementation from the RC3 line: `film.py` (filter bank), `boot.py` / `candidate_sd.py` / `notice.py` / `preview3.py` (boot scan, candidate build, menu notice, preview), `menu_vm.py` / `runtime_vm.py` / `switch.py` / `paired.py` (offline simulators and handoff), plus `*_test.py` virtual-camera tests.

## Honest limitation

This tree is **not yet a one-command reproducible build**. The Film-SD modules import helper modules from the wider development workspace (for example `bench`, `playback`, `build41`, `positive`, `burst`, `virtual_update`, `radial_cpu`, `color_cpu`) and a Pro Max base firmware image, which are not included here: upstream code is referenced, not mirrored, and sample/reference material is excluded. Until those helpers are extracted and cleaned, treat this as published source for reading and audit, not a turnkey builder.

## Checks that do run

```sh
python3 -m py_compile src/film-sd/*.py tools/*.py
```

The `*_test.py` files are virtual-camera fixtures; they need the helper modules above and must never export an instrumented image as an updater.

## Dependencies

- Python 3, Pillow, NumPy (preview tests)
- Pro Max foundation by LiJianle / ROIKIMI (MIT), obtained from its own repository
- GNU toolchain / GDB are development dependencies only and are not redistributed here
