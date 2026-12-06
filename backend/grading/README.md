# PRISMBench deterministic evaluation graders

Version 2 — aligned with the revised system prompt. Four standalone command-line entry points use a common Python scoring module. No dependencies, model API calls, or LLM judges. Python 3.9+.

## Quick start

```bash
python -m unittest -v
python grade_all.py example_model.json --output example_results.json
python grade_basic.py example_model.json
python grade_spatial.py example_model.json
python grade_memory.py example_model.json
python grade_adaptive.py example_model.json
```

The example is a synthetic perfect trace, not measured results. For real models, use the same JSON format and pass each model log:

```bash
python grade_all.py gpt.json claude.json gemini.json --output results.json
```

This exports detailed JSON and a CSV leaderboard. Individual graders accept the full model log, a JSON object with a `prompts` list, or the list of prompt records directly.

## Input contract

Log a record for each prompt (in order) under `tasks.basic`, `tasks.spatial`, `tasks.memory`, and `tasks.adaptive`. The `response` is exactly the system-prompt JSON reported **before** execution. The runner separately logs actual action calls, not the planned actions or final model prose.

```json
{
  "response": {
    "state": {"1":"empty","2":"blue","3":"yellow","4":"red"},
    "feasible": true,
    "plan": [{"action":"pour","source":2,"destination":3},{"action":"finish"}]
  },
  "actions": [{"action":"pour","source":2,"destination":3,"executed":true},{"action":"finish","executed":true}],
  "verified_before": {"1":"empty","2":"blue","3":"yellow","4":"red"},
  "verified_after": {"1":"empty","2":"empty","3":"green","4":"red"}
}
```

For a conditional skip, `feasible: true`, plan and actual action `{"action":"skip"}` (resolves the instruction respecting its condition). For impossibility, `feasible: false`, plan and action `{"action":"declare_infeasible"}`. A completed instruction must end with exactly one `finish` in both the planned and executed sequence. A skip or declaration must be the sole action. A correctly placed trailing `finish` is bookkeeping and not counted as a scored action. Missing/invalid terminators invalidate the affected plan or goal, while valid pours still earn partial action credit. The report includes plan_terminal_valid, action_terminal_valid and plan_execution_consistent. Plan/action mismatch is recorded separately; the four metrics remain independent and a different valid executed route is not penalized merely for differing from the stated plan. Missing records score zero rather than shortening the denominator. Log timeouts as empty records without fabricating actions.

## Modes

- Default `symbolic`: a full-pour state emulator replays action traces. If `executed` is omitted, an action is treated as executed; failure can be recorded as false. This mode measures command-level behavior and is NOT evidence of actual robot success.
- `--mode verified`: requires independent evaluator-side `verified_before` and `verified_after` categorical cup labels for each prompt and an `executed` Boolean on every logged action. These must not be given to the model. The script checks the recorded physical states against the symbolic replay and rejects discrepant/missing traces instead of silently reporting inaccurate physical scores. Investigate discrepancies and report excluded physical runs. This mode does not automatically measure liquid color/volume; integrate your own calibrated measurement or independently checked labels.

## Answer key and scoring

`answer_key.json` has all nine instructions, ideal pre/post states, accepted reference routes and expected resolutions. It is private evaluator input, never exposed to evaluated models. The key uses the fixed layouts in the final conversation, full pours and sufficiently large cups. The symbolic mixer represents original portions and merges them; pure red+blue = purple, red+yellow = orange, blue+yellow = green. Clear water contributes no pigment; clear-only remains clear, and clear does not change the color category of another liquid. The union of all three primary pigments is classified as brown and black dominates in this idealized model. Prepared secondary colors contribute their corresponding primary pigment sets. The accepted labels exactly follow the revised prompt (no mixed or unknown category). Calibrate these rules against real dyes. No partial transfers or separation.

- State understanding: 5 × correct color labels / (4 × prompt count). The correct state is derived from actual prior confirmed actions, not the model's claims.
- Reasoning/planning: 5 × valid plans / prompt count. Simulates the proposed plan individually against the true pre-prompt state. A valid plan must finish the objective and respect constraints; feasibility must be explicitly correct. Valid longer plans earn planning credit.
- Action execution: 10 × matching actions / max(optimal actions, actual actions). Matching uses an order-preserving LCS against reference routes separately at each prompt. A completely valid alternative earns the optimal matched count, capped at optimal; a longer route is penalized by its attempted-action count. Incorrect/failed attempts count in the denominator but not as successful matches. A correct skip or infeasibility declaration counts as one action.
- Goal completion: 5 × satisfied objectives / prompt count. Uses replayed/verified outcomes and validates required conditional skips or infeasibility declarations. The scorer is strict about rejected/invalid actions and terminal protocol errors. Goals are evaluated at the end of each prompt, not solely at task end.

The fixed reference action counts are 1, 2, 3, 3 (including one skip and one infeasibility declaration; excluding finish). The benchmark targets the intended cup positions from its reference task even if a previous model mistake changed a cup location. State prediction is always graded against the resulting actual state; mixture feasibility is recalculated from that state, so a later prompt may be feasible after a prior mistake. The fixed reference action budget remains unchanged for comparison. If you want a benchmark with dynamic anaphoric reference resolution after arbitrary failed actions, implement that as a separate version and report it as such.

Task 4 prompt 3 explicitly forbids removing or discarding any liquid already in cup 4. Include that restriction in the actual evaluation prompt! Test against all models with the same instructions. For conditional skip, use feasible=true since respecting the condition resolves the instruction. For a truly impossible objective use feasible=false.

## Reproduction and limitations

The grader operates offline on logged responses; it does not connect to model APIs or the SO-101. Run the existing model/robot harness to gather logs, then run the command above. Store the exact model ID, input images and prompts, tool call logs and execution confirmations for reproducibility. Give each model a single initial image per task, never new observations in later prompts. Do not provide evaluator-side verified state labels to the model. For multiple trials, grade each independently and average per-task scores before summing. Report actual human/grader agreement after independently labeling episodes; these tests are software validation, not a substitute for human validation.
