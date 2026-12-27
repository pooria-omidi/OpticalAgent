---
name: opticalagent
description: Optical engineering with the installed OpticalAgent engines. Use for any optical design, simulation, diagnosis, redesign, optimisation, tolerance or verification task in this repository (beam expanders, relays, scanning microscopes, vectorial and multiphoton focusing, adaptive optics, SLM calibration, lens cells, STEP export), and for installing, starting or checking OpticalAgent.
---

# OpticalAgent

Paths below are relative to the repository. The environment is `.venv` next to the checkout (`../.venv`).

## 1. Make sure it works

Once per session, before the first calculation:

```bash
../.venv/bin/python .claude/skills/opticalagent/scripts/verify.py
```

It takes about 15 seconds. If the environment is missing or a check fails, install again and read the output:

```bash
bash .claude/skills/opticalagent/scripts/setup.sh
```

If a check still fails, tell the user which one and do not present results of the affected engine. The cloud environment may have left
a log of its own run in `../opticalagent_setup.log`. Details and dependencies: `docs/CLOUD_SETUP.md`.

## 2. Rules for engineering work

* Every number of a design or simulation comes from a run of an installed engine. Never invent, estimate or recall one. If no engine
  covers the task, say so.
* Ask for missing engineering parameters before calculating. The engines name missing inputs; do not fill them in silently.
* State all assumptions, including the defaults that the engine applied (M² = 1, 1/e² diameters, thin lenses, synthetic parts).
* Verify the result by an independent method where one exists (ray matrix, Bessel-form focus integral, a second engine) and report the
  deviation. `scripts/verify.py` contains two such calculations to start from.
* Never relax a requirement to reach a result. Report an infeasible request as infeasible.
* Say what the model leaves out; `docs/VALIDITY.md` lists it per engine. All results are simulations.
* Do not change the algorithms in `src/` or `packages/`. Put new scripts elsewhere.
* Make reports, diagrams and data files when the user asks for them.

## 3. Choose the tool

Run these with `../.venv/bin/python -m`.

| task | command |
|---|---|
| list engines | `opticalagent engines` |
| run one engine | `opticalagent run ENGINE --set name=value ...`, or `--json inputs.json`; `--out FOLDER` keeps a verifiable run folder |
| check a run folder | `opticalagent verify FOLDER` |
| request in words | `opticalagent.assistant design "..."`; it asks for confirmation before it calculates |
| why a design fails | `opticalagent.diagnosis case.json` |
| correct a design | `opticalagent.redesign case.json` |
| choose lenses | `opticalagent.selection "4x beam expander at 1064 nm, 2 mm input beam, at most 300 mm long"` |
| component data | `opticalagent.components list`, `show`, `import` |

| engine | calculates |
|---|---|
| `beam_expander` | two-lens Gaussian beam expander |
| `relay_search`, `scan_microscope`, `scan_tolerance` | scan relay search, scanning microscope, Monte Carlo yield |
| `vector_focus` | vectorial focus and n-photon widths |
| `adaptive_optics`, `slm_calibration` | sensorless correction, modulator calibration |
| `lens_cell` | lens mount geometry; STEP through `optomechanicaldesigner.lenscell.export_step` |

From Python:

```python
from opticalagent.app.registry import default_registry
from opticalagent_core.runs import execute

reg = default_registry()
print(reg.get("beam_expander").inputs)          # names, units, required, defaults
result = execute(reg, "beam_expander", {"wavelength_nm": 1030, "input_diameter_mm": 3, "output_diameter_mm": 12})
```

`opticalagent verify` and `replay` compare to the last digit. The stored examples come from Windows, so some report a difference on Linux
although they agree to about 1e-14. Compare the numbers before calling it a fault.

## 4. Graphical application

```bash
../.venv/bin/opticalagent-gui --port 8765 --workspace opticalagent_workspace
```

It listens on 127.0.0.1 of the cloud container, has no login, and cannot be opened from the user's browser. Never expose it through a tunnel,
proxy or other address. Use it in the container with the installed Chromium for screenshots, or tell the user to run it on their own computer.

## 5. Private engineering data

* Keep the user's designs, component data and results in `opticalagent_workspace/`, which git ignores. Also ignored: `local_catalog/`,
  `*.local.json` and names that start with `my_` in the top folder.
* Before a commit, read `git status` and the staged diff, and stage files by name, never with `git add -A`. Do not commit user data,
  manufacturer data or run results, or force an ignored file, unless the user asks for that file by name.
* The container is temporary. Offer to send files that the user wants to keep instead of committing them.
