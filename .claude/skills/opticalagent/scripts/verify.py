"""Verify the installed OpticalAgent. Prints PASS or FAIL per check; the exit code is 1 if a check fails.

    python verify.py               quick check: packages, sources, engines, simulation, STEP, commands, application
    python verify.py --full        also the official tests of this repository
    python verify.py --json FILE   also write the results to FILE

Run it with the Python of the environment that setup.sh made. It calls the installed engines and changes nothing in them.
"""
import argparse
import hashlib
import importlib
import importlib.metadata as metadata
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[2]
ENGINES = {"adaptive_optics", "beam_expander", "lens_cell", "relay_search", "scan_microscope", "scan_tolerance",
           "slm_calibration", "vector_focus"}
ENV = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"}
# Digest of the Python files of each library, from the source archives of the pinned versions on PyPI (see tree_digest).
LIBRARIES = {
    "threephotonsim": "fdbb9e3d4c51306a0ee26a377f54857eef2bd4f39eed6f1987e3bc13f18e9965",
    "wavefrontlab": "5ed19eca2496362a881b50d2adbfe81a65785b481b095d4ff3871eaabfe57bd5",
    "optomechanicaldesigner": "549b095fcda25a4096d3fe3be5d725bda290332bcadae0ace63d916684b414c7",
}
RTOL = 1e-9                    # results recorded on Windows differ here by rounding, about 1e-14
results = []


def check(name, fn):
    t = time.time()
    try:
        ok, evidence = True, fn()
    except Exception as exc:
        ok, evidence = False, f"{type(exc).__name__}: {exc}"
    results.append({"check": name, "pass": ok, "evidence": evidence, "seconds": round(time.time() - t, 2)})
    return ok


def need(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*args, cwd=None):
    p = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=ENV, cwd=cwd, timeout=600)
    need(p.returncode == 0, f"exit code {p.returncode}: {(p.stderr or p.stdout).strip()[-300:]}")
    return p.stdout


def largest_difference(a, b, path=""):
    """Largest relative difference of two results; raises if they differ in structure or in anything but numbers."""
    if isinstance(a, dict) and isinstance(b, dict):
        need(a.keys() == b.keys(), f"different keys at {path or '/'}")
        return max((largest_difference(a[k], b[k], f"{path}/{k}") for k in a), default=0.0)
    if isinstance(a, list) and isinstance(b, list):
        need(len(a) == len(b), f"different length at {path}")
        return max((largest_difference(x, y, f"{path}/{i}") for i, (x, y) in enumerate(zip(a, b))), default=0.0)
    if a == b:
        return 0.0
    need(all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b)), f"{a!r} != {b!r} at {path}")
    need(math.isclose(a, b, rel_tol=RTOL, abs_tol=1e-12), f"{a!r} != {b!r} at {path}")
    return abs(a - b) / max(abs(a), abs(b))


def packages():
    pins = dict(re.findall(r"^([\w.-]+)==(\S+)$", (SKILL / "constraints.txt").read_text(), re.M))
    wrong = []
    for name, version in pins.items():
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            have = "missing"
        if have != version:
            wrong.append(f"{name} {have}, pinned {version}")
    need(not wrong, "; ".join(wrong))
    names = ["numpy", "scipy", "cadquery", "opticalagent_core", "threephotonsim", "wavefrontlab",
             "optomechanicaldesigner", "opticalagent"]
    for n in names:
        importlib.import_module(n)
    run("-m", "pip", "check")
    return ", ".join(f"{n} {metadata.version(n)}" for n in names) + f"; {len(pins)} pins match"


