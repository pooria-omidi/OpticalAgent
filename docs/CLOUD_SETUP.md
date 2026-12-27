# Cloud setup

How a Claude Code cloud session installs, starts and checks OpticalAgent, and how to repeat it by hand. The calculations are those of the
released packages; nothing in `src` or `packages` is changed by this procedure.

| file | purpose |
|---|---|
| `.claude/skills/opticalagent/scripts/setup.sh` | installs into `.venv` next to the checkout, then verifies |
| `.claude/skills/opticalagent/scripts/verify.py` | runs the engines and prints PASS or FAIL for each check |
| `.claude/skills/opticalagent/constraints.txt` | exact version of every dependency |
| `.claude/skills/opticalagent/SKILL.md` | tells Claude how to work with the engines |

## Install and verify

From the repository folder, on Linux x86_64 with Python 3.12:

```
bash .claude/skills/opticalagent/scripts/setup.sh
```

The script can be run again at any time. It builds `opticalagent` and `opticalagent-core` from the checkout, takes the other packages from
PyPI and does not need the three library repositories. `OPTICALAGENT_VENV` chooses another folder for the environment.

Start commands from the repository folder:

```
source ../.venv/bin/activate
python -m opticalagent engines
```

## Automatic setup in cloud sessions

Files in the repository do not install anything by themselves. The setup script of the cloud environment starts the installation. It is stored in
the settings of the environment at claude.ai/code, and runs when the container of a new session is built:

```
#!/bin/bash
# Install and verify OpticalAgent in .venv next to the checkout.
# A failure is written to opticalagent_setup.log and does not stop the session.
if [ -d OpticalAgent ]; then
  setup=OpticalAgent/.claude/skills/opticalagent/scripts/setup.sh
  if [ -f "$setup" ]; then
    bash "$setup"
  else  # a branch without the setup files: the released package
    python3.12 -m venv .venv && .venv/bin/python -m pip install -q "opticalagent[cad,scipy]==0.9.1"
  fi > opticalagent_setup.log 2>&1 || echo "OpticalAgent setup failed, see opticalagent_setup.log"
fi
```

The network policy must allow PyPI; the default for package managers does. On a branch without
these files, the script installs the released package and nothing is verified. The log is next to the checkout. The skill runs the verification again before the first calculation of a session.

## What is verified

| check | passes when |
|---|---|
| packages | every pinned version is installed, all packages import, `pip check` is clean |
| sources | the installed application and core equal the checkout byte for byte, and the three libraries equal their official releases |
| engines | all eight are available |
| reference results | the nine stored results are reproduced within 1e-9 relative |
| simulations | beam expander and vectorial focus agree with calculations written without OpticalAgent |
| STEP export | CadQuery writes a lens cell |
| commands | diagnosis and redesign repeat the stored reports; components, selection and assistant replay work |
| application | the page loads on 127.0.0.1 and a foreign host name is refused |

`verify.py --full` also runs the tests of this repository, and `--json FILE` writes the results to a file. The tests of the three libraries are
in their own repositories. The tests in a real browser are skipped without playwright.

## Dependencies

| package | version | use |
|---|---|---|
| Python | 3.12 | the version that the project tests with CadQuery |
| opticalagent, opticalagent-core | 0.9.1, 0.9.0 | this checkout |
| threephotonsim | 0.9.1 | `vector_focus` |
| wavefrontlab | 0.9.0 | `adaptive_optics`, `slm_calibration` |
| optomechanicaldesigner | 0.9.0 | `lens_cell`, tolerance analysis |
| numpy | 2.5.5 | all calculations |
| scipy | 1.18.1 | one official test and the independent focus calculation |
| cadquery | 2.8.0 | STEP export |

The other entries of `constraints.txt` are required by these, mostly by CadQuery. Licences are listed in [DEPENDENCIES.md](../DEPENDENCIES.md).
The build tool setuptools is not pinned; pip takes the newest version that the packages accept.

To update a version, change it in `constraints.txt`, run `setup.sh` and then `verify.py --full`. For one of the three
libraries, compare the new source with its official release first and then enter its new digest in `LIBRARIES` of `verify.py`.

## Graphical application

```
../.venv/bin/opticalagent-gui --port 8765 --workspace opticalagent_workspace
```

It listens on the loopback address of the container and has no login, so a cloud session cannot offer it to your own browser and must not expose
it. To use it yourself, install it on your computer; see [INSTALL.md](INSTALL.md).

## Private data

Git ignores `opticalagent_workspace/`, `local_catalog/`, `*.local.json` and names that start with `my_` in the top folder. Keep your designs,
component data and results there. The container is temporary: export what you want to keep.
