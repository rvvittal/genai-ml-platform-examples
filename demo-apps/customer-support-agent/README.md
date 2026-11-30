# AIM363 demo: your data is your AI advantage

Companion code for the re:Invent chalk talk **AIM363, Your data is your AI advantage**.
It builds the **AnyCompany running example** as executed code: three GenAI apps over
the same support data, the drift that breaks them, and the governed single source that
fixes them.

## See what it produces, before running anything

[**demos/demo_console.html**](./demos/demo_console.html) is a built copy of the demo
console: five screens, one per stage, rendered entirely from records a real AWS run wrote.
Download it and open it in a browser. One file, no server, no network, nothing to install.

It renders and never computes. Every figure on it is a string the notebooks formatted, so
the same checks that guard the numbers guard what the screen says. A stage with no captured
records says which records are missing rather than showing a plausible value.

The account id, domain, project and home path in that copy were replaced with
placeholders, which the footer states. The source URIs on it therefore will not resolve.
Rebuild it against your own run with:

```bash
DEMO_MODE=aws python3 -m reinvent_demo.demo_console --open
```

## Start here: run it for free

Notebooks 00 to 03 need **no AWS account, no credentials and no spend**. They generate
the data, reproduce the drift, run the evaluation gate and print the whole scoreboard,
deterministically, with rule-based stand-ins for the three apps:

```bash
python3 run_local_tests.py     # runs notebooks 00 -> 03, then 63 checks
```

Read the scoreboard that produces before deciding whether the AWS path is worth it. The
local run is a rehearsal of the data mechanics, not model evidence, and every screen it
produces says so.

## What the AWS path costs

Notebooks 04 to 06 create real resources in **your** account. Two of them bill until you
delete them, and neither is cheap:

| Resource | What creates it | Guard | Rough cost | Deleted by |
|---|---|---|---|---|
| S3 objects, Glue tables, DataZone assets | **notebook 04** | none | pennies of storage | notebook 99 |
| Bedrock knowledge base + OpenSearch Serverless collection | notebook 05 | `DEMO_BUILD_KB`, **on** | **dollars per hour** for the minimum OCUs | notebook 99 |
| SageMaker JumpStart endpoint (`ml.g4dn.12xlarge`) | notebook 05 | `DEMO_DEPLOY_TRIAGE`, **on** | **dollars per hour**, continuously | notebook 99 |
| AgentCore runtime | notebook 05 | `DEMO_DEPLOY_ORCHESTRATOR`, **on** | per invocation | notebook 99 |
| Bedrock Converse calls | notebooks 05, 06 | none | cents per run at the default sample of 40 tickets | n/a, per call |
| Bedrock batch job | notebook 06 | `DEMO_RUN_BATCH`, **off** | cents | n/a, per job |
| SageMaker fine-tune / Bedrock distillation | notebook 06 | `DEMO_LAUNCH_TRAINING`, **off** | dollars per job | notebook 99 |

**Notebook 04 creates nothing that bills by the hour.** It publishes the governed data
product: S3 objects, Glue tables and DataZone assets. Run it on its own to see the
governance half of the demo for the price of some S3 storage.

The two hourly resources are both created by notebook 05, and both guards are **on** by
default because the demo cannot show real serving without them. Set `DEMO_BUILD_KB=0` and
`DEMO_DEPLOY_TRIAGE=0` to run notebook 05 on the Converse fallback instead: the
correctness rows still work, the retrieval and endpoint rows report that no backend was
called. `config.banner()` prints which guards are on every time a notebook starts.

**Delete everything when you are done.** `99_cleanup` defaults to `DRY_RUN = True`, which
prints what it would delete and deletes nothing. Set it to `False` to actually tear down:

```bash
# then run notebooks/99_cleanup.ipynb with DRY_RUN = False
```

Check the console afterwards. A forgotten GPU endpoint is the single most expensive
mistake available here.

## Prerequisites for the AWS path

| Requirement | Why |
|---|---|
| A **SageMaker Unified Studio domain and project**, already created | Notebook 04 publishes the governed data product into them. The demo does not create a domain. |
| Run notebooks 04 and 05 **as the project role**, from SMUS JupyterLab | DataZone project membership is separate from IAM. An IAM administrator who is not a project member can create assets and still fail to subscribe, producing a partial publish. |
| **Bedrock model access** enabled in your region for the configured model | Default is `us.amazon.nova-lite-v1:0`; override with `DEMO_BEDROCK_MODEL_ID`. |
| Service quota for the **GPU instance type** | `ml.g4dn.12xlarge` by default; override with `DEMO_QWEN_INSTANCE`. |