def tree_digest(folder):
    h = hashlib.sha256()
    for f in sorted(folder.rglob("*.py"), key=lambda f: f.relative_to(folder).as_posix()):
        h.update(f.relative_to(folder).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def sources():
    count = 0
    for name, folder in (("opticalagent", REPO / "src"), ("opticalagent_core", REPO / "packages/opticalagent-core/src")):
        installed = Path(importlib.import_module(name).__file__).parent
        need(REPO not in installed.parents, f"{name} runs from the checkout, not from the environment")
        for f in (folder / name).rglob("*.py"):
            g = installed / f.relative_to(folder / name)
            need(g.is_file() and g.read_bytes() == f.read_bytes(), f"installed {name}/{f.relative_to(folder / name)} differs")
            count += 1
    for name, digest in LIBRARIES.items():
        have = tree_digest(Path(importlib.import_module(name).__file__).parent)
        need(have == digest, f"{name} differs from the pinned release, digest {have}")
    return f"{count} files equal the checkout; {len(LIBRARIES)} libraries equal their official releases"


def engine_list():
    from opticalagent.app.registry import default_registry
    listed = {l.split()[0]: l.split()[1] for l in run("-m", "opticalagent", "engines").splitlines() if l.strip()}
    need(ENGINES <= {k for k, v in listed.items() if v == "available"}, f"not all available: {listed}")
    need(set(default_registry(load_extensions=False).engines) >= ENGINES, "registry incomplete")
    return f"{len(ENGINES)} engines available"


def reference(folder):
    from opticalagent.app.registry import default_registry
    from opticalagent_core.runs import execute
    reg = default_registry(load_extensions=False)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    inputs = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))["inputs"]
    out = json.loads(json.dumps(execute(reg, manifest["engine"], inputs)["outputs"]))
    diff = largest_difference(json.loads((folder / "outputs.json").read_text(encoding="utf-8")), out)
    return f"stored result reproduced, largest relative difference {diff:.1e}"


def beam_expander():
    """Compare the engine with the ray matrix of the lens pair, written here without OpticalAgent."""
    import numpy as np
    out = json.loads(run("-m", "opticalagent", "run", "beam_expander", "--set", "wavelength_nm=1030",
                         "input_diameter_mm=3", "output_diameter_mm=12"))
    worst = 0.0
    for c in out["candidates"]:
        lens = lambda f: np.array([[1, 0], [-1 / f, 1]])
        (A, B), (C, D) = lens(c["f2_mm"]) @ np.array([[1, c["spacing_mm"]], [0, 1]]) @ lens(c["f1_mm"])
        q = 1j * math.pi * 1.5 ** 2 / 1030e-6
        w = math.sqrt(-1030e-6 / (math.pi * ((C * q + D) / (A * q + B)).imag))
        worst = max(worst, abs(2 * w / c["output_diameter_mm"] - 1))
    need(out["candidates"] and worst < 1e-9, f"relative deviation {worst:.1e}")
    return f"{len(out['candidates'])} designs agree with an independent ray matrix, largest deviation {worst:.1e}"


def vector_focus():
    """Compare the engine with the Richards-Wolf integrals in Bessel form, written here without OpticalAgent."""
    import numpy as np
    from scipy.optimize import brentq
    from scipy.special import jv
    lam, NA, n, fill = 1.3, 1.05, 1.333, 0.8
    out = json.loads(run("-m", "opticalagent", "run", "vector_focus", "--set", f"wavelength_nm={1e3 * lam:g}", f"NA={NA}",
                         f"n_medium={n}", f"pupil_fill={fill}", "polarization=x"))
    k, a = 2 * math.pi * n / lam, math.asin(NA / n)
    x, w = np.polynomial.legendre.leggauss(400)
    t, w = a * (x + 1) / 2, w * a / 2
    s, c = np.sin(t), np.cos(t)
    g = np.exp(-(s / math.sin(a) / fill) ** 2) * np.sqrt(c) * s * w

    def integrals(r, z):
        e = np.exp(1j * k * z * c)
        return [(g * m * jv(i, k * r * s) * e).sum() for i, m in ((0, 1 + c), (1, s), (2, 1 - c))]

    def on_x(r):
        i0, i1, i2 = integrals(r, 0)
        return abs(i0 + i2) ** 2 + 4 * abs(i1) ** 2

    def on_y(r):
        i0, _, i2 = integrals(r, 0)
        return abs(i0 - i2) ** 2

    worst, peak = 0.0, on_x(0)
    for m in (1, 2, 3):
        for axis, f, end in (("x", on_x, 0.8), ("y", on_y, 0.6), ("z", lambda z: abs(integrals(0, z)[0]) ** 2, 2.2)):
            width = 2 * brentq(lambda r: (f(r) / peak) ** m - 0.5, 0, end)
            worst = max(worst, abs(out[f"{m}P"][f"fwhm_{axis}_um"] / width - 1))
    need(worst < 2e-3, f"relative deviation {worst:.1e}")
    return f"9 focus widths agree with an independent integral, largest deviation {worst:.1e}"


