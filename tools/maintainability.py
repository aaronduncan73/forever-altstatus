"""Review Python changes against per-symbol ceilings. See MAINTAINABILITY.md."""
import argparse
import ast
from collections import Counter
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
import sys


ROOT = Path(__file__).resolve().parents[1]
BASELINE = "tools/maintainability.json"
LIMITS = dict(lines=100, module=1000, depth=4, parameters=7, cognitive=15, radon=15,
              C901=15, PLR0912=12, PLR0913=7, PLR0915=50, mi_deficit=0,
              BLE001=0, S110=0, S112=0, B=0)
# How many findings of a rule a function has. Those present when the rule came in are
# recorded in the baseline, so only new code fails.
COUNTED = ("BLE001", "S110", "S112", "B")
ADVISORY = frozenset({"cognitive", "radon", "C901", "mi_deficit"})
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
SCOPES = (*FUNCTION, ast.ClassDef)
CONTROLS = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.Match,
            ast.ExceptHandler)
BLOCKS = (*CONTROLS, ast.Try, ast.TryStar, ast.With, ast.AsyncWith)


def flow(node, depth=0):
    """Local cognitive estimate and maximum block depth, excluding child scopes."""
    if isinstance(node, (*SCOPES, ast.Lambda)):
        return 0, depth
    score = 0
    if isinstance(node, CONTROLS):
        score = 1 + depth
    elif isinstance(node, (ast.BoolOp, ast.Continue, ast.Break)):
        score = 1
    nested = depth + int(isinstance(node, BLOCKS))
    deepest = nested
    for child in ast.iter_child_nodes(node):
        # Python represents elif as an if nested inside the previous else.
        same_level = isinstance(node, ast.If) and isinstance(child, ast.If) and child in node.orelse
        child_score, child_depth = flow(child, depth if same_level else nested)
        score += child_score
        deepest = max(deepest, child_depth)
    return score, deepest


def function_metrics(node, method=False):
    args = node.args
    positional = args.posonlyargs + args.args
    parameters = len(positional) + len(args.kwonlyargs) + bool(args.vararg) + bool(args.kwarg)
    if method and positional and positional[0].arg in ("self", "cls"):
        parameters -= 1
    scores = [flow(stmt) for stmt in node.body]
    return dict(lines=node.end_lineno - node.lineno + 1, parameters=parameters,
                depth=max(depth for _, depth in scores), cognitive=sum(score for score, _ in scores))


def symbols(tree, path):
    """Use qualified names, never shifting line numbers, for saved ceilings."""
    seen = Counter()

    def walk(parent, prefix, method):
        for child in ast.iter_child_nodes(parent):
            if not isinstance(child, SCOPES):
                yield from walk(child, prefix, method)
                continue
            key = prefix + child.name
            seen[key] += 1
            if seen[key] > 1:
                key += f"#{seen[key]}"
            if isinstance(child, FUNCTION):
                yield key, child, method
            yield from walk(child, key + ".", isinstance(child, ast.ClassDef))

    yield from walk(tree, path + "::", False)


def measure(path, scores, locations):
    from radon.metrics import mi_visit
    from radon.visitors import ComplexityVisitor

    source = Path(path).read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=path)
    scores[path] = dict(module=len(source.splitlines()),
                        mi_deficit=max(0, 20 - int(mi_visit(source, multi=True))))
    for key, node, method in symbols(tree, path):
        locations[path, node.lineno] = key
        values = function_metrics(node, method)
        values["radon"] = ComplexityVisitor.from_ast(node).functions[0].complexity
        scores[key] = values


def owner(spans, path, row):
    """The innermost function a line is in, or the file."""
    inside = [(last - first, key) for first, last, key in spans.get(path, ()) if first <= row <= last]
    return min(inside)[1] if inside else path