There are **no default values** for the domain, project and bucket: they identify an
account, and this repo is published for you to run in your own. They go in
`demo_local.env`, covered next. An AWS-mode notebook stops immediately and names any
variable you missed.

## First time on the AWS path: `demo_local.env`

Copy the example and edit it. It sits next to `reinvent_demo/` and is gitignored, which is
where your account id, role ARNs and namespace belong:

```bash
cp demo_local.env.example demo_local.env
```

The setup cell of notebooks 04, 05, 06 and 99 reads it before importing
`reinvent_demo.config`. **No shell exports are needed, and none would help:** a Jupyter
kernel does not inherit an `AWS_PROFILE` you exported in a terminal, which is the whole
reason this file exists. (`env.example.sh` is the separate path for running the `nbsrc`
sources as scripts.)

A working file for a **local kernel** is six lines:

```bash
DEMO_AWS_PROFILE=my-profile              # leave unset inside SMUS JupyterLab
DEMO_DOMAIN_ID=dzd-<your-domain-id>
DEMO_PROJECT_ID=<your-project-id>
DEMO_BUCKET=<domain-resources-bucket>-<your-account-id>
DEMO_KB_ROLE_ARN=arn:aws:iam::123456789012:role/<role-bedrock-can-assume>
DEMO_NAMESPACE=abc                       # your initials: lowercase, digits, underscore
```

Inside SMUS JupyterLab, the first and fifth lines come off: the kernel already is the
project role, and that role is auto-detected for the knowledge base.

Where each value comes from:

| Key | Where to find it |
|---|---|
| `DEMO_DOMAIN_ID` | the `dzd-...` in your SageMaker Unified Studio URL, or `aws datazone list-domains` |
| `DEMO_PROJECT_ID` | the project id in the same URL, or `aws datazone list-projects --domain-identifier <domain>` |
| `DEMO_BUCKET` | the domain's resources bucket, ending in your account id. `aws datazone get-domain --identifier <domain>` names the CloudFormation stack that owns it. |
| `DEMO_AWS_PROFILE` | a profile in your `~/.aws/config`. One that does not exist on this machine is ignored rather than fatal, and the banner says so. |
| `DEMO_KB_ROLE_ARN` | a role whose trust policy names `bedrock.amazonaws.com` — **not** the SageMaker execution role, which trusts `sagemaker.amazonaws.com`. The SMUS project role usually already trusts both. See [RUNBOOK.md](./RUNBOOK.md) "Knowledge base role" for the trust policy and the S3 grants. |
| `DEMO_SM_EXEC_ROLE` | only for the triage endpoint deploy (`DEMO_DEPLOY_TRIAGE`, on by default) and the fine-tune (`DEMO_LAUNCH_TRAINING`, off) |
| `DEMO_BATCH_ROLE_ARN` | only with `DEMO_RUN_BATCH=1` |

Then confirm what the file actually set, without starting a notebook:

```bash
python3 -c "
import os, pathlib
from reinvent_demo import localenv
print(localenv.describe(localenv.load(pathlib.Path('.'))))
os.environ['DEMO_MODE'] = 'aws'
from reinvent_demo import config
print(config.banner())
print('missing required:', config.require_aws_config())
"
```

`missing required: []` means notebook 04 will not stop on configuration. The banner also
prints the resolved profile, the S3 prefix your namespace produces, and which billable
guards are on.

Four things that catch people out:

- **Restart the kernel after editing.** `config` snapshots these values at import, so a
  kernel that already imported it keeps the old ones and nothing you change takes effect.
- **The real environment wins over the file.** Precedence is a shell export or an
  already-set kernel variable, then `demo_local.env`, then the notebook's own defaults. The
  `local overrides` block prints `kept env <KEY>=<value>` when the environment overrode a
  line you wrote, so a surprising value is visible rather than silent.
- **Only `DEMO_*` and `AWS_*` keys are read.** Anything else is reported as `IGNORED` with
  its line number. A file cannot repoint `PATH` or `PYTHONPATH` into the kernel.
- **Not for secrets.** Settings only. Credentials come from the AWS chain: name a profile
  with `DEMO_AWS_PROFILE` and let boto3 resolve it.

