# Existing-record stratification audit

No new solver runs. Each batch is recomputed separately; saved optimal costs agree.

|Batch|Mode|Solved / 288|Capped mean seconds|
|---|---|---:|---:|
|main|igses|190|6.7376|
|main|path_limit|215|5.2073|
|bound|pair|208|5.7181|
|bound|joint|215|5.2108|
|policy|never|187|6.9466|
|policy|always_eligible|211|5.3853|
|policy|fixed4|204|6.0889|
|policy|coupling|211|5.4063|

See strata.csv for map/scale/delay results and paired.csv for bidirectional gains/losses.
overhead.csv reports observed counters and coverage; missing timeout values are not zero.
Completion plots are descriptive prefixes of the existing 16-second trials, not new time-budget experiments.
Inputs remain correlated by shared map/path; no independent-instance significance claim is made.
strong-pair-48.json and critical-inputs.json freeze the next planned selections without new solver feedback.
