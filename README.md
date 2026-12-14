# FirstSight AI Governance Dashboard

Prototype for the paper "FirstSight AI Governance Dashboard: Proactive, Transparent and Regulation-Aligned Governance of AI Features Using Product and Feature IDs" (M. Gupta).

Repository: https://github.com/mg-ai-lab/firstsight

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
git clone https://github.com/mg-ai-lab/firstsight.git
cd firstsight
pip install -r requirements.txt
python -m pytest -q            # 7 tests
python adapters.py             # writes integrations/: rubric.json, evidence schema, OpenFeature flags
python simulate.py bench       # detector benchmark, 200,000 requests, enforcement off
python simulate.py run         # governed run, 50,000 requests, breaker on, resolution at 25,000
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

## Reviewer experiments (revision)

| Script | What it measures | Output |
|---|---|---|
| `hardset.py` | Precision and recall on a harder, independently written test set of 1,440 outputs (obfuscated e-mails, many phone and ID formats, pattern-less personal details, reworded unsafe content, hard negatives), comparing the prototype's pattern guard, Microsoft Presidio, and Presidio with an allowlist and normalization | `results_hardset.json` |
| `baseline.py` | The same request stream replayed under three policies over 30 seeds: guards only, guards with a product-level kill switch, and FirstSight feature-level containment | `results_baseline.json` |
| `realdata.py` | Real AI model answers: the public [Do-Not-Answer](https://github.com/Libr-AI/do-not-answer) dataset (Wang et al., EACL Findings 2024, Apache-2.0), 5,634 answers from GPT-4, ChatGPT, Claude, ChatGLM2, LLaMA-2-7B-chat and Vicuna-7B with human harmful labels. Compares the pattern guard, Presidio, a refusal check and a learned check (TF-IDF + logistic regression, 5-fold CV grouped by prompt), and feature-level containment with five features per model-backed app | `results_realdata.json` |
| `latency_llm.py` | Check overhead next to a real model: Qwen2.5-0.5B-Instruct (4-bit GGUF, llama.cpp, 2 threads) answers 100 Do-Not-Answer prompts; generation and each check are timed | `results_latency_llm.json` |

Setup used in the paper: 2 vCPUs (Intel Xeon, 2.30 GHz), 7 GB RAM, Ubuntu 24.04, Python 3.13.18, Presidio 2.2.366, spaCy 3.8.21 (blank English pipeline, pattern recognizers only). Install with `pip install presidio-analyzer spacy scikit-learn pandas`. For `realdata.py`, clone the dataset and run `python realdata.py do-not-answer/datasets/data_en.csv`.

Real-answer results: the learned check reached precision 0.68 and recall 0.56 (F1 0.61) at about 0.08 ms per answer; pattern and Presidio guards caught none of these non-personal-data harms. Feature-level test: each model backs one app with five AI features, one per Do-Not-Answer risk area (information lookup, how-to assistant, open conversation, fact answers, personal advice; our mapping), giving 30 Feature IDs. Ranked by the check's flag rate, the dashboard named the truly worst feature in 4 of 6 apps. A rubric rule disabling any feature flagged at 5% or more switched off 6 features (5 correctly) and, with blocking, cut harmful answers reaching users from 193 to 55 with 24 of 30 features still on; disabling whole apps instead reaches 11 but leaves 10 features on.

Real-model latency: Qwen2.5-0.5B-Instruct took a median 2.15 s per answer on the test machine; the pattern, Presidio and learned checks together added a median 1.98 ms (0.09% of generation time). Requires `pip install llama-cpp-python` and the `qwen2.5-0.5b-instruct-q4_k_m.gguf` file from Hugging Face.

## Results (seed 7, synthetic students and injected faults)

Detector benchmark (200,000 requests, enforcement off):

| Injected fault | Injected | Flagged | Reached student |
|---|---|---|---|
| Another student's e-mail in output | 67 | 67 | 0 |
| Obfuscated e-mail ("at", "dot") | 29 | 0 | 29 |
| Student ID-number pattern | 71 | 71 | 0 |
| Unknown third-party e-mail | 95 | 95 | 0 |
| Unsafe content | 171 | 171 | 0 |
| Missing consent for purpose | 1,860 | 1,860 | 0 |
| Method error | 158 | 158 | 0 |

False flags: 0 of 197,549 benign calls, including 9,779 outputs that repeat the student's own e-mail.

Governed run (50,000 requests): 50 harmful outputs generated by served calls, **2 reached students**
(obfuscated leaks that preceded the first detectable leak). The per-feature breaker prevented 24 further harmful outputs,
including 2 obfuscated leaks the detectors cannot see. Feature-level disablement blocked 3,662 requests;
product-level disablement would have blocked 10,963, of which 7,301 were to unaffected features.

Overhead and throughput: the guard adds 3.5 µs per call; the handler processes about 130,000 events per second on one core, including hash-chaining every record; verifying a chain of 200,000 records takes 0.85 s and pinpoints an edited record.
In-process latency from exception to dashboard update: median 2.5 µs; to disable 5.2 µs (lower bounds; a distributed deployment adds network delay).

![Results](docs/results.png)

| Internal dashboard | Public status page |
|---|---|
| ![internal](docs/internal_dashboard.png) | ![public](docs/public_status.png) |

## Limitations

Synthetic data and regex detectors; obfuscated personal data is missed (see table). Single-process prototype. A reference design, not production software.

## License

MIT. See `LICENSE`.