If other people share your AWS account, set `DEMO_NAMESPACE` to something short and
personal, and use the **same value in 04, 05, 06 and 99** — notebook 99 tears down only
the namespace it runs with. Every created name and S3 prefix moves with it. Without it the
names are shared, and the demo's own publish step deletes conflicting assets and rewrites
conflicting Glue table locations by design.

## The running example

AnyCompany runs three applications over the same product catalog, support tickets and
return policies:

| App | Pattern | Serving |
|---|---|---|
| Customer chat assistant | RAG | real-time inference |
| Ticket triage model | fine-tune | batch inference |
| Refund agent | tool use | agent (AgentCore) |

**The hinge.** A product's *return class* (`standard_30d` / `final_sale` /
`hazmat_no_ship` / `warranty_only`) lives inside its description text and determines
the correct triage queue and refund decision. Marketing rewrites 500 descriptions
(`v1 -> v2`); the app reading live data tracks it, the app trained on old data does not.
"What looks like a hallucination is a data architecture problem."

## Layout

```
reinvent_demo/           helper package -- all the logic; notebooks orchestrate
  config.py              modes, paths, scenario constants, cost model, AWS defaults
  source.py              THE single source of truth + the v1->v2 rewrite (the drift hinge)
  consumers.py           the three apps (RAG / fine-tune / tool use) + the grading contract
  costs.py               token + cost accounting and the three cost levers
  evidence.py            numeric + qualitative records -> the before/after scoreboard
  scenario.py            orchestration (Phase 1 current state; Phase 2 governed)
  governed.py            the governed data product + the evaluation gate (local model)
  aws.py                 SMUS/DataZone + Glue + Lake Formation + S3 (the catalog side)
  bedrock.py             the three apps as real Bedrock Converse calls
  aws_run.py             aws-mode evaluation harness + answer-provenance reporting
  batch.py               Bedrock batch lever (cost-guarded)
  training.py            SageMaker fine-tune + Bedrock distillation levers (cost-guarded)
nbsrc/*.py               notebook SOURCES in percent format -- edit these
notebooks/*.ipynb        generated; upload to SMUS JupyterLab
build_notebooks.py       nbsrc/*.py -> notebooks/*.ipynb
run_local_tests.py       run the whole sequence locally in DEMO_MODE=local, then check it
local_checks.py          structural + scoreboard + notebook-sync assertions (no AWS needed)
requirements.txt         pandas, pyarrow, boto3
```

The `.py` sources are the source of truth and are directly runnable, so local testing
needs no Jupyter. Regenerate the notebooks after any edit:

```bash
python3 build_notebooks.py
```

**Generated state** lands in one of two directories, depending on how you ran things:

| Directory | Written when |
|---|---|
| `.demo_state/` | an `nbsrc` source is run directly, or a notebook runs inside SMUS |
| `.demo_state-local/` | running via `run_local_tests.py`, which sets `DEMO_STATE_DIR` |

Three top-level files worth knowing about:

```
demo_console.py          builds demos/demo_console.html from the evidence; renders, never computes
demo_feed.py             exports the evidence and demo moments the console reads
publish.py               stages this repo into a samples tree; --check reports, --to <dir> copies
```

Both state directories are gitignored. Either can be deleted; everything in them is
regenerated.

Re-publishing: rebuild `demos/demo_console.html` with `--redact` before running
`publish.py`. The console embeds the account, domain, project and home path of the run that
built it, and the scan refuses the copy while any of them survive.

## Test locally in Kiro

From the repo root:

```bash
python3 -m pip install -r requirements.txt   # first time only
python3 run_local_tests.py
```

> **Running the notebooks instead of the scripts?** Install into the **kernel's**
> interpreter, not your shell's. A Jupyter kernel is frequently a different Python, so
> `pip install` in a terminal does not fix a notebook. In the first cell:
>
> ```python
> %pip install -r requirements.txt
> import sys; print(sys.executable)   # which interpreter is this kernel?
> ```
>
> Verified on pandas 2.3.3 and 3.0.5, which produce identical figures.

Runs the notebook sequence in `DEMO_MODE=local`, fails loudly on the first error, runs
`local_checks.py`, and prints the generated scoreboard. `--keep` reuses existing state
instead of clearing it.

**What `local_checks.py` guards** (63 checks, no credentials):