def ruff(paths, scores, locations):
    command = [
        "ruff", "check", "--isolated", "--no-cache", "--ignore-noqa", "--output-format=json",
        "--select=E9,F,C901,PLR0912,PLR0913,PLR0915," + ",".join(COUNTED), "--ignore=B905",
        "--config=lint.mccabe.max-complexity=15", "--config=lint.pylint.max-args=7",
    ]
    failures, spans = [], {}
    for (path, first), key in locations.items():
        spans.setdefault(path, []).append((first, first + scores[key]["lines"] - 1, key))
    # Keep each invocation below the Windows command-line limit.
    for start in range(0, len(paths), 50):
        result = subprocess.run([*command, "--", *paths[start:start + 50]],
                                stdout=subprocess.PIPE, encoding="utf-8", check=False)
        if result.returncode not in (0, 1):
            raise RuntimeError(f"Ruff exited {result.returncode}")
        for issue in json.loads(result.stdout):
            path = Path(issue["filename"]).relative_to(ROOT).as_posix()
            row = issue["location"]["row"]
            rule, message = issue["code"], issue["message"]
            key = locations.get((path, row))
            counted = next((name for name in COUNTED if name == rule or name == rule[:-3]), None)
            if counted:
                found = scores[owner(spans, path, row)]
                found[counted] = found.get(counted, 0) + 1
                continue
            match = re.search(r"\((\d+) > \d+\)", message)
            if key and rule in LIMITS and match:
                scores[key][rule] = int(match[1])
            else:
                failures.append(f"{path}:{row} {rule} {message}")
    return failures


def xenon_coverage(paths, results):
    """Xenon omits modules containing no scoreable blocks, including empty packages."""
    reports = {Path(key).as_posix(): value for key, value in results.items()}
    missing = []
    for path in paths:
        if path in reports:
            if not isinstance(reports[path], list):
                missing.append(path)
            continue
        # Confirm a genuinely block-free file independently. Never exempt a
        # filename unconditionally, as package initialisers can have functions.
        tree = ast.parse(Path(path).read_text(encoding="utf-8-sig"), filename=path)
        if any(isinstance(node, SCOPES) for node in ast.walk(tree)):
            missing.append(path)
    return [f"Xenon could not analyse {path}" for path in missing]


def xenon(paths):
    from xenon.core import analyze

    # Xenon's harvester accepts .py. The .pyw launcher still gets all other checks.
    paths = [path for path in paths if path.endswith(".py")]
    options = SimpleNamespace(path=paths, exclude="", ignore="", no_assert=False,
                              absolute=None, modules=None, average="B", averagenum=None,
                              paths_in_front=True)
    logger = logging.getLogger("xenon")
    messages = SimpleNamespace(warning=logger.warning, error=logger.warning)
    failures, results = analyze(options, messages)
    return xenon_coverage(paths, results), bool(failures)


def blocking(findings):
    """Filter the historical format as well as today's scores on policy migration."""
    result = {}
    for key, metrics in findings.items():
        firm = {rule: score for rule, score in metrics.items() if rule not in ADVISORY}
        if firm:
            result[key] = firm
    return result


def exceptions(scores):
    output = {}
    for key, metrics in scores.items():
        over = {k: v for k, v in metrics.items() if v > LIMITS[k]}
        if over:
            output[key] = over
    return output


def regressions(current, previous):
    for key, metrics in sorted(current.items()):
        for rule, value in sorted(metrics.items()):
            limit = previous.get(key, {}).get(rule, LIMITS[rule])
            if value > limit:
                yield f"{key} {rule} {value} > {limit}"


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8")


def moved(revision, findings):
    """The ceilings of an older revision, under the paths its files have now. A file that moves keeps its allowance."""
    rows = [row.split("\t") for row in git("-c", "core.quotepath=off", "diff", "--no-ext-diff", "--find-renames", "-l0",
                                           "--diff-filter=R", "--name-status", revision, "--", "*.py", "*.pyw").splitlines()]
    now = {old: new for _, old, new in rows}
    result = {}
    for key, values in findings.items():
        path, mark, name = key.partition("::")
        result[now.get(path, path) + mark + name] = values
    return result


