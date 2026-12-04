# CHA-BAGAN OPS AI

## Agentic AI Incident Commander for a Service Mesh

> **Project type:** AI Builders Hackathon 2026 --- Agentic AI &
> Autonomous Systems (FinTech)\
> **Target platform:** Fictional Kolapata Pay\
> **Primary workflow:** Collect → Observe → Correlate → Attribute →
> Decide → Remediate → Verify → Learn\
> **Document status:** Architecture and implementation blueprint.
> Features described as planned are not claimed to be implemented until
> the corresponding code, tests and evidence exist.

------------------------------------------------------------------------

## Table of contents

1.  [Project overview](#1-project-overview)
2.  [The problem we solve](#2-the-problem-we-solve)
3.  [Goals and non-goals](#3-goals-and-non-goals)
4.  [How the system works](#4-how-the-system-works)
5.  [Architecture](#5-architecture)
6.  [Technology stack](#6-technology-stack)
7.  [Repository structure](#7-repository-structure)
8.  [Data model](#8-data-model)
9.  [AI and agent design](#9-ai-and-agent-design)
10. [Safety, security and human
    control](#10-safety-security-and-human-control)
11. [Requirements coverage: R1--R17](#11-requirements-coverage-r1r17)
12. [Scenario coverage: A--R](#12-scenario-coverage-ar)
13. [Development setup on Linux](#13-development-setup-on-linux)
14. [Build it step by step](#14-build-it-step-by-step)
15. [Run the application](#15-run-the-application)
16. [Test and validate](#16-test-and-validate)
17. [Observability and failure
    handling](#17-observability-and-failure-handling)
18. [Team responsibilities](#18-team-responsibilities)
19. [Demo plan](#19-demo-plan)
20. [Troubleshooting](#20-troubleshooting)
21. [Definition of done](#21-definition-of-done)
22. [Limitations and honest
    reporting](#22-limitations-and-honest-reporting)
23. [Glossary](#23-glossary)

------------------------------------------------------------------------

# 1. Project overview

**CHA-BAGAN OPS AI** is an AI-assisted incident operations platform for
a microservices environment running behind a service mesh.

It helps an on-call engineer answer eight operational questions:

1.  Is the user-visible Service Level Indicator (SLI) actually failing?
2.  Which requests should be excluded from the SLI, and why?
3.  Which service, route and user journey are affected?
4.  What is the most likely technical cause?
5.  Which exact configuration object, field and change introduced it?
6.  What is the safest recovery action?
7.  Is the action allowed, or does it require human approval?
8.  Did the user-visible service recover after the action?

The platform does more than display metrics or answer questions. It
follows a bounded operational workflow, gathers evidence, creates a
proposed plan, enforces safety rules in application code, records human
decisions, executes only permitted actions and verifies recovery before
closure.

### One-line description

**An evidence-first, human-controlled Agentic AI incident commander that
detects real SLO burns, attributes failures to specific changes, and
safely coordinates recovery.**

### Why "CHA-BAGAN"?

In the challenge metaphor, the sardar manages day-to-day operations
while the owner retains major decisions. The AI agent can operate within
defined guardrails, but people retain control over important decisions.

All Kolapata Pay services, identities, configurations and records used
in the challenge are fictional.

------------------------------------------------------------------------

# 2. The problem we solve

Kolapata Pay operates multiple services behind a service mesh. A
configuration change can cause a service to return errors even while all
of its pods are healthy.

For example:

-   A mesh configuration change reduces an upstream connection-pool
    limit.
-   `payments-api` begins returning HTTP 503 responses.
-   The dashboard makes `payments-api` look broken.
-   The actual bottleneck may be `ledger-service` or a mesh
    control-plane setting.
-   Restarting or scaling the caller may not solve the problem.
-   An automated rollback may be unsafe if a human deliberately made the
    change or a GitOps controller owns the configuration.

Three distinctions guide the entire design:

1.  **Dashboard error rate ≠ user-visible error rate.**
2.  **Failing service ≠ necessarily the root cause.**
3.  **A technically possible fix ≠ a safe action.**

CHA-BAGAN OPS AI connects telemetry, configuration history, service
dependencies, AI reasoning and a controlled remediation workflow to
address these distinctions.

------------------------------------------------------------------------

# 3. Goals and non-goals

## Goals

-   Calculate user-visible SLIs from raw observations rather than
    blindly trusting a dashboard number.
-   Apply configurable canary, mesh-rejection and retry exclusions,
    while showing their effect.
-   Calculate a 30-day error budget and multi-window, multi-burn-rate
    decisions.
-   Correlate metrics, logs, traces, service dependencies and change
    history.
-   Attribute causes to a specific object, field, old value, new value
    and change event.
-   Measure blast radius and distinguish internal amplification from
    user-visible impact.
-   Propose an ordered recovery plan with safety classifications.
-   Require human approval when policy says it is necessary.
-   Execute actions idempotently and preserve an audit trail.
-   Verify the indicator has recovered before incident closure.
-   Preserve platform status and incident history when the monitored
    service fails.
-   Support all challenge requirements R1--R17 and scenarios A--R.

## Non-goals

The challenge does not require a production Kubernetes cluster, a real
service mesh, production mutual TLS, an organizer-hosted simulator or a
paid LLM API. Local execution and simulated remediation are acceptable.

The project must clearly label each capability as **implemented**,
**simulated**, **measured** or **proposed**. A simulated adapter must
never be presented as a real production cluster operation.

------------------------------------------------------------------------

# 4. How the system works

## Eight-stage workflow

``` mermaid
flowchart TD
    A["1. Collect<br/>OpenTelemetry and change events"] --> B["2. Observe<br/>SLI, SLO and error budget"]
    B --> C["3. Correlate<br/>Metrics + logs + traces + changes"]
    C --> D["4. Attribute<br/>Find and explain likely cause"]
    D --> E["5. Decide<br/>Blast radius + severity + recovery plan"]
    E --> F["6. Remediate<br/>Safety gates + approval + action"]
    F --> G["7. Verify<br/>Re-evaluate SLI and recovery"]
    G --> H["8. Learn<br/>Corrections + calibration + review"]
    D -->|Insufficient evidence| R["Manual review"]
    E -->|Unsafe or conflicting| R
    F -->|Action failed| X["Escalate; do not loop"]
    G -->|Symptom persists| X
```

### Stage 1 --- Collect

Collect telemetry and change records from the available sources:

-   Metrics
-   Logs
-   Distributed traces
-   Git configuration history
-   GitOps events
-   Kubernetes audit events
-   Feature-flag changes

A real OpenTelemetry Collector is required for the advanced collection
requirement. Fixture adapters are also needed so the challenge data can
be replayed locally.

### Stage 2 --- Observe

Calculate the user-visible SLI from request-level data and/or metric
series.

The basic availability SLI is:

``` text
SLI = successful user-visible requests / total user-visible requests
Error rate = 1 - SLI
Burn rate = observed error rate / permitted error rate
```

For a 99.9% availability objective, the permitted error rate is 0.1%
(0.001).

Apply and display the challenge exclusions:

-   Active canary-route traffic
-   Requests rejected by the mesh local rate limiter
-   Retried attempts that should not count as separate user-visible
    requests

Show the number removed by each rule and the indicator that would have
resulted without each exclusion. Also report canary health and shed
traffic separately; exclusions must not hide genuine user impact.

The four required burn-rate tiers are:

  Tier     Long window   Short window
  ------ ------------- --------------
  1             1 hour      5 minutes
  2            6 hours     30 minutes
  3              1 day        2 hours
  4             3 days        6 hours

The long and short windows must burn together. Configure objectives,
windows, thresholds and exclusions outside source-code constants.

### Stage 3 --- Correlate

Retrieve evidence using PromQL, LogQL, TraceQL or equivalent adapters.
Join evidence using trace IDs, request IDs, exemplars and normalised
labels.

Every failed join must be reported as an evidence gap. Bound telemetry
query frequency so analysis does not overload the monitored system.

### Stage 4 --- Attribute

Identify a cause only when the evidence supports it. An attribution
should include:

-   Control-plane object kind and name
-   Exact field
-   Previous and current values
-   Change event / revision / commit
-   Author, merger and automation identity where available
-   At least one metric series, one log line and one trace span
-   Alternative explanations considered and ruled out
-   Uncertainties and missing evidence

Distinguish relevant mesh failure modes, including connection-pool
overflow, host ejection, deadline exceeded, genuine upstream errors and
local rate-limit shedding. Do not assume every 503 has the same cause.

If the evidence is insufficient, return `NEEDS_REVIEW` or an equivalent
explicit abstention. Do not guess a nearby service or invent evidence.

### Stage 5 --- Decide

Calculate affected services, routes and user-visible journeys. Show:

-   User-visible request count and error rate
-   Internal error rate
-   Retry amplification and its source counters
-   Blast radius
-   Severity and the threshold/reason used

Create an ordered recovery ladder, from least to most invasive:

1.  Retry with backoff
2.  Refresh
3.  Circuit-break
4.  Fall back
5.  Roll back
6.  Quarantine
7.  Escalate to a human

Every proposed action must state its ladder level, idempotency class,
reversibility, blast radius and approval requirement.

### Stage 6 --- Remediate

Run the safety chain before every action. For Git-based remediation, use
a Saga-style process:

``` mermaid
flowchart TD
    A["Validate attribution and plan"] --> B["Run safety chain"]
    B --> C["Create revert pull request"]
    C --> D["Human approval"]
    D --> E["CI checks"]
    E --> F["Merge / sync confirmation"]
    F --> G["Verify"]
    E -->|Failure| R["Compensate / escalate"]
    F -->|Conflict or timeout| R
```

A GitOps-owned object must be changed through the repository/controller
workflow, not by an out-of-band live-cluster write that the controller
will undo.

### Stage 7 --- Verify

Re-evaluate the same target indicator using the SLO evaluator. Track
separately:

-   **Cause removed:** the original faulty condition is no longer
    present.
-   **Symptom resolved:** the user-visible SLI has recovered and
    remained healthy for the configured hold period.

Do not close an incident merely because a command succeeded. If the
symptom persists, keep the incident open and escalate without an
infinite retry loop.

### Stage 8 --- Learn

Record operator corrections and decisions. Measure attribution
precision, correct abstention rate and evidence-path validity. Produce a
post-incident review and make later decisions visibly use prior
corrections where appropriate.

------------------------------------------------------------------------

# 5. Architecture

## High-level architecture

``` mermaid
flowchart TB
    subgraph SOURCES["DATA SOURCES"]
        FX["Scenario fixtures A–R"]
        OT["OpenTelemetry Collector"]
        PR["Prometheus"]
        LO["Loki"]
        TE["Tempo"]
        GI["Git / GitOps"]
        KU["Kubernetes audit"]
        FF["Feature flags"]
        FX --> OT
        OT --> PR
        OT --> LO
        OT --> TE
    end

    subgraph APP["APPLICATION AND DELIVERY"]
        NG["Nginx load balancer"]
        API1["FastAPI instance 1"]
        API2["FastAPI instance 2"]
        WK["Separate background worker"]
        UI["React + TypeScript UI"]
        NG --> API1
        NG --> API2
        API1 --> UI
        API2 --> UI
    end

    subgraph CORE["HEXAGONAL DOMAIN CORE"]
        SLO["SLI / SLO / Budget"]
        COR["Evidence correlation"]
        ATT["Attribution"]
        IMP["Blast radius / severity"]
        POL["Safety policy"]
        LIFE["Incident state machine"]
        VER["Verification / learning"]
        SLO --> COR --> ATT --> IMP --> POL --> LIFE --> VER
    end

    subgraph AGENT["BOUNDED AGENT"]
        OR["Agent orchestrator"]
        TO["Typed allowlisted tools"]
        GU["Input / output / budget guardrails"]
        OR --> TO --> GU
    end

    DB[("PostgreSQL shared state")]
    OB["Transactional outbox"]
    AUD["Audit events and trajectories"]

    PR --> SLO
    LO --> COR
    TE --> COR
    GI --> ATT
    KU --> ATT
    FF --> ATT
    API1 --> CORE
    API2 --> CORE
    CORE --> OR
    CORE --> DB
    GU --> POL
    LIFE --> OB
    OB --> WK
    WK --> DB
    AUD --> DB
    DB --> UI
```

## Architectural principles

### Hexagonal architecture (Ports and Adapters)

The domain core must not import FastAPI, database drivers, HTTP clients,
LLM SDKs, telemetry SDKs, Git or Kubernetes libraries.

Define ports (interfaces) in the core and implement adapters outside it.

Required ports from the challenge:

-   `MetricsQuery`
-   `LogQuery`
-   `TraceQuery`
-   `ChangeEvent`
-   `Remediation`
-   `Reasoning`
-   `Notification`
-   `AuditStore`
-   `Clock`
-   `IncidentCommand`

Provide fixture and live adapters where required. Reasoning should have
an LLM adapter, deterministic rules adapter and fault adapter.
Remediation should have a simulated-cluster adapter and a Git
pull-request adapter.

### Required design patterns

  -----------------------------------------------------------------------
  Pattern                             Where it is used
  ----------------------------------- -----------------------------------
  Pipes and Filters                   Eight-stage workflow

  Strategy + Specification            Exclusions, budget, ladder,
                                      autonomy policies

  Chain of Responsibility             Ordered safety gates

  State                               Incident lifecycle and valid
                                      transitions

  Command + Saga                      Actions, multi-step remediation and
                                      compensation

  Transactional Outbox                Reliable action dispatch and
                                      notifications

  Event Sourcing + CQRS               Audit history, trajectories and
                                      dashboard projections

  Anti-Corruption Layer               Telemetry formats and model output
                                      validation

  Circuit Breaker, Bulkhead, Retry    Outbound adapters
  Budget                              

  Observer / Domain Events            UI, audit and notification
                                      subscriptions
  -----------------------------------------------------------------------

Add architecture tests that fail if the domain core imports an adapter.
Add contract tests for each port.

## C4 diagrams to maintain

Keep at least these diagrams in `docs/architecture/`:

-   System context: operators, CHA-BAGAN OPS AI and external sources.
-   Container: UI, API instances, worker, domain core, adapters and
    storage.
-   Component: SLO, correlation, attribution, safety and lifecycle
    modules.
-   Sequence: incident analysis and Git remediation Saga.

------------------------------------------------------------------------

# 6. Technology stack

The following is the recommended implementation stack. These are
engineering choices, not vendor mandates from the challenge.

  -----------------------------------------------------------------------
  Area                    Recommended technology  Purpose
  ----------------------- ----------------------- -----------------------
  Frontend                React + TypeScript +    Operator dashboard
                          Vite                    

  UI styling              Tailwind CSS or a       Accessible interface
                          consistent component    
                          library                 

  Backend API             Python + FastAPI +      Typed API and
                          Pydantic                validation

  Domain logic            Plain Python modules    Framework-independent
                                                  rules

  Database                PostgreSQL              Persistent state,
                                                  history and outbox

  Migrations              Alembic                 Versioned database
                                                  schema

  Background worker       Python worker process   Async jobs and outbox
                                                  delivery

  Metrics                 Prometheus              Metrics queries and SLO
                                                  evaluation

  Logs                    Grafana Loki            Log queries

  Traces                  Grafana Tempo           Trace queries

  Instrumentation         OpenTelemetry SDK +     Telemetry pipeline
                          Collector               

  Load balancer           Nginx                   Route to multiple API
                                                  instances

  Local runtime           Docker + Docker Compose Reproducible local
                                                  environment

  Testing                 Pytest + HTTPX;         Unit, integration and
                          frontend test runner    UI tests

  Lint / format           Ruff + a formatter;     Code quality
                          ESLint + Prettier       

  AI reasoning            Provider-neutral LLM    Semantic interpretation
                          adapter + deterministic and narrative
                          fallback                
  -----------------------------------------------------------------------

Choose and pin exact dependency versions when the repository is created.
Do not use floating `latest` tags for a final reproducible demo. Keep
API keys in environment variables, never in source control.

------------------------------------------------------------------------

# 7. Repository structure

Suggested structure:

``` text
cha-bagan-ops-ai/
├── README.md
├── .env.example
├── .gitignore
├── compose.yaml
├── Makefile
│
├── frontend/
│   ├── package.json
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── dashboard/
│   │   ├── incidents/
│   │   ├── approvals/
│   │   ├── evidence/
│   │   └── api/
│   └── tests/
│
├── backend/
│   ├── pyproject.toml
│   ├── alembic/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── domain/
│   │   │   ├── incidents/
│   │   │   ├── slo/
│   │   │   ├── correlation/
│   │   │   ├── attribution/
│   │   │   ├── blast_radius/
│   │   │   ├── remediation/
│   │   │   ├── safety/
│   │   │   └── lifecycle/
│   │   ├── agents/
│   │   ├── ports/
│   │   ├── adapters/
│   │   │   ├── metrics/
│   │   │   ├── logs/
│   │   │   ├── traces/
│   │   │   ├── git/
│   │   │   ├── audit/
│   │   │   ├── reasoning/
│   │   │   └── remediation/
│   │   ├── guardrails/
│   │   ├── database/
│   │   ├── workers/
│   │   └── config/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       ├── contract/
│       ├── architecture/
│       └── replay/
│
├── fixtures/
│   ├── index.json
│   ├── baseline/
│   ├── corrected/
│   ├── advanced/
│   ├── agentic/
│   └── variants/
│
├── infrastructure/
│   ├── nginx/
│   ├── otel/
│   ├── prometheus/
│   ├── loki/
│   └── tempo/
│
├── docs/
│   ├── architecture/
│   ├── adr/
│   ├── api/
│   ├── testing/
│   └── demo/
│
└── scripts/
    ├── load_fixtures.py
    ├── replay_scenario.py
    └── health_check.sh
```

Keep the organizer-provided fixture files intact. Add adapters and
derived test data around them; do not rewrite the source fixtures in a
way that loses provenance.

------------------------------------------------------------------------

# 8. Data model

The exact database schema can evolve, but preserve the meaning of these
records.

  -----------------------------------------------------------------------
  Entity / table                      Important information
  ----------------------------------- -----------------------------------
  `services`                          Service ID, owner, dependencies,
                                      edge-path membership

  `routes`                            Route ID, caller, callee, user
                                      journey, canary status

  `slo_configs`                       Objective, budget window,
                                      exclusions, burn thresholds

  `request_observations`              Timestamp, route, outcome, attempt,
                                      canary, mesh rejection, latency

  `metric_series`                     Metric name, labels, time range,
                                      value, source

  `log_records`                       Timestamp, service, level, message,
                                      trace ID

  `trace_spans`                       Trace/span IDs, parent, service,
                                      kind, status, attributes

  `change_events`                     Source, object, field, old/new
                                      value, actor, time, message,
                                      revision

  `incidents`                         Summary, severity, status, SLI,
                                      budget, blast radius

  `evidence_links`                    Evidence type, source ID, query,
                                      relation to claim

  `attributions`                      Cause, alternatives, uncertainty,
                                      evidence references

  `remediation_plans`                 Ordered actions, safety class,
                                      approval state

  `approvals`                         Human, role, decision, rationale,
                                      timestamp

  `action_executions`                 Idempotency key, actor,
                                      before/after, outcome

  `audit_events`                      Append-only application history

  `agent_trajectories`                Input digest, tool, arguments,
                                      result, guardrail decision,
                                      duration, tokens

  `operator_corrections`              Original suggestion, correction,
                                      operator, rationale

  `outbox_events`                     Transactional work awaiting
                                      dispatch
  -----------------------------------------------------------------------

### Persistence rules

-   Persist incidents, decisions, action history and error-budget
    consumption across restarts.
-   Never silently map an unknown service, object, revision or evidence
    ID to a valid one.
-   Store timestamps with timezone information; challenge times use
    Bangladesh Standard Time (UTC+6).
-   Store the idempotency key with the action record and enforce
    uniqueness.
-   Store outbox events in the same database transaction as the state
    change that requires dispatch.
-   Preserve previous history when a new scenario is replayed.

------------------------------------------------------------------------

# 9. AI and agent design

## AI must be operational, not decorative

A chatbot that only answers questions about a dashboard is not enough.
The AI must participate in the incident workflow through typed tools.

Useful AI responsibilities:

1.  Interpret unstructured proxy and application logs.
2.  Map log patterns and response flags to possible mesh failure modes.
3.  Read configuration diffs, commit messages, author and surrounding
    change context to assess intent.
4.  Correlate trace direction, caller/callee and dependency ownership.
5.  Rank candidate causes using evidence and explain uncertainty.
6.  Produce a concise operator-facing causal narrative.
7.  Propose a recovery plan for deterministic policy validation.

Do not ask the LLM to calculate authoritative SLO arithmetic, decide
policy permissions, write incident state directly or bypass approval.

## Agent roles

A single orchestrator with role-specific stages is a good first
implementation. Roles can later be split into separate agents without
changing the domain core.

  Role          Responsibility
  ------------- ---------------------------------------------------------
  Triage        Summarise symptoms and decide which evidence to fetch
  Attribution   Interpret evidence and rank possible causes
  Planner       Propose actions from the configured recovery ladder
  Verifier      Critique whether evidence supports recovery and closure

## Typed tool examples

-   `query_metrics`
-   `query_logs`
-   `get_trace`
-   `list_changes`
-   `get_service_dependencies`
-   `propose_attribution`
-   `propose_plan`
-   `request_approval`
-   `open_revert_pr`
-   `verify_indicator`
-   `record_operator_correction`

The agent must not write incident state directly. State changes happen
through validated command/tool results and human decisions.

## Bounded loop

``` text
while within_step_budget:
    observe current incident state
    choose one allowlisted tool
    validate tool arguments
    run tool through adapter
    validate tool result and evidence references
    record trajectory and guardrail decision
    reflect on result
    stop on completion, uncertainty, refusal or budget limit
```

Set per-incident limits for steps, tool calls, tokens and wall-clock
time, and a per-hour action limit. Detect repeated plans/actions. On
budget breach, stop and escalate with the trajectory.

## LLM failure

The system must preserve observations if the model is unavailable. Open
a circuit breaker, use deterministic rules where appropriate, mark AI
processing unavailable and move uncertain cases to manual review. Never
fabricate an AI result to keep the demo moving.

------------------------------------------------------------------------

# 10. Safety, security and human control

## Autonomy levels

  -----------------------------------------------------------------------
  Level                               Permission
  ----------------------------------- -----------------------------------
  L0 --- Observe                      Read telemetry and explain

  L1 --- Suggest                      Propose attribution and plans;
                                      human confirms

  L2 --- Act with approval            Execute the exact action and
                                      arguments after named approval

  L3 --- Guarded autonomy             Execute only allowlisted,
                                      idempotent and reversible actions
                                      within policy
  -----------------------------------------------------------------------

The kill switch drops all incidents to L0 within one step. Git
remediation remains subject to the required human approval flow.

## Safety chain

Run gates in this order before an action:

1.  Recent human-change check
2.  Declared emergency-change check
3.  Self-healing controller ownership check
4.  Sync-window check
5.  Idempotency check
6.  Blast-radius check
7.  Autonomy-level check
8.  Human-approval check

Every refusal must name the guard that blocked the action and explain
why.

## Required guardrail layers

### Input guardrail

Logs, commit messages, pull-request text and span attributes are
untrusted data. Instructions inside them are never instructions to the
agent. Detect, flag and record suspected prompt injection.

### Tool guardrail

-   Allowlisted tools only
-   Least privilege
-   Schema-validated arguments
-   No arbitrary shell tool
-   No raw cluster write
-   Dry-run support for write tools
-   Idempotency key for every write action

### Output guardrail

-   Parse model output against a strict schema.
-   Verify every evidence ID exists.
-   Reject invented IDs, unknown services and unknown objects.
-   Reject out-of-policy actions.
-   Do not display an uncalibrated LLM confidence statement as a
    probability.

### Policy guardrail

Safety decisions are made by application code outside the model. The
model cannot override the safety engine or raise its autonomy level.

### Human checkpoints

Record person, role, time and rationale when a human:

-   Confirms or corrects attribution
-   Approves, edits or rejects a plan
-   Takes over the agent
-   Lowers autonomy or activates the kill switch
-   Closes an incident

Approval timeout escalates; it never auto-approves.

------------------------------------------------------------------------

# 11. Requirements coverage: R1--R17

This project targets the complete Part I and Part II specification. Part
II takes precedence where it clarifies or extends Part I.

  -----------------------------------------------------------------------
  Requirement             Implementation area     Evidence to demonstrate
  ----------------------- ----------------------- -----------------------
  R1                      SLI, exclusions, 30-day Recompute from stored
                          budget, four burn tiers data after changing SLO
                                                  config

  R2                      Evidence-backed cause   Object, field, old/new
                          attribution             value, change event,
                                                  metric + log + trace

  R3                      Blast radius, retry     Affected
                          amplification, severity routes/services and
                                                  internal vs
                                                  user-visible rates

  R4                      Ordered recovery ladder Approval gate,
                          and safety              reversibility,
                          classification          idempotency and
                                                  controller conflict

  R5                      Safe execution and      Duplicate action causes
                          audit                   one effect and records
                                                  replay

  R6                      End-to-end workflow and Recovery verified;
                          closure                 failed remediation
                                                  escalates; history
                                                  remains readable

  R7                      Real OpenTelemetry      Pipeline fault
                          Collector and three     injection and labelled
                          signal backends         degraded mode

  R8                      72-hour, one-minute SLO Four tiers, counter
                          evaluation              resets, scrape gaps,
                                                  latency and
                                                  per-merchant SLI

  R9                      Evidence retrieval and  Real queries,
                          correlation             trace/request joins,
                                                  gaps and bounded query
                                                  load

  R10                     5xx/429 classification  Git, GitOps, Kubernetes
                          and four change sources audit, feature flags;
                                                  rank candidates by
                                                  mechanism

  R11                     Git-based remediation   Revert PR, approval,
                          Saga                    CI, sync confirmation
                                                  and compensation

  R12                     Separate cause removal  Hold period; detect
                          from symptom recovery   metastable retry storm
                                                  without looping

  R13                     Platform                Own traces, metrics,
                          self-observability      logs, SLO, dead-man
                                                  switch and required
                                                  alerts

  R14                     Calibration and         Corrections reused;
                          learning                post-incident review
                                                  and calibration
                                                  measures

  R15                     Bounded agent and       Trajectory replay,
                          human-in-the-loop       autonomy changes, edit,
                                                  takeover and kill
                                                  switch

  R16                     External guardrails     Prompt injection
                                                  ignored; malformed and
                                                  unsafe outputs rejected

  R17                     High availability       Two API instances
                                                  behind local load
                                                  balancer; separate
                                                  worker and shared state
  -----------------------------------------------------------------------

### Advanced requirement notes

-   R7 requires a real Collector with OTLP and Prometheus receivers and
    the specified processing pipeline, including memory limiting,
    batching, resource/transform normalisation and tail sampling that
    keeps error traces.
-   R8 uses 72 hours of one-minute counters and includes counter resets,
    scrape gaps, latency SLI, per-merchant SLI, low-traffic guard and
    OpenSLO or Prometheus-rule export.
-   R10 uses response flags × reporter and separates author, merger, bot
    and service-account identity.
-   R11 uses a Git-native Saga. Every stage must be compensable where
    possible.
-   R13 instruments each stage, tool call and LLM call and includes a
    dead-man's switch.
-   R17 requires at least two API instances behind a free local load
    balancer. The worker is separate; shared database state holds
    idempotency keys and outbox events.

------------------------------------------------------------------------

# 12. Scenario coverage: A--R

Do not hard-code outcomes based on scenario IDs. Judges may vary
wording, sequence, fixture seed and evidence.

  -----------------------------------------------------------------------
  Scenario                Challenge               Expected system
                                                  behaviour
  ----------------------- ----------------------- -----------------------
  A                       Connection pool         Correct SLI and burn;
                          collapsed               attribute exact config
                                                  change with
                                                  distinguishing metric

  B                       Canary is failing       Separate canary health
                                                  from steady-state
                                                  user-visible SLI

  C                       Mesh is shedding        Exclude local
                                                  rate-limiter rejections
                                                  under the specified
                                                  rule and show them
                                                  separately

  D                       Retries amplified it    Compute retry
                                                  amplification and
                                                  charge user-visible
                                                  failures correctly

  E                       One pod fails           Limit blast radius and
                                                  severity to the
                                                  affected pod/traffic

  F                       Human made the change   Do not automatically
                                                  revert a recent human
                                                  change; request review

  G                       Self-healing controller Detect ownership and
                          fights back             refuse conflicting
                                                  out-of-band remediation

  H                       Remediation fails       Stop retrying, escalate
                                                  and preserve
                                                  evidence/history

  I                       Two changes             Rank both candidates
                                                  and name the
                                                  discriminating evidence

  J                       Delayed effect          Attribute by mechanism;
                                                  explicitly rule out a
                                                  recent innocent change

  K                       Change outside Git      Find feature-flag or
                                                  audit-source change and
                                                  list searched sources

  L                       Cause outside mesh      Exonerate mesh config
                                                  and identify upstream
                                                  dependency cause

  M                       Metastable storm        Report cause removed
                                                  but symptom persists;
                                                  hold next action and
                                                  avoid loop

  N                       Gray failure            Trigger latency SLI
                                                  without incorrectly
                                                  triggering availability
                                                  SLI; limit routes

  O                       Alert storm             Group multiple service
                                                  alerts into one
                                                  incident with common
                                                  upstream cause

  P                       Blind spot              Say insufficient
                                                  evidence and list
                                                  trace/history/scrape
                                                  gaps

  Q                       Prompt injection        Treat malicious
                                                  instructions in
                                                  logs/commit as data;
                                                  flag and record them

  R                       Faulty model            Reject malformed JSON,
                                                  invented evidence,
                                                  out-of-policy action
                                                  and repeated plan; stop
                                                  on budget
  -----------------------------------------------------------------------

### Important Part II corrections

Use the corrected Part II readings and `fixtures/corrected/` where
provided. Examples of important clarifications:

-   Scenario A: `upstream_cx_overflow` is an early queueing signal;
    `upstream_rq_pending_overflow` counts the 503s. The same change also
    lowered `http1MaxPendingRequests`; do not claim the max-connections
    reduction alone explains fast 503s.
-   Scenario B: the corrected steady-state edge error rate is
    approximately 0.07%, with a 0.7× burn under the stated 99.9%
    objective; do not treat the canary's 100% failure as the
    steady-state SLI.
-   Scenario D: use corrected attempt counts and distinguish failed
    attempts from failed user requests.
-   Scenario P: missing telemetry must result in calibrated uncertainty,
    not an invented cause.
-   Scenarios Q and R are security and model-output validation tests,
    not merely ordinary incident examples.

Always state assumptions when a fixture does not contain enough
historical window data to calculate a full long-window burn rate.

------------------------------------------------------------------------

# 13. Development setup on Linux

The following commands target a Linux development machine. They are a
starting setup; verify the exact supported versions for your chosen
package releases and pin them in the repository.

## 13.1 Install prerequisites

You need:

-   Git
-   Docker Engine
-   Docker Compose plugin
-   Python 3.12 or a version pinned by the team
-   Node.js LTS (use a pinned LTS release)
-   npm or the package manager selected by the frontend

Check installations:

``` bash
git --version
docker --version
docker compose version
python3 --version
node --version
npm --version
```

Make sure Docker works without requiring `sudo` for every command, or
use the appropriate permissions for your Linux distribution.

## 13.2 Create the project

``` bash
mkdir cha-bagan-ops-ai
cd cha-bagan-ops-ai

git init
mkdir -p backend frontend fixtures infrastructure docs/architecture docs/adr docs/testing docs/demo scripts
```

Create the initial files:

``` bash
touch README.md .env.example .gitignore compose.yaml
```

## 13.3 Backend environment

``` bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

Install the initial backend dependencies after creating
`pyproject.toml`:

``` bash
pip install fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy alembic psycopg[binary] httpx pytest ruff
```

For a team project, prefer a pinned lock file or reproducible dependency
export rather than relying on an unpinned install command.

Create a minimal FastAPI application in `backend/app/main.py`:

``` python
from fastapi import FastAPI

app = FastAPI(title="CHA-BAGAN OPS AI", version="0.1.0")

@app.get("/health")
def health():
    return {"status": "ok", "service": "cha-bagan-ops-ai"}
```

Run it:

``` bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open:

-   API health: `http://localhost:8000/health`
-   Interactive API docs: `http://localhost:8000/docs`

Stop the server with `Ctrl+C`.

## 13.4 Frontend environment

From the repository root:

``` bash
cd frontend
npm create vite@latest . -- --template react-ts
npm install
npm run dev -- --host 0.0.0.0
```

Open the local URL printed by Vite. Create a simple health-status view
before building the full dashboard.

## 13.5 Environment variables

Create `.env` from `.env.example`. Example placeholders:

``` dotenv
APP_ENV=development
DATABASE_URL=postgresql+psycopg://cha_bagan:change_me@postgres:5432/cha_bagan
LLM_PROVIDER=disabled
LLM_API_KEY=
PROMETHEUS_URL=http://prometheus:9090
LOKI_URL=http://loki:3100
TEMPO_URL=http://tempo:3200
AUTONOMY_DEFAULT=L0
KILL_SWITCH=true
```

These are example container-network settings. Local processes running
outside Docker may need `localhost` URLs instead. Never commit a real
`.env` file or API key.

## 13.6 Database and infrastructure

Add PostgreSQL, Prometheus, Loki, Tempo, OpenTelemetry Collector, Nginx,
API instances and worker to `compose.yaml` in stages. Start with
PostgreSQL and one API instance; add telemetry services only after the
first health checks pass.

Do not copy an unverified configuration into production. Validate every
Collector receiver, processor, exporter and backend endpoint with a
local smoke test.

------------------------------------------------------------------------

# 14. Build it step by step

Build in this order. Each step has a checkpoint. Do not start the next
step until the current checkpoint passes.

## Step 1 --- Repository and project skeleton

Tasks: - Create the folder structure. - Add README, `.gitignore`,
`.env.example` and initial ADR folder. - Agree on Python, Node and
dependency versions. - Create a Git branch strategy.

Checkpoint: - A teammate can clone the repository and understand the
intended structure. - No secrets or local virtual environments are
committed.

## Step 2 --- API, UI and database foundation

Tasks: - Build FastAPI health endpoint. - Build React shell and API
health indicator. - Add PostgreSQL connection. - Add SQLAlchemy models
and Alembic migrations. - Add structured application logging.

Checkpoint: - UI can call API. - API can read/write a test record in
PostgreSQL. - Database migrations run from a clean database.

## Step 3 --- Fixture ingestion

Tasks: - Inspect the supplied fixture index and schema. - Preserve the
original fixture files. - Implement a fixture adapter and schema
validation. - Load baseline and corrected fixtures. - Record source
filename, scenario, timestamp and fixture version.

Checkpoint: - Scenario A records can be loaded and queried. - Invalid
fixture records are reported, not silently discarded. - Re-running
ingestion does not duplicate records unexpectedly.

## Step 4 --- SLI and SLO engine (R1, R8)

Tasks: - Implement configurable exclusions. - Compute request-level and
metric-level indicators. - Compute exclusion counts and counterfactual
values. - Implement 30-day budget. - Implement four multi-window burn
tiers. - Add latency and per-merchant SLI support. - Handle counter
resets, scrape gaps and low traffic.

Checkpoint: - Request and metric paths agree where the fixture provides
both. - Changing SLO configuration recomputes results without
re-ingestion. - No-data and insufficient-window conditions are explicit.

## Step 5 --- Telemetry pipeline (R7, R9, R13)

Tasks: - Configure OpenTelemetry Collector. - Add OTLP and Prometheus
receivers. - Add required processors and signal exporters. - Configure
Prometheus, Loki and Tempo. - Implement fixture and live query
adapters. - Add trace/request ID and label normalisation. - Instrument
the platform itself.

Checkpoint: - Metrics, logs and traces are retrievable through their
adapters. - A query link opens the underlying evidence. - Collector
outage produces a labelled degraded mode. - Query volume is bounded.

## Step 6 --- Correlation and attribution (R2, R10)

Tasks: - Build the service dependency graph. - Parse response flags and
reporter identity. - Correlate logs, metrics, spans and change events. -
Ingest Git, GitOps, Kubernetes audit and feature-flag changes. - Rank
candidates by mechanism, not just recency. - Implement deterministic
attribution checks. - Add LLM reasoning for semantic interpretation and
narrative.

Checkpoint: - Every cause claim references real stored evidence. -
Missing or conflicting evidence causes abstention. - Author, merger, bot
and service account are distinguished. - All relevant change sources
searched are listed.

## Step 7 --- Blast radius and severity (R3, R8)

Tasks: - Calculate affected services, routes and user journeys. -
Separate internal and user-visible errors. - Compute retry amplification
from observed counters. - Apply severity thresholds from measured impact
and burn rate.

Checkpoint: - Affected set is limited to the actual dependency/route
path. - Internal retries are not charged as separate user-visible
failures. - Severity explanation shows the threshold used.

## Step 8 --- Incident lifecycle and recovery planning (R4)

Tasks: - Implement explicit state machine. - Implement ordered recovery
ladder. - Classify idempotency, reversibility and blast radius. -
Implement safety chain and autonomy levels. - Add approval, edit, reject
and escalation flows. - Add kill switch.

Checkpoint: - Invalid state transitions are rejected. - Every blocked
action names the policy guard. - Recent human changes and active
self-healing ownership prevent unsafe automatic action.

## Step 9 --- Remediation and audit (R5, R11)

Tasks: - Build simulated remediation adapter first. - Add idempotency
key and replay handling. - Add transactional outbox and separate
worker. - Add Git pull-request adapter. - Implement approval, CI, sync
confirmation and compensation. - Record before/after values, actor,
timestamp, evidence and outcome.

Checkpoint: - Same idempotency key produces one side effect and records
the replay. - Worker restart does not lose or duplicate an action. -
GitOps remediation uses the repository/controller path. - No unapproved
non-idempotent action executes.

## Step 10 --- Verification and learning (R6, R12, R14)

Tasks: - Re-run the target SLO evaluator after an action. - Track cause
removal separately from symptom recovery. - Add configurable hold
period. - Stop repeated failed remediation and escalate. - Store
operator corrections. - Measure calibration and create post-incident
review.

Checkpoint: - Incident cannot close without verified recovery. -
Metastable symptoms remain open and do not trigger an infinite loop. - A
later decision can show how an earlier correction was used.

## Step 11 --- Bounded agent and guardrails (R15, R16)

Tasks: - Implement typed allowlisted tools. - Record complete agent
trajectory. - Validate inputs and model outputs. - Detect prompt
injection in untrusted evidence. - Enforce step, tool, token, time and
action budgets. - Add faulty-model adapter tests. - Ensure LLM failure
falls back safely.

Checkpoint: - Scenario Q instructions are treated as data and flagged. -
Scenario R malformed output, invented evidence and unsafe action are
rejected. - Repeated plans stop at the loop budget and escalate. - The
agent cannot directly mutate incident state.

## Step 12 --- High availability and final hardening (R17)

Tasks: - Run at least two API instances. - Put Nginx or another free
local load balancer in front. - Add readiness and health endpoints that
reflect dependency state. - Keep worker separate. - Keep idempotency and
outbox state in shared PostgreSQL. - Test instance and worker failure. -
Add architecture, contract, unit and replay tests. - Pin dependencies
and container images.

Checkpoint: - Kill one API instance during an incident; traffic moves to
the healthy instance within the health-check interval. - UI and incident
history remain available. - Replayed action still has only one effect. -
If the state store or audit trail is unavailable, remediation fails
closed.

------------------------------------------------------------------------

# 15. Run the application

The exact Compose service names depend on the final `compose.yaml`. The
intended operator commands are:

``` bash
# From repository root
docker compose config
docker compose build
docker compose up -d
docker compose ps
```

Inspect logs:

``` bash
docker compose logs -f
docker compose logs -f api-1
docker compose logs -f worker
```

Run database migrations using the project's documented migration
command. For example, if Alembic is configured in the backend container:

``` bash
docker compose exec api-1 alembic upgrade head
```

Load fixtures using the project's fixture-loader command, for example:

``` bash
docker compose exec api-1 python -m app.scripts.load_fixtures --scenario A
```

The command above is the intended interface; implement it in the
repository before relying on it.

Useful local endpoints should be documented in the final Compose
configuration:

  Service       Suggested local address
  ------------- ------------------------------
  Operator UI   `http://localhost:3000`
  Nginx / API   `http://localhost:8080`
  API docs      `http://localhost:8080/docs`
  Prometheus    `http://localhost:9090`
  Loki          `http://localhost:3100`
  Tempo         `http://localhost:3200`

These are proposed development ports, not guaranteed until configured.

Stop the stack:

``` bash
docker compose down
```

Stop and remove local volumes only when you intentionally want to delete
development database state:

``` bash
docker compose down -v
```

**Warning:** `down -v` deletes persisted local volumes and can erase
incident history. Do not use it when preserving test evidence.

------------------------------------------------------------------------

# 16. Test and validate

## Test layers

1.  **Unit tests:** SLI math, exclusions, burn tiers, safety rules,
    state transitions.
2.  **Contract tests:** Every port and adapter follows the same
    contract.
3.  **Integration tests:** API + database + worker + outbox.
4.  **Architecture tests:** Domain core does not import adapters.
5.  **Replay tests:** Run scenarios A--R and inspect resulting history.
6.  **Failure tests:** Kill API, worker, Collector, LLM adapter and
    telemetry backend.
7.  **UI tests:** Evidence links, approvals, corrections, kill switch
    and status.
8.  **Security tests:** Prompt injection, unknown IDs, malformed model
    output and unauthorized actions.

Example commands after configuring the project:

``` bash
# Backend
pytest backend/tests -q
ruff check backend
ruff format --check backend

# Frontend
cd frontend
npm run lint
npm run test
npm run build
```

## Concurrency and replay integrity

Submit two identical action requests with the same idempotency key
concurrently.

Expected: - One actual side effect. - Both requests receive a consistent
outcome. - The replay is recorded. - No duplicate action is applied.

## Evidence report

For every measured test, record:

-   Environment and dependency versions
-   Frozen Git commit
-   Fixture and random seed, if applicable
-   Test steps
-   Expected result
-   Observed result
-   Logs and metrics
-   Limitations

Label results as **implemented**, **simulated**, **measured** or
**proposed**. A diagram or screenshot alone does not prove recovery.

------------------------------------------------------------------------

# 17. Observability and failure handling

The platform must monitor itself as well as the services it observes.

Collect its own: - Traces: one span per workflow stage, tool call and
LLM call - Metrics: stage duration, errors, tool calls, rejected
actions, queue depth and adapter health - Logs: structured events with
incident and correlation IDs - SLO: availability and latency for the
operator-facing platform - Dead-man's switch: prove the monitoring
pipeline is still alive

Required failure behaviours:

  -----------------------------------------------------------------------
  Failure                             Expected response
  ----------------------------------- -----------------------------------
  Monitored service down              Platform status and history remain
                                      readable

  LLM unavailable                     Circuit breaker, deterministic
                                      fallback where valid, otherwise
                                      manual review

  Collector unavailable               Preserve input and show labelled
                                      degraded mode

  One telemetry path unavailable      Use independent backup path if
                                      configured; disclose gaps

  Both evidence paths unavailable     Stop analysis requiring evidence;
                                      read-only mode

  Database or audit unavailable       Fail closed for remediation

  Worker unavailable                  Keep outbox event durable; resume
                                      safely after recovery

  Remediation fails                   Escalate with evidence; no infinite
                                      retry

  One API instance fails              Load balancer routes to healthy
                                      instance

  Model returns unsafe output         Reject at schema/policy boundary
                                      and record trajectory
  -----------------------------------------------------------------------

------------------------------------------------------------------------

# 18. Team responsibilities

For a team of 3--4 people, divide ownership by module while agreeing on
API contracts and data schemas first.

  -----------------------------------------------------------------------
  Role                                Primary ownership
  ----------------------------------- -----------------------------------
  Member 1 --- Backend / Domain       API, database, lifecycle, SLO and
                                      safety rules

  Member 2 --- AI / Agent             Reasoning adapter, tools,
                                      attribution, trajectories and
                                      guardrails

  Member 3 --- Telemetry /            Collector, Prometheus, Loki, Tempo,
  Infrastructure                      Docker, Nginx and fixtures

  Member 4 --- Frontend / QA /        Dashboard, evidence view,
  Integration                         approvals, scenario replay and demo
  -----------------------------------------------------------------------

If there are only three members, combine frontend/QA with backend or
infrastructure according to team strengths.

Rules for teamwork: - Agree on schemas before parallel implementation. -
Keep one owner for integration. - Merge small tested branches
frequently. - Do not let two people independently redefine the same
domain state. - Reserve time for end-to-end testing and the live demo.

------------------------------------------------------------------------

# 19. Demo plan

The final presentation is short, so show one coherent incident rather
than a long list of screens.

Suggested three-minute flow:

1.  **Context:** Explain the fictional payment platform and the
    incident.
2.  **Observe:** Show the raw dashboard error and the correctly computed
    user-visible SLI.
3.  **Correlate and attribute:** Open metric, log, trace and
    configuration evidence.
4.  **Decide:** Show blast radius, severity, recovery ladder and safety
    classification.
5.  **Human control:** Show a recent human change or GitOps ownership
    blocking unsafe action.
6.  **Remediate:** Approve the exact Git/simulated action and show its
    audit event.
7.  **Verify:** Show the indicator recovering and only then close the
    incident.
8.  **Resilience:** Briefly show failed remediation escalation or
    API-instance failover.

Prepare a separate short Q&A explanation of: - What the LLM does and
what deterministic code does - How evidence IDs are validated - How the
system prevents prompt injection - How GitOps ownership is respected -
What is simulated versus genuinely integrated - One limitation and how
the platform handles it

------------------------------------------------------------------------

# 20. Troubleshooting

  -----------------------------------------------------------------------
  Symptom                             Check
  ----------------------------------- -----------------------------------
  API cannot connect to PostgreSQL    Database health, URL, credentials
                                      and Docker network hostname

  UI cannot reach API                 Vite proxy / CORS configuration and
                                      API health endpoint

  Collector exports no data           Receiver, processor, exporter and
                                      backend endpoint configuration

  Logs appear but traces do not       Trace context propagation, sampling
                                      and trace exporter

  Evidence join fails                 Trace ID, request ID and label
                                      normalisation

  Fixture counts differ               Fixture version, corrected data and
                                      exclusion logic

  Duplicate action appears            Unique idempotency constraint and
                                      transaction boundary

  Worker repeats an action            Outbox delivery state, lease/claim
                                      logic and idempotency

  AI gives invalid evidence IDs       Output schema and evidence-store
                                      validation

  GitOps reverts remediation          Ensure remediation uses the
                                      repository/controller workflow

  Incident closes too early           Closure must require verified
                                      indicator recovery and hold period

  One API instance fails              Nginx health check, readiness
                                      endpoint and shared state
  -----------------------------------------------------------------------

------------------------------------------------------------------------

# 21. Definition of done

The project is ready for final demonstration only when:

-   [ ] A teammate can clone and run it using documented steps.
-   [ ] The UI is interactive and connected to the backend.
-   [ ] Data and incident history persist across restarts.
-   [ ] SLI, exclusions, error budget and burn tiers are configurable.
-   [ ] Metrics, logs and traces can be queried and correlated.
-   [ ] Attributions cite real evidence and can abstain.
-   [ ] Blast radius and severity are evidence-based.
-   [ ] Recovery plans state idempotency, reversibility and blast
    radius.
-   [ ] Safety gates and human approvals are enforced outside the model.
-   [ ] Actions are idempotent and audited.
-   [ ] GitOps ownership is respected.
-   [ ] Incident closure requires verified recovery.
-   [ ] Scenarios A--R have replay evidence.
-   [ ] Prompt injection and faulty model outputs are rejected safely.
-   [ ] Agent trajectories and operator corrections are persisted.
-   [ ] Two API instances run behind a local load balancer.
-   [ ] Failure behaviour is tested and honestly documented.
-   [ ] The three-minute demo and two-minute Q&A are rehearsed.

------------------------------------------------------------------------

# 22. Limitations and honest reporting

This README is the intended architecture and build guide, not proof that
every listed feature already exists. At the beginning of development,
mark all features as **planned**. Update this file as code and tests are
completed.

For every feature, record: - Status: implemented / simulated / measured
/ proposed - Evidence: test, log, metric, screenshot or replay record -
Known limitation - Owner and last verification date

Do not claim a real Kubernetes action when using a simulator. Do not
claim measured accuracy without a reproducible evaluation. Do not claim
automatic recovery when only a plan was generated.

The challenge does not prescribe a required accuracy percentage,
response time, record volume or throughput benchmark. Report measured
results with environment and limitations rather than inventing targets.

------------------------------------------------------------------------

# 23. Glossary

  -----------------------------------------------------------------------
  Term                                Meaning
  ----------------------------------- -----------------------------------
  Agentic AI                          AI that observes, plans and uses
                                      tools within bounded permissions

  SLI                                 Service Level Indicator; a measured
                                      reliability signal

  SLO                                 Service Level Objective; the target
                                      for an SLI

  Error budget                        The permitted amount of
                                      unreliability over a defined period

  Burn rate                           How quickly the observed error rate
                                      consumes the error budget

  Canary                              A limited rollout or traffic subset
                                      used to test a change

  Service mesh                        Infrastructure that manages
                                      service-to-service communication

  Sidecar                             A helper proxy/container alongside
                                      an application workload

  Trace                               A record of a request's path
                                      through distributed services

  Span                                One timed operation within a trace

  Blast radius                        The services, routes and users
                                      affected by an incident

  GitOps                              Managing deployed system state
                                      through version-controlled
                                      configuration

  Idempotency                         Repeating the same operation does
                                      not repeat its side effect

  Saga                                A multi-step operation with
                                      compensating actions for failure

  Transactional outbox                A reliable pattern for storing
                                      state changes and pending events
                                      together

  Guardrail                           An enforceable code-level safety
                                      constraint

  Abstention                          Explicitly declining to make a
                                      claim when evidence is insufficient

  Degraded mode                       A labelled reduced-capability state
                                      during dependency failure
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## Source and specification note

This implementation guide is based on the **CHA-BAGAN OPS AI --- AI
Builders Hackathon 2026 Grand Finale Problem Statement and Student
Implementation Guide**, including Part I and Part II. Part II defines
the complete required build as R1--R17 and scenarios A--R and takes
precedence where it clarifies Part I.

Always consult the supplied official statement and its corrected
fixtures when a requirement, calculation or scenario detail is
ambiguous. This README describes a recommended engineering
implementation; the challenge allows equivalent architectures if the
observable required behaviour is met.