- Every Glue table's `LOCATION` matches where `source.write()` actually puts the parquet.
  These once disagreed, and because every AWS call still succeeded, two governed tables
  were published over an empty S3 prefix without anyone noticing.
- The local-mode scoreboard figures, against the constants in `local_checks.py` itself.
  Overriding an input via env (`DEMO_SEED=1`) skips these with a printed reason; changing a
  default in `config.py` fails them. The AWS figures below are from one run and are not
  asserted — nothing about a live Bedrock call is deterministic.
- The committed `notebooks/*.ipynb` match `nbsrc/*.py`.

**Local mode is a rehearsal, not evidence.** The three apps are deterministic
rule-based stand-ins, not trained models, so no GPU or API is needed. Every record is
stamped `mode=local`, and the scoreboard labels itself a rehearsal artefact. What local
mode exercises for real: the shared-source data model, the drift mechanics, the
join-based triage evaluation, the cost accounting, and the whole evidence/scoreboard
pipeline.

## Notebook sequence

**Local rehearsal (no AWS):**

| Notebook | Stage | What it does |
|---|---|---|
| `00_current_state` | 1 | three private copies, the marketing rewrite, "same product two answers", baseline scoreboard |
| `01_governed_solution` | 2-3 | one governed data product, all three consumers subscribe, eval gate catches drift |
| `02_cost_levers` | 4 | prompt caching, batch, distillation on the governed serving paths |
| `03_scoreboard` | 5 | the before/after scoreboard, derived from executed records |

**AWS mode (real SMUS + Bedrock):**

| Notebook | What it does |
|---|---|
| `04_aws_setup_and_publish` | uploads the source to S3, creates 5 governed assets + 1 data product in SMUS, publishes, self-subscribes |
| `05_aws_consumers_and_drift` | runs the three apps against real backends, reproduces the drift, runs the evaluation gate, records a `mode=aws` before/after scoreboard |
| `06_aws_cost_levers_live` | stage 4 for real: measured prompt caching, a Bedrock batch job, and a SageMaker fine-tune / Bedrock distillation (batch + training gated) |
| `99_cleanup` | deletes everything notebooks 04 to 06 created (DRY_RUN by default) |

Notebook 05 runs the before/after comparison in four steps, and the order is the claim:

| Step | What happens |
|---|---|
| 7 | measure the current state: each app reads its own private copy |
| 7b | the evaluation gate scores every consumer against the proposed version and **holds** the rollout if any falls below the threshold |
| 7c | approve, and remediate what was flagged, recording per consumer what changed |
| 7d | measure the governed state on the version the approval handed it |

Step 7d stops if you skip 7c. A governed pass reading a snapshot wired up before the gate
ran would report a fix the gate did not cause.

The local sequence is verified end to end and its figures are asserted. The AWS
consumer/drift path is verified against live Bedrock.

## AWS mode — running it in SMUS

The demo is preconfigured for the live SMUS domain it targets (discovered read-only):

| Setting | Value |
|---|---|
| region | `us-west-2` |
| setting | where to find it |
|---|---|
| domain | the `dzd-...` id in your SageMaker Unified Studio URL |
| project | the project id inside that domain |
| bucket | the domain's resources bucket, named `...-<your-account-id>` |
| models | `us.amazon.nova-lite-v1:0` (chat/refund/triage), `us.amazon.nova-micro-v1:0` (distill student) |

```bash
python3 build_notebooks.py
# then upload this folder into SMUS JupyterLab and run notebooks/04 and 05 there,
# as the SMUS project role
```

