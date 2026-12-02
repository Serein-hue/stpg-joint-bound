"""Check the archived experiments and rebuild or replay the frozen STPG test."""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import mean, median
import subprocess
import time

import validate_graph


ROOT = Path(__file__).resolve().parent
PROTOCOL = json.loads((ROOT / "protocol.json").read_bytes())
MANIFEST = json.loads((ROOT / "manifest.json").read_bytes())
CASES = {case["case_id"]: case for case in MANIFEST["cases"]}
BATCHES = PROTOCOL["batches"]
CPU_LIMIT_SECONDS = PROTOCOL["seconds"]
MEMORY_GIB = PROTOCOL["gib"]
AUTHOR_FILES = ("graph/generate_graph.cpp", "graph/graph.cpp", "Algorithm/graph_algo.cpp", "util/Timer.cpp")
SOLVER_FILES = ("search_runner.cpp", "Astar_search.cpp", "heuristic_observed.cpp")
OPTIMAL = {"optimal_terminal", "optimal_exhausted"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_package():
    expected = json.loads((ROOT / "package-sha256.json").read_bytes())
    for name, sha in expected.items():
        if digest(ROOT / name) != sha:
            raise ValueError(f"Package file SHA-256 differs: {name}")


def input_files():
    if digest(ROOT / "manifest.json") != PROTOCOL["manifest_sha256"]:
        raise ValueError("The frozen manifest digest differs")
    if len(CASES) != 288:
        raise ValueError("The manifest must describe 288 unique inputs")
    files = {}
    for case in CASES.values():
        for kind in ("path", "input"):
            name = case[kind]
            expected = case[kind + "_git_blob"], case[kind + "_sha256"]
            if files.setdefault(name, expected) != expected:
                raise ValueError(f"Conflicting input provenance for {name}")
    return files


def prepare_data(repo, output):
    files = input_files()
    git = ["git", "-C", str(repo)]
    if subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip() != PROTOCOL["author_commit"]:
        raise ValueError("Check out the pinned upstream commit first")
    tree = subprocess.check_output(git + ["ls-tree", "-r", "HEAD", "data/benchmark"], text=True)
    objects = {name: header.split()[2] for header, name in (line.split("\t", 1) for line in tree.splitlines())}
    for name, (oid, _) in files.items():
        if objects.get(name) != oid:
            raise ValueError(f"Pinned Git tree does not contain {name}")

    ids = sorted({oid for oid, _ in files.values()})
    requests = ("\n".join(ids) + "\n").encode("ascii")
    probe = subprocess.check_output(git + ["cat-file", "--batch-check"], input=requests,
                                    env=dict(os.environ, GIT_NO_LAZY_FETCH="1"))
    missing = [line.split()[0] for line in probe.splitlines() if line.endswith(b" missing")]
    if missing:
        subprocess.run(git + ["-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "--no-tags",
                             "--no-write-fetch-head", "--filter=blob:none", "--stdin", "origin"],
                       input=b"\n".join(missing) + b"\n", check=True)
    payload = io.BytesIO(subprocess.check_output(git + ["cat-file", "--batch"], input=requests))
    blobs = {}
    for oid in ids:
        got, kind, size = payload.readline().split()
        if got.decode("ascii") != oid or kind != b"blob":
            raise ValueError(f"Expected a blob for {oid}")
        blobs[oid] = payload.read(int(size))
        if payload.read(1) != b"\n":
            raise ValueError(f"Truncated blob {oid}")
    output.mkdir(parents=True)
    for name, (oid, expected) in files.items():
        blob = blobs[oid]
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError(f"Frozen SHA-256 differs for {name}")
        dest = output / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
    print(f"Prepared {len(files)} verified benchmark files in {output}")


def verify_upstream(author, boost):
    expected = json.loads((ROOT / "upstream-source-sha256.json").read_bytes())
    for name, hashes in expected.items():
        source = (author / name).read_bytes()
        normalized = hashlib.sha256(source.replace(b"\r\n", b"\n")).hexdigest()
        if normalized != hashes["lf_sha256"]:
            raise ValueError(f"Upstream source differs: {name}")
    version_header = (boost / "boost" / "version.hpp").read_text(encoding="utf-8")
    if '#define BOOST_LIB_VERSION "1_85"' not in version_header:
        raise ValueError("The Boost directory must contain version 1.85.0")


def build(author, boost, output, compiler):
    verify_upstream(author, boost)
    output.mkdir(parents=True)
    common = ROOT / "source" / "common"
    control = output / "control-source"
    shutil.copytree(common, control)
    shutil.copyfile(ROOT / "source" / "pair-joint" / "indexed_kernel.h", control / "indexed_kernel.h")
    shared_src = [str(author / "src" / name) for name in AUTHOR_FILES]
    commands = []
    for binary, directory, entry in (
        ("reference", common, [ROOT / "source" / "reference_generator.cpp"]),
        ("search-main", common, [common / name for name in SOLVER_FILES]),
        ("search-control", control, [control / name for name in SOLVER_FILES]),
    ):
        command = [compiler, *PROTOCOL["optimization"], "-I" + str(directory), "-I" + str(author / "inc"),
                   "-I" + str(boost), *map(str, entry), *shared_src, "-o", str(output / binary)]
        commands.append(command)
        with (output / f"{binary}.log").open("wb") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=480)
        if result.returncode:
            raise RuntimeError(f"Build failed. See {output / (binary + '.log')}")
        print(f"Built {binary}", flush=True)
    metadata = {"compiler": subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
                "commands": commands, "sha256": {binary: digest(output / binary) for binary in
                                                ("reference", "search-main", "search-control")}}
    (output / "build.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def ordered_modes(batch, position):
    modes = BATCHES[batch]["mode_order"]
    offset = position % len(modes) if batch != "main" else 0
    order = modes[offset:] + modes[:offset]
    return order, order[::-1]


def archive_rows(batch):
    with gzip.open(ROOT / "archived" / f"{batch}.jsonl.gz", "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def checked_cost(known, row):
    if row["status"] == "optimal":
        if not row["validation"]["valid"] or row["elapsed"] > CPU_LIMIT_SECONDS:
            raise ValueError(f"Invalid optimal result: {row['case_id']}")
        if known.setdefault(row["case_id"], row["cost"]) != row["cost"]:
            raise ValueError(f"Inconsistent verified cost: {row['case_id']}")


def summarize(rows, modes, ids, seconds):
    trials = defaultdict(dict)
    for row in rows:
        trials[row["case_id"]][row["mode"], row["repeat"]] = row
    result = {}
    for mode in modes:
        grouped = [[trials[case_id][mode, r] for r in (1, 2)] for case_id in ids]
        runs = [run for group in grouped for run in group]
        result[mode] = {"solved_both": sum(all(r["status"] == "optimal" for r in group) for group in grouped),
                        "status_counts": dict(Counter(r["status"] for r in runs)),
                        "mean_capped_seconds": mean(r["elapsed"] if r["status"] == "optimal" else seconds for r in runs)}
    if modes == ["pair", "joint"]:
        categories = Counter()
        ratios = []
        expansions = {"pair": 0, "joint": 0}
        for case_id in ids:
            a, b = ([trials[case_id][name, rep] for rep in (1, 2)] for name in modes)
            case_status = tuple(all(r["status"] == "optimal" for r in xs) for xs in (a, b))
            categories[{(True, True): "both", (True, False): "pair_only",
                        (False, True): "joint_only", (False, False): "neither"}[case_status]] += 1
            if case_status == (True, True):
                ratios.append(mean(r["elapsed"] for r in b) / mean(r["elapsed"] for r in a))
                for name, rs in zip(modes, (a, b)):
                    expansions[name] += sum(r["stats"]["explored_node"] for r in rs)
        result["paired"] = {"outcomes": dict(categories), "common_median_wall_ratio": median(ratios) if ratios else None,
                            "common_expansions": expansions}
    return result


def verify_archive():
    input_files()
    known = {}
    summary = {}
    for batch, settings in BATCHES.items():
        ids = settings["trial_order"]
        if len(ids) != 288 or set(ids) != CASES.keys():
            raise ValueError(f"Invalid frozen order in {batch}")
        planned = [(case_id, mode, rep) for i, case_id in enumerate(ids)
                   for rep, order in enumerate(ordered_modes(batch, i), 1) for mode in order]
        rows = archive_rows(batch)
        observed = [(r["case_id"], r["mode"], r["repeat"]) for r in rows]
        if planned != observed:
            raise ValueError(f"Archived run order or coverage differs in {batch}")
        for row in rows:
            checked_cost(known, row)
        summary[batch] = summarize(rows, settings["mode_order"], ids, CPU_LIMIT_SECONDS)
    return known, summary


def limited_process(command, directory, env, limit_seconds):
    import resource

    def restrict():
        ceiling = MEMORY_GIB * 2**30
        resource.setrlimit(resource.RLIMIT_AS, (ceiling, ceiling))

    with (directory / "stdout.txt").open("wb") as stdout, (directory / "stderr.txt").open("wb") as stderr:
        start = time.monotonic()
        with subprocess.Popen(command, cwd=directory, env=env, stdout=stdout, stderr=stderr, preexec_fn=restrict) as process:
            try:
                process.wait(timeout=max(0, limit_seconds - (time.monotonic() - start)))
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                return process.returncode, time.monotonic() - start, True
    elapsed = time.monotonic() - start
    return process.returncode, elapsed, elapsed > limit_seconds


def generate_reference(case, directory, binary, cpu, env):
    directory.mkdir(parents=True)
    source = directory / "input.json"
    source.write_text(json.dumps({"cases": [case]}), encoding="utf-8")
    code, _, timeout = limited_process(["taskset", "-c", str(cpu), str(binary), str(source), str(directory)],
                                       directory, env, 120)
    if code or timeout:
        raise RuntimeError(f"Reference generator failed. See {directory}")
    (directory / "0.json").rename(directory / "graphs.json")


def run_trial(case, folder, binary, mode, repeat, cpu, env):
    folder.mkdir(parents=True)
    command = ["taskset", "-c", str(cpu), str(binary), case["path"], case["input"], str(CPU_LIMIT_SECONDS)]
    code, elapsed, timeout = limited_process(command, folder, env, CPU_LIMIT_SECONDS)
    row = dict(case_id=case["case_id"], mode=mode, repeat=repeat, exit=code, elapsed=elapsed)
    if timeout or code:
        return dict(row, status="watchdog" if timeout else "solver_timeout_or_failure" if code == 3 else "process_error")
    values = dict(line.split("=", 1) for line in (folder / "stdout.txt").read_text(errors="replace").splitlines() if "=" in line)
    try:
        row["termination"], row["cost"] = values["termination"], float(values["cost"])
        row["validation"] = validate_graph.validate(folder / "complete.json", case["case_id"], row["cost"])
        for field in ("stats", "pilot_stats", "joint_stats", "cut_stats", "lazy_stats", "index_stats", "profile_filter", "policy_stats"):
            row[field] = json.loads(values[field])
    except (AssertionError, OSError, ValueError, KeyError, TypeError) as error:
        return dict(row, status="validation_error", detail=repr(error))
    status = "optimal" if row["termination"] in OPTIMAL else "timeout_feasible" if row["termination"] == "timeout_feasible" else "unknown"
    return dict(row, status=status)


def replay(batch, data, build_dir, output, smoke, cpu):
    if not __debug__:
        raise ValueError("Run Python without -O so that graph validation assertions remain enabled")
    if platform.system() != "Linux":
        raise RuntimeError("Timed replay uses Linux taskset and process memory limits")
    valid_cores = os.sched_getaffinity(0)
    cpu = min(valid_cores) if cpu is None else cpu
    if cpu not in valid_cores:
        raise ValueError(f"CPU {cpu} is unavailable in the inherited affinity")
    for name, (_, sha) in input_files().items():
        if digest(data / name) != sha:
            raise ValueError(f"Frozen input SHA-256 differs: {name}")
    known, _ = verify_archive()
    metadata = json.loads((build_dir / "build.json").read_bytes())
    for name, sha in metadata["sha256"].items():
        if digest(build_dir / name) != sha:
            raise ValueError(f"Built executable SHA-256 differs: {name}")
    settings = BATCHES[batch]
    binary = build_dir / ("search-control" if batch == "bound" else "search-main")
    reference = build_dir / "reference"
    ids = PROTOCOL["smoke_cases"] if smoke else settings["trial_order"]
    output.mkdir(parents=True)
    (output / "protocol.json").write_text(json.dumps({"batch": batch, "smoke": smoke, "ids": ids, "cpu": cpu,
        "kernel": platform.release(), "build": metadata, "modes": settings["modes"], "seconds": CPU_LIMIT_SECONDS,
        "memory_gib": MEMORY_GIB}, indent=2) + "\n", encoding="utf-8")
    validate_graph.q = output / "references"
    env = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
    rows = []
    with (output / "trials.jsonl").open("x", encoding="utf-8", buffering=1) as stream:
        for case_id in ids:
            c = CASES[case_id]
            case = dict(c, path=str(data / c["path"]), input=str(data / c["input"]))
            generate_reference(case, validate_graph.q / case_id, reference, cpu, env)
            for rep, order in enumerate(ordered_modes(batch, settings["trial_order"].index(case_id)), 1):
                for mode in order:
                    run_env = dict(env, **settings["common_env"], **settings["modes"][mode])
                    trial_dir = output / "trials" / case_id / f"r{rep}-{mode}"
                    row = run_trial(case, trial_dir, binary, mode, rep, cpu, run_env)
                    stream.write(json.dumps(row) + "\n")
                    rows.append(row)
                    if row["status"] in {"validation_error", "process_error", "unknown"}:
                        raise RuntimeError(f"Unexpected solver result for {case_id}/{mode}. See {trial_dir}")
                    checked_cost(known, row)
                    if mode == "pair" and row.get("joint_stats"):
                        if row["joint_stats"]["exact_calls"] or row["joint_stats"]["budget_calls"]:
                            raise ValueError(f"Pairwise control invoked the joint evaluator: {case_id}")
            print(f"{batch}: completed {case_id}", flush=True)
    if smoke and any(row["status"] != "optimal" for row in rows):
        raise RuntimeError("Smoke validation requires every returned case to be optimal")
    summary = summarize(rows, settings["mode_order"], ids, CPU_LIMIT_SECONDS)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("archive")
    data_args = sub.add_parser("prepare-data")
    data_args.add_argument("repo", type=Path)
    data_args.add_argument("output", type=Path)
    build_args = sub.add_parser("build")
    for arg in ("author", "boost", "output"):
        build_args.add_argument(arg, type=Path)
    build_args.add_argument("--compiler", default="g++")
    run_args = sub.add_parser("run")
    run_args.add_argument("batch", choices=BATCHES)
    for arg in ("data", "build", "output"):
        run_args.add_argument(arg, type=Path)
    run_args.add_argument("--smoke", action="store_true")
    run_args.add_argument("--cpu", type=int)
    args = parser.parse_args()
    verify_package()
    if args.action == "archive":
        _, result = verify_archive()
        print(json.dumps(result, indent=2))
    elif args.action == "prepare-data":
        prepare_data(args.repo.resolve(), args.output.resolve())
    elif args.action == "build":
        build(args.author.resolve(), args.boost.resolve(), args.output.resolve(), args.compiler)
    elif args.action == "run":
        replay(args.batch, args.data.resolve(), args.build.resolve(), args.output.resolve(), args.smoke, args.cpu)


if __name__ == "__main__":
    main()
