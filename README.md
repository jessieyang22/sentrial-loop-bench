# sentrial-loop-bench

A small, open benchmark of rule-based "agent is looping" detectors, scored on 13,340 real public agent trajectories that have a ground-truth outcome.

It is an independent side project built as a proxy for the problem [Sentrial](https://sentrial.com) works on. It is not affiliated with Sentrial. It uses public data only: no paid APIs, no logins, no scraping.

## What Sentrial does

Sentrial (YC Winter 2026, San Francisco) is monitoring for AI agents in production. Its site describes session tracing (prompts, tool calls, responses, latency and token cost at every step), signals that flag problems such as repeated tool calls, hallucinations and tool failures, and experiments that turn real sessions into test cases. It has Python and TypeScript SDKs and is OpenTelemetry native.

Sources: [sentrial.com](https://sentrial.com) and [ycombinator.com/companies/sentrial](https://www.ycombinator.com/companies/sentrial).

## The problem

A monitoring product has to say "this session is stuck" without a human reading it, and a team has to decide how aggressive that signal should be. Two costs pull against each other. A looping agent burns tokens for nothing. A false alarm kills or flags a run that was about to succeed. To tune that trade-off you need sessions with known outcomes. Production sessions rarely have them, so a public set with labels is a useful place to measure a detector before pointing it at live traffic.

## What I built

A Python package in `src/`.

1. `fetch.py` downloads two shards of [nebius/SWE-agent-trajectories](https://huggingface.co/datasets/nebius/SWE-agent-trajectories) (CC-BY-4.0), 80,036 trajectories in total of which I use the first 13,340. Each is an SWE-agent run (mostly Llama 70B) on a GitHub issue. The label `target` says whether the patch passed the hidden tests.
2. `loops.py` turns a trajectory into steps (the command in the agent's fenced code block plus the observation that came back) and runs four detectors. All thresholds are in the file.
   - `repeat_3`: the same command three times in a row.
   - `pingpong_3`: A, B, A, B, A, B.
   - `same_obs_4`: the environment returns an identical observation four times in a row.
   - `repeat_error_3`: the same error-looking observation line three times inside a six-step window.
3. `analyze.py` scores each detector against the outcome label and runs a length-controlled check.
4. `tests/` has unit tests for each detector (6 tests).

## How to run

```bash
pip install -r requirements.txt
./run.sh        # tests, download 2 shards (about 180 MB, gitignored), analysis
```

Outputs are in `results/`: `detector_summary.csv`, `prefix_test.csv`, `by_length_bucket.csv`, `by_exit_status.csv`, `by_model.csv`, `per_trajectory.csv`, and the console log `run_output.txt`.

## Results

13,340 trajectories, 17.8% resolved, median 17 steps. Models: Llama 70B (12,222), 8B (862), 405B (256).

### Raw detector scores

| Detector | Runs flagged | Resolved if flagged | Resolved if not | Share of failures caught |
|---|---|---|---|---|
| repeat_3 | 1,979 (14.8%) | 5.4% | 20.0% | 17.1% |
| pingpong_3 | 621 (4.7%) | 3.2% | 18.6% | 5.5% |
| same_obs_4 | 1,106 (8.3%) | 3.5% | 19.1% | 9.7% |
| repeat_error_3 | 3,534 (26.5%) | 10.1% | 20.7% | 29.0% |
| any of the four | 4,609 (34.6%) | 9.0% | 22.5% | 38.3% |

If a run were killed at the first signal, it would have saved 36% of the steps taken in failed runs, and would have killed 17.4% of the runs that went on to resolve.

Read alone, that looks good. It is mostly a length effect, because long runs both hit more loop patterns and fail more.

### The length-controlled check

Among runs of 20 or more steps (n = 5,849), the resolve rate is 7.7% for flagged and 7.2% for unflagged. No difference. Splitting by length:

| Run length (steps) | Unflagged resolved | Flagged resolved |
|---|---|---|
| 10 or fewer | 26.9% (n = 3,185) | 5.3% (n = 114) |
| 11 to 20 | 27.5% (n = 3,599) | 15.5% (n = 857) |
| 21 to 30 | 11.3% (n = 796) | 11.8% (n = 1,081) |
| 31 to 40 | 4.2% (n = 409) | 6.8% (n = 1,015) |
| 41 to 60 | 2.8% (n = 399) | 4.4% (n = 988) |
| over 60 | 1.5% (n = 342) | 6.1% (n = 554) |

### A test that uses no future information

For each cut step c, take runs that are still going after step c and ask whether a signal fired by step c predicts the outcome.

| Cut step | Runs still going | Flagged | Resolved if flagged | Resolved if not |
|---|---|---|---|---|
| 10 | 10,040 | 1,854 | 9.7% | 16.3% |
| 15 | 7,198 | 2,753 | 9.9% | 10.0% |
| 20 | 5,584 | 2,944 | 8.0% | 6.1% |
| 30 | 3,707 | 2,378 | 5.9% | 2.9% |

### Single best finding

A loop signal in the first 10 to 20 steps is a real warning: runs that loop early resolve at about half the rate of runs that do not (5.3% against 26.9% for runs of 10 steps or fewer). After roughly step 15 the signal carries no information in this data, and later it points the wrong way. Long runs of this agent keep repeating commands and still sometimes land a fix. So a "repeated tool calls" flag is better as an early alert than as a reason to stop a run that is already deep into a session. The headline numbers (38% of failures caught) mostly reflect run length, and the length control removes that effect.

## Limits

- These are SWE-agent coding sessions from open Llama models, not production customer-support or voice agents. The right thresholds for other agents will differ.
- Only 13,340 of the 80,036 trajectories are used. Nothing here depends on the shards chosen, but I did not check the rest.
- The commands come from the first fenced code block of each agent message. Messages with no code block count as no command.
- `target` is the dataset's own test-based label. A run that did not resolve may still have produced a reasonable patch.
- The error-line detector uses a short keyword list (error, usage, no matches, not found, invalid, failed, traceback). That list was written by me before looking at results and I did not tune it.
- No second person reviewed the numbers.

## How it could plug into Sentrial

The four detectors only need an ordered list of tool calls and tool results per session, which is what an OpenTelemetry trace of an agent already holds. `steps_from_trajectory` is the only dataset-specific piece. A team could use the length-bucket table as a template for checking any "repeated tool calls" signal against its own labeled sessions, and use the prefix test to choose how early a signal should be allowed to trigger an alert or a cut-off. Sentrial's own signals are richer than these four rules, so this is a way to check a baseline, not a replacement.

## Data and license

Trajectories: nebius/SWE-agent-trajectories, CC-BY-4.0, Nebius. Raw data is not redistributed here. `results/per_trajectory.csv` holds only instance ids, model names, outcome and detector step indices.

Code is MIT-style, use it freely.