Inside SMUS each notebook self-configures in its first cell — no shell exports needed. Put
the domain, project and bucket in `demo_local.env` and upload it with the folder; see
[First time on the AWS path](#first-time-on-the-aws-path-demo_localenv) above.
`env.example.sh` is only for running the `nbsrc` sources as scripts from a shell; see
[RUNBOOK.md](./RUNBOOK.md).

**Run `04` and `99` as the SMUS project role, inside SMUS.** Creating assets, a data
product, and subscriptions needs DataZone project *membership*, which is separate from
IAM — admin credentials validate code shape but are not a project member. The identity
cell prints the caller ARN so you can confirm before anything mutates. `05` (inference
only) runs from anywhere with Bedrock access.

Cost guards (off by default): `DEMO_LAUNCH_TRAINING=1` to launch a real SageMaker
fine-tune, `DEMO_RUN_BATCH=1` to submit a Bedrock batch job. `DEMO_AWS_EVAL_SAMPLE`
(default 40) bounds the number of live Bedrock calls in `05`.

### What is real vs modelled in AWS mode

- **Real:** the governed data product in SMUS (S3 + Glue tables + SageMaker Catalog
  assets + data product + publish + subscription); the three consumers as Bedrock
  Converse calls with measured token usage; the drift (same model, stale vs live
  description snapshot).
- **Real (the cost levers, notebook 06):** prompt caching is measured live (real
  `cacheWrite`/`cacheRead` tokens); the Bedrock **batch** job and the SageMaker
  **fine-tune** / Bedrock **distillation** are built for real and submitted when their
  cost guard is set (`DEMO_RUN_BATCH`, `DEMO_LAUNCH_TRAINING`) — otherwise they print an
  exact plan and the projected saving, changing nothing.
- **Modelled:** for the eval gate the triage app is served in instruction form so the
  gate runs without a GPU, with staleness carried in the data exactly as it would be in
  weights.
- **Measured honestly:** every graded answer is read from the model's own output. An
  answer that cannot be parsed is counted as a **miss**, never filled in from the expected
  value, and notebook `05` reports the share of answers actually read from model output —
  so a run where the model contributed little is visible rather than silent.
- **Not measured:** the distillation lever is a per-token price ratio only. There is no
  quality comparison between teacher and student yet, which is the weakest link between
  the cost argument and the governance argument.

## Scoreboard from a real AWS run

One run of notebooks 04 to 06 in `DEMO_MODE=aws`, 29 Nov 2026, `us.amazon.nova-lite-v1:0`
on a 40-ticket sample. Every graded answer was read from the model's own output.

| Metric | Current (fragmented) | Governed (single source) | |
|---|---|---|---|
| Triage accuracy on rewritten products | 0.0% | 100.0% | improved |
| Triage queue accuracy (overall) | 35.0% | 92.5% | improved |
| Chat accuracy on rewritten products | 100.0% | 100.0% | no change |
| Refund decision accuracy | 34.6% | 100.0% | improved |
| Refunds wrongly approved (policy now forbids) | 17 | 0 | improved |
| Answers read from model output | 100.0% | 100.0% | no change |
| Cross-app answer consistency (affected) | 15.0% | 100.0% | improved |
| Time to detect drift | 4,320 min (customer escalation) | 8 min (eval gate) | improved |
| Token volume per day | 3,651,500 | 3,387,500 | improved |
| Serving cost per day | $14.23 | $9.22 | −35% |
| Prompt cache hit ratio (chat/triage prefix) | – | 99.0% | measured |
| Duplicated copies of the source | 3 | 1 | improved |

The governed column is what one versioned source, an evaluation gate, and the cost levers
deliver. The gate held the rollout, flagged triage and refund against the 95% threshold,
and the release remediated both before the governed pass ran — so the governed figures are
the ones the approval handed over, not a second attempt at the same measurement.

**How to read these.** They come from one run and will not reproduce exactly, which is the
difference between real model evidence and the asserted local figures:

- **The sample is drift-weighted on purpose.** `pick_sample` takes half its tickets from
  rewritten products, so 20 of the 40 are affected. The *overall* triage and refund numbers
  in the current column are therefore far below what the same fragmented system would score
  on production traffic — the sample is built to concentrate the drift, not to estimate a
  fleet-wide rate. The rewritten-products row is the honest one to quote.
- **Cost is measured tokens at list prices**, extrapolated to a day at the scenario's
  10,000 interactions. The cache hit ratio is real (`cacheRead` tokens), the 8-minute
  detection time is one evaluation pass and labelled illustrative.
- **What served what:** chat answered from the managed knowledge base by retrieval, refund
  through Converse tool use, triage through Converse in instruction form. See
  [What is real vs modelled](#what-is-real-vs-modelled-in-aws-mode) above.

**The same rows, for free.** Notebooks 00 to 03 produce this scoreboard with rule-based
stand-ins and no AWS account. Those figures are deterministic on seed `20261203` and
asserted by `local_checks.py`, so a change that moves them fails the test run — which is
why they, and not these, are the ones under test. They differ where the method differs:
local grades all 3,000 tickets rather than a drift-weighted 40, so its overall triage reads
84.3% → 99.4% and its serving cost $6.77 → $4.20.
