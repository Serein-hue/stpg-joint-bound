# STPG Rescheduling Reproduction Package

This package reconstructs the solver, the frozen public benchmark, and the three server comparisons in the manuscript. It includes 4,032 archived trial records, the complete input manifest, two evaluation configurations, a graph validator, and the code used to generate reference graphs. The archived JSONL files retain measured and categorical fields and omit absolute command paths. The execution protocol provides the modes, limits, and trial order.

## Verify the archived results

From this directory, run `python3 replay.py archive`. The command checks the input manifest digest, reconciles trial order and coverage, checks agreement of available verified optimum costs, and prints the pooled results.

| Batch | Configuration | Two-round solves | Mean capped time (s) |
| --- | --- | ---: | ---: |
| Main | Reference IGSES | 190 | 6.738 |
| Main | Joint evaluation with conflict-graph policy | 215 | 5.207 |
| Policy | Joint evaluation at every eligible node | 216 | 5.195 |
| Policy | Joint evaluation at fixed frequency | 208 | 5.845 |
| Policy | Joint evaluation with conflict-graph policy | 215 | 5.211 |
| Bound | Group-profile pairwise greedy bound | 208 | 5.718 |
| Bound | Joint bound | 215 | 5.211 |

Both bound-ablation settings solve 208 inputs at the same verified optimal cost. The joint setting alone solves seven inputs and both settings time out on 73 inputs. Two-round solves require both repetitions to terminate optimally within 16 seconds and pass the graph validator. Mean capped time includes every run, with an unsuccessful run charged 16 seconds.

## Rebuild on Linux

Use Python 3.8 or later, Git with partial clone support, `taskset`, a C++17 compiler, and the [Boost 1.85.0 headers](https://www.boost.org/releases/1.85.0/). The archived control build used GCC 9.4.0 on Ubuntu 20.04 and an Intel Xeon Silver 4214. The build and replay commands may use a different Linux machine. Record its configuration when reporting its timing.

```sh
git -c core.autocrlf=false clone --filter=blob:none --no-checkout \
  https://github.com/DiligentPanda/STPG.git upstream
git -C upstream sparse-checkout set inc src
git -C upstream -c core.autocrlf=false checkout --detach 25fb931eff03f1cce23a22a68ab42b7533f85ab3
python3 replay.py prepare-data upstream inputs
python3 replay.py build upstream /path/to/boost_1_85_0 build
```

`prepare-data` reads the exact Git objects listed in `manifest.json`, with each file checked against its SHA-256. `build` checks the contents of 41 required upstream source files after normalizing CRLF line endings to LF. The package contains the study implementation and retrieves the upstream dependency and public input data from their pinned source. An existing checkout of the same commit and a separate local Boost 1.85.0 installation can be reused.

## Replay and independently validate returned graphs

Run these smoke tests first. Each uses one fixed input from each map. Use an unused output directory for each command.

```sh
python3 replay.py run main inputs build smoke-main --smoke
python3 replay.py run policy inputs build smoke-policy --smoke
python3 replay.py run bound inputs build smoke-bound --smoke
```

Remove `--smoke` and choose a new output directory to replay all 288 inputs for that batch. The runner uses the archived batch order, alternates the order across repetitions, pins solver processes to one available CPU, and enforces the 16-second process deadline and 8 GiB address-space ceiling. An explicit `--cpu 0` matches the archive when core 0 is available. Reference generation and independent validation happen outside the timed region. Runtime and near-cutoff outcomes depend on the machine and its load.

For each case, the runner generates a reference graph from the public input and validates the returned graph against fixed dependencies, permitted switch directions, consistent group orientations, acyclicity, and longest-path costs. `complete.json`, stdout, stderr, and the per-run verification record are saved in the output directory. The replay also checks an available archived verified optimum against each newly verified optimal result. The archived JSONL contains the original validation records. Original server-side graph JSON files are retained separately from the package.