def step_export():
    from optomechanicaldesigner.lenscell import LensCell, export_step
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "cell.step"
        export_step(LensCell(25.4), f)
        need(f.read_text(errors="replace").startswith("ISO-10303-21"), "not a STEP file")
        return f"lens cell written, {f.stat().st_size} bytes"


def commands():
    ex = REPO / "examples"
    for kind, case in (("diagnosis", "microscope_two_faults"), ("redesign", "expander_two_faults")):
        out = run("-m", f"opticalagent.{kind}", ex / kind / f"{case}.json")
        need(out.split() == (ex / kind / f"{case}.txt").read_text(encoding="utf-8").split(), f"{kind}: report differs")
    need("syn:" in run("-m", "opticalagent.components", "list"), "components: nothing listed")
    out = run("-m", "opticalagent.selection", "4x beam expander at 1064 nm, 2 mm input beam, at most 300 mm long")
    need("verified" in out, "selection: nothing verified")
    out = json.loads(run("-m", "opticalagent.assistant", "replay", ex / "design/1_beam_expander"))
    need(out["ok"], "assistant: replay differs")
    return "diagnosis, redesign, components, selection and assistant replay"


def application():
    """Start the application on a free port of the loopback address, load it, and check that it refuses a foreign host name."""
    from opticalagent.gui.server import serve
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with tempfile.TemporaryDirectory() as d:
        httpd, _, url = serve(0, Path(d))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            need(httpd.server_address[0] == "127.0.0.1", "not on the loopback address")
            with opener.open(url, timeout=20) as r:
                need(r.status == 200 and b"<title>OpticalAgent</title>" in r.read(), "unexpected page")
            try:
                opener.open(urllib.request.Request(url, headers={"Host": "example.com"}), timeout=20)
            except urllib.error.HTTPError as e:
                need(e.code == 403, f"foreign host name: {e.code}")
            else:
                raise AssertionError("a foreign host name was accepted")
        finally:
            httpd.shutdown()
            httpd.server_close()
    return "page loads on 127.0.0.1; foreign host name refused (403)"


def official_tests(folder, pattern):
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", pattern], cwd=folder, env=ENV,
                       capture_output=True, text=True, timeout=600)
    m = re.search(r"^Ran (\d+) tests?", p.stderr, re.M)
    need(p.returncode == 0 and m and int(m.group(1)) > 0, p.stderr.strip()[-400:])
    return f"{m.group(1)} tests, {p.stderr.strip().splitlines()[-1]}"


def main():
    ap = argparse.ArgumentParser(description="Verify the installed OpticalAgent.")
    ap.add_argument("--full", action="store_true", help="also run the official tests of this repository")
    ap.add_argument("--json", type=Path, help="write the results to this file")
    a = ap.parse_args()

    jobs = [("packages", packages), ("sources", sources), ("engines", engine_list)]
    jobs += [(f"reference {f.name.rsplit('_', 1)[0]}", lambda f=f: reference(f))
             for f in sorted((REPO / "examples/results").iterdir()) if f.is_dir()]
    jobs += [("simulation beam_expander", beam_expander), ("simulation vector_focus", vector_focus),
             ("STEP export", step_export), ("commands", commands), ("application", application)]
    for name, fn in jobs:
        check(name, fn)
    if a.full:
        core = REPO / "packages/opticalagent-core"
        tests = [(REPO, f.name) for f in sorted((REPO / "tests").glob("test_*.py"))]
        tests += [(core, f.name) for f in sorted((core / "tests").glob("test_*.py"))]
        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            list(pool.map(lambda t: check(f"tests {t[0].name}/{t[1]}", lambda: official_tests(*t)), tests))

    for r in results:
        print("PASS" if r["pass"] else "FAIL", f"{r['check']}: {r['evidence']} ({r['seconds']:g} s)")
    failed = sum(not r["pass"] for r in results)
    print(f"{'FAIL' if failed else 'PASS'}: {len(results) - failed} of {len(results)} checks passed, Python {sys.version.split()[0]}")
    if a.json:
        a.json.write_text(json.dumps({"python": sys.version.split()[0], "results": results}, indent=1) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
