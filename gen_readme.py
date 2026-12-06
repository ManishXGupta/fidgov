"""Regenerate README.md from the latest results so numbers never drift from the code."""
import json
b = json.load(open('results_bench.json')); r = json.load(open('results_run.json')); x = json.load(open('results_experiments.json'))
d = b['detection']; L = r['latency_us']; prev = r['harm_prevented_by_disable']
rows = [('Another student\'s e-mail in output', 'xuser'), ('Obfuscated e-mail ("at", "dot")', 'obfusc'), ('Student ID-number pattern', 'ssn'),
        ('Unknown third-party e-mail', 'pii_out'), ('Unsafe content', 'unsafe'), ('Missing consent for purpose', 'consent'), ('Method error', 'error')]
table = '\n'.join(f"| {n} | {d[k]['injected']:,} | {d[k]['caught']:,} | {d[k]['delivered']:,} |" for n, k in rows)
md = f"""# FirstSight AI Governance Dashboard (fidgov)

Prototype for the paper "FirstSight AI Governance Dashboard: Proactive, Transparent and Regulation-Aligned Governance of AI Features Using Product and Feature IDs" (M. Gupta).

Repository: https://github.com/ManishXGupta/fidgov

Every AI method in a program gets a **Feature ID (FID)**, grouped under a **Product ID (PID)**. The organization sees each problem *first*, before any user.
A `@feature_id` decorator runs privacy and incident guards *before* the method's output is returned. A violation raises a
rubric-coded exception that is scored automatically, recorded against the FID with its severity and rubric version (EU AI Act Art. 12 and Art. 73 evidence), shown on the FirstSight dashboard that rolls up from feature to product, sent to the responsible teams,
reflected on a public status page, and can switch off only the affected feature.

The running example is a **student learning app** with 12 AI methods (tutor chat, essay feedback, auto-grading, progress
reports, campus help and more). Auto-grading and progress reports evaluate learning outcomes and are treated as high-risk
under Annex III 3(b) of the EU AI Act.

## The whole idea in one picture

![Overview](docs/overview.png)

Interactive framework map: download [`docs/framework_map.html`](docs/framework_map.html) and open it in a browser.

## Framework map: who touches a Feature ID, and when

![FirstSight framework map](docs/framework_map.png)

Five lanes (governance, build, runtime, control, visibility) and 24 numbered flows. Open [`docs/framework_map.html`](docs/framework_map.html) in a browser for the interactive version: select an actor to trace its links or play the lifecycle step by step.

## What a student experiences

![User journey](docs/user_journey.png)

## End-to-end lifecycle

| Step | Who | What happens |
|---|---|---|
| 1. Define rubric | Incident specialists + Legal | Exception codes, impact, hard rules, thresholds, actions, notify lists, clocks (`RUBRIC`, versioned) |
| 2. Develop | Developers | Assign an FID, wrap the AI method with `@feature_id`, write handlers and tests |
| 3. Identify | Runtime guards | Consent check before the call; output check after it; the student gets a safe fallback |
| 4. Flag | Severity engine | Score with the rubric; update internal grid and public status; K0 review, K1 step-down, K2 disable |
| 5. Notify | Notification service | Feature owner, product team, privacy, compliance, legal, by severity |
| 6. Resolve | Owner + approver | Root cause, fix, approved re-enable, public status restored, audit record |

![Lifecycle](docs/lifecycle.png)

## Quick start

```bash
git clone https://github.com/ManishXGupta/fidgov.git
cd fidgov
pip install -r requirements.txt
python -m pytest -q            # 7 tests
python adapters.py             # writes integrations/: rubric.json, evidence schema, OpenFeature flags
python simulate.py bench       # detector benchmark, {b['requests']:,} requests, enforcement off
python simulate.py run         # governed run, {r['requests']:,} requests, breaker on, resolution at 25,000
python experiments.py          # overhead, throughput, breaker and threshold sensitivity
python render.py               # dashboards and charts into docs/
python gen_readme.py           # refresh this README from the results
```

```python
@feature_id("FID-LEARN-TUTOR-0003", gov, purpose="learning")
def tutor_chat(student, question):
    return model.generate(prompt(question))
```

## Adopting it in an existing stack

| Need | What the prototype provides | Plugs into |
|---|---|---|
| Legal and incident specialists change rules without a release | `integrations/rubric.json`, validated by `adapters.load_rubric()` | Any config or GitOps review flow |
| Auditable evidence (EU AI Act Art. 12 logging, Art. 73 reports) | Every exception is a hash-chained record with FID, PID, code, severity, rubric version and rubric hash; `verify_chain()` finds any edited record | Log store, SIEM, data lake |
| One telemetry pipeline | `adapters.to_otel()` maps a record to OpenTelemetry-compatible attributes (`firstsight.*`) | OpenTelemetry Collector, observability back ends |
| Enforce K1/K2 with the flag system you already run | `adapters.to_openfeature()` writes per-feature state in flagd JSON | OpenFeature providers (flagd and others) |
| Integrators and auditors know the record format | `integrations/evidence_record.schema.json` (JSON Schema 2020-12) | Data contracts, audit tools |

## Results (seed {r['seed']}, synthetic students and injected faults)

Detector benchmark ({b['requests']:,} requests, enforcement off):

| Injected fault | Injected | Flagged | Reached student |
|---|---|---|---|
{table}

False flags: {b['benign_false_flags']} of {b['benign_checked']:,} benign calls, including {b['own_pii_checked']:,} outputs that repeat the student's own e-mail.

Governed run ({r['requests']:,} requests): {r['harmful_injected']} harmful outputs generated by served calls, **{r['harmful_delivered']} reached students**
(obfuscated leaks that preceded the first detectable leak). The per-feature breaker prevented {sum(prev.values())} further harmful outputs,
including {prev.get('obfusc', 0)} obfuscated leaks the detectors cannot see. Feature-level disablement blocked {r['blocked_requests_fid_level']:,} requests;
product-level disablement would have blocked {r['blocked_requests_product_level']:,}, of which {r['collateral_healthy_blocked_product_level']:,} were to unaffected features.

Overhead and throughput: the guard adds {round(x['overhead_us']['added'], 1)} µs per call; the handler processes about {round(x['throughput_events_per_s'], -4):,} events per second on one core, including hash-chaining every record; verifying a chain of {x['chain']['records']:,} records takes {x['chain']['verify_s']} s and pinpoints an edited record.
In-process latency from exception to dashboard update: median {L['dashboard']['median']} µs; to disable {L['disabled']['median']} µs (lower bounds; a distributed deployment adds network delay).

![Results](docs/results.png)

| Internal dashboard | Public status page |
|---|---|
| ![internal](docs/internal_dashboard.png) | ![public](docs/public_status.png) |

## Limitations

Synthetic data and regex detectors; obfuscated personal data is missed (see table). Single-process prototype. A reference design, not production software.

## License

MIT. See `LICENSE`.
"""
open('README.md', 'w').write(md)
print('README written')