def inherited(revision, local):
    if not revision or revision == "0" * 40:
        return local
    commit = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").strip()
    if not git("ls-tree", "--name-only", commit, "--", BASELINE):
        return local  # first introduction of this check
    return moved(commit, json.loads(git("show", f"{commit}:{BASELINE}")))


def introduced(revision, previous, local):
    """A rule the older revision's checker didn't have starts from the ceilings recorded now."""
    if not revision or revision == "0" * 40:
        return previous
    old = subprocess.run(["git", "show", f"{revision}:tools/maintainability.py"], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, encoding="utf-8", check=False).stdout
    if not old or "COUNTED = " in old:
        return previous
    merged = {key: dict(values) for key, values in previous.items()}
    for key, values in local.items():
        merged.setdefault(key, {}).update({r: n for r, n in values.items() if r in COUNTED})
    return merged


def serialise(data):
    rows = [f"  {json.dumps(key)}: {json.dumps(values, sort_keys=True)}"
            for key, values in sorted(data.items())]
    return "{\n" + ",\n".join(rows) + "\n}\n"


def summary(scores, current, errors, xenon_warning):
    functions = sum("lines" in metrics for metrics in scores.values())
    lines = ["## Python maintainability", "",
             f"{len(scores) - functions} files, {functions} functions, {len(errors)} failures.",
             "", "| Measure | Ceiling | Above ceiling | Policy |", "|---|---:|---:|---|"]
    for rule, threshold in LIMITS.items():
        count = sum(rule in values for values in current.values())
        policy = "Advisory" if rule in ADVISORY else "Enforced"
        lines.append(f"| {rule} | {threshold} | {count} | {policy} |")
    status = "worse than B" if xenon_warning else "B or better"
    lines.extend(["", f"Xenon average (advisory) is {status}"])
    for rule in ("radon", "cognitive"):
        ranked = sorted(((v[rule], k) for k, v in current.items() if rule in v), reverse=True)
        if ranked:
            lines.extend(["", f"Highest {rule} estimates above threshold (advisory)", ""])
            lines.extend(f"- {value} in `{key}`" for value, key in ranked[:5])
    lines.extend(["", "Longest functions", ""])
    lengths = sorted(((v["lines"], k) for k, v in scores.items() if "lines" in v), reverse=True)
    lines.extend(f"- {value} lines in `{key}`" for value, key in lengths[:10])
    return "\n".join(lines) + "\n"


def check(args):
    paths = sorted(set(git("ls-files", "-co", "--exclude-standard", "-z",
                           "--", "*.py", "*.pyw").split("\0")) - {""})
    paths = [path for path in paths if Path(path).is_file()]
    if not paths:
        raise RuntimeError("No Python files found")
    scores, locations = {}, {}
    for path in paths:
        measure(path, scores, locations)
    errors = ruff(paths, scores, locations)
    missing, xenon_warning = xenon(paths)
    errors.extend(missing)
    findings = exceptions(scores)
    current = blocking(findings)
    baseline = Path(BASELINE)
    local = json.loads(baseline.read_text(encoding="utf-8"))
    previous = introduced(args.base, blocking(inherited(args.base, local)), local)
    errors.extend(regressions(current, previous))
    errors.extend(regressions(blocking(local), previous))
    if local != current:
        if args.tighten and not errors:
            baseline.write_text(serialise(current), encoding="utf-8", newline="\n")
        else:
            errors.append("Baseline differs. Fix increases first, then run with --tighten.")
    report = summary(scores, findings, errors, xenon_warning)
    print(report)
    if target := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(report)
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="HEAD", help="compare with the ceilings committed at this revision")
    parser.add_argument("--tighten", action="store_true", help="record improvements only")
    os.chdir(ROOT)
    sys.exit(check(parser.parse_args()))
