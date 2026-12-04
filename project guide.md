# CHA-BAGAN OPS AI — Winning Architecture & Step-by-Step Development Plan

এই প্রজেক্টটি এমনভাবে তৈরি করা হবে, যাতে শুধু একটি সুন্দর AI dashboard না হয়; বরং judges-দের সামনে একটি **working, intelligent, safe and fully demonstrable Agentic AI system** উপস্থাপন করা যায়।

প্রজেক্টের নাম **CHA-BAGAN OPS AI** — একটি Agentic AI Incident Commander for a Service Mesh।

---

## 1. প্রথমে বুঝে নিই আমাদের কী তৈরি করতে হবে

আমাদের hypothetical company হলো Kolapata Pay। তাদের payment platform-এ একাধিক microservice রয়েছে।

ধরো:

- `payments-api` 503 error দিচ্ছে।
- Dashboard বলছে payments-api সমস্যা করছে।
- কিন্তু প্রকৃত সমস্যা payments-api-তে নয়।
- `ledger-service`-এর connection pool configuration 200 থেকে 20 করা হয়েছে।
- AI-কে বুঝতে হবে কোন configuration change সমস্যাটি তৈরি করেছে।
- তারপর নিরাপদে recovery plan তৈরি করতে হবে।
- কোনো human engineer বা GitOps controller যদি সেই পরিবর্তনের মালিক হয়, তাহলে AI নিজে থেকে action নিতে পারবে না।

**আমাদের মূল লক্ষ্য:**

## Observe → Attribute → Decide → Remediate → Verify

| Stage | Name | অর্থ |
| ----- | ---- | ---- |
| 01 | **Observe** | সমস্যা শনাক্ত |
| 02 | **Attribute** | মূল কারণ খোঁজা |
| 03 | **Decide** | নিরাপদ সিদ্ধান্ত |
| 04 | **Remediate** | সমাধান প্রয়োগ |
| 05 | **Verify** | সমাধান যাচাই |

এই পাঁচটি stage-ই আমাদের সম্পূর্ণ system-এর backbone।

এখানে সবচেয়ে গুরুত্বপূর্ণ বিষয় হলো: **AI-কে শুধু সমস্যার উত্তর দিতে হবে না, বরং কখন action নেওয়া উচিত নয় সেটাও বুঝতে হবে।**

---

## 2. Complete system architecture — First to Last

এখন আমরা পুরো system-টি কীভাবে কাজ করবে তার architecture দেখব।

PDF-এর Part II অনুযায়ী একটি গুরুত্বপূর্ণ বিষয় আছে: **আমাদের target শুধু R1–R6 নয়, R1–R17 এবং Scenario A–R।** Part II-এর advanced requirements-ই এখানে final specification। (PDF pages 41–45)

এজন্য architecture-টি দুই ভাগে সাজানো হয়েছে:

1. Data collection and processing architecture.
2. Agentic AI, safety and remediation architecture.

### A. Overall architecture diagram

```mermaid
flowchart TB
    subgraph L1["1. DATA COLLECTION LAYER"]
        FIX["Scenario A-R Fixtures"]
        OTEL["OpenTelemetry Collector"]
        PROM["Prometheus Metrics"]
        LOKI["Loki Logs"]
        TEMPO["Tempo Traces"]
        GIT["Git / GitOps Changes"]
        K8S["Kubernetes Audit / Feature Flags"]
    end

    subgraph L2["2. DOMAIN CORE - PYTHON"]
        ING["Telemetry Ingestion"]
        SLO["SLO & Error Budget Engine"]
        COR["Evidence Correlation Engine"]
        ATT["AI Attribution Engine"]
        BLAST["Blast Radius Engine"]
        POL["Safety Policy Engine"]
        VER["Verification Engine"]
    end

    subgraph L3["3. BOUNDED AGENT"]
        PLAN["Agent Planner"]
        TOOLS["Allowlisted Tools"]
        GUARD["Guardrails & Output Validation"]
        HUMAN["Human Approval / Kill Switch"]
    end

    subgraph L4["4. REMEDIATION"]
        PR["Git Revert Pull Request"]
        SYNC["GitOps Sync"]
        SIM["Simulated Cluster Adapter"]
    end

    subgraph L5["5. PERSISTENT STORAGE"]
        PG[("PostgreSQL")]
        OUTBOX["Transactional Outbox"]
        AUDIT["Audit / Agent Trajectory"]
    end

    subgraph L6["6. APPLICATION"]
        NGINX["Nginx Load Balancer"]
        API1["API Instance 1"]
        API2["API Instance 2"]
        WORKER["Background Worker"]
        UI["React Operator Dashboard"]
    end

    FIX --> OTEL
    OTEL --> PROM
    OTEL --> LOKI
    OTEL --> TEMPO
    PROM --> ING
    LOKI --> ING
    TEMPO --> ING
    GIT --> COR
    K8S --> COR

    ING --> SLO
    SLO --> COR
    COR --> ATT
    ATT --> BLAST
    BLAST --> POL
    POL --> VER

    VER --> PLAN
    PLAN --> TOOLS
    TOOLS --> GUARD
    GUARD --> HUMAN
    HUMAN --> PR
    HUMAN --> SIM
    PR --> SYNC
    SIM --> VER

    TOOLS --> OUTBOX
    POL --> PG
    AUDIT --> PG
    OUTBOX --> WORKER
    WORKER --> PG
    PG --> UI

    NGINX --> API1
    NGINX --> API2
    API1 --> UI
    API2 --> UI
```

এটি আমাদের target architecture। PDF-এর page 42–44-এ OpenTelemetry, তিনটি telemetry backend, Hexagonal Architecture, safety chain এবং bounded agent-এর architecture দেখানো হয়েছে।

### B. Architecture-এর প্রতিটি layer কী করবে?

| Layer         | Technology               | কাজ                            |
| ------------- | ------------------------ | ------------------------------ |
| Frontend      | React + TypeScript       | Operator dashboard             |
| Backend       | Python + FastAPI         | API এবং business logic         |
| Database      | PostgreSQL               | Incident, audit, history       |
| Metrics       | Prometheus               | SLO এবং error budget           |
| Logs          | Loki                     | Proxy/application logs         |
| Traces        | Tempo                    | Distributed traces             |
| Collection    | OpenTelemetry Collector  | তিন ধরনের telemetry সংগ্রহ     |
| AI            | LLM + Python rules       | Reasoning ও attribution        |
| Agent         | Custom bounded agent     | Observe, plan, act, reflect    |
| Worker        | Python background worker | Async processing               |
| Load balancer | Nginx                    | Multiple API instances         |
| Deployment    | Docker Compose           | Local multi-service deployment |

**Recommendation:** এই stack দিয়েই শুরু করব। সব technology একসঙ্গে install করব না। ধাপে ধাপে integrate করব।

---

## 3. Recommended technology stack

এখানে কিছু technology বিশেষভাবে গুরুত্বপূর্ণ।

**React + TypeScript**

Dashboard, incident timeline, evidence viewer, approval panel এবং live status তৈরি করতে।

বাংলা: Judges যেন একটি professional, interactive control room দেখতে পান।

**Python + FastAPI**

আমাদের main backend এবং AI orchestration-এর জন্য।

বাংলা: সব business rules এবং agent-এর কাজ এখান থেকে নিয়ন্ত্রণ হবে।

**OpenTelemetry Collector**

Metrics, Logs এবং Traces গ্রহণ ও process করবে।

বাংলা: System-এর বিভিন্ন জায়গা থেকে evidence সংগ্রহ করবে।

**Prometheus**

Time-series metrics, SLI, SLO এবং burn rate calculation-এর data source।

**Loki + Tempo**

Loki logs রাখবে এবং Tempo traces রাখবে। দুটিই evidence correlation-এ কাজে লাগবে।

**PostgreSQL**

সব গুরুত্বপূর্ণ incident, decisions, action records, audit trail এবং agent trajectories persistent রাখবে।

**Docker Compose**

Local machine-এ পুরো architecture চালানোর জন্য।

---

## 4. The most important part: Our AI architecture

এখানেই আমাদের অন্য সাধারণ dashboard project থেকে আলাদা হতে হবে।

আমরা শুধু ChatGPT API connect করে একটি chatbot তৈরি করব না। PDF-এ স্পষ্ট বলা আছে, chatbot দিয়ে incident সম্পর্কে প্রশ্নের উত্তর দেওয়া যথেষ্ট নয়। AI-কে operational workflow-এর অংশ হতে হবে।

আমাদের AI-কে চারটি গুরুত্বপূর্ণ বিষয়ে reasoning করতে হবে:

1. **Log interpretation:** Proxy log-এর অস্পষ্ট message থেকে failure mode বুঝতে হবে।
2. **Configuration reasoning:** Git commit এবং configuration diff পড়ে বুঝতে হবে পরিবর্তনটি ভুল নাকি deliberate emergency mitigation।
3. **Trace correlation:** কোন service আসল bottleneck, কোনটি শুধু error পাচ্ছে তা বুঝতে হবে।
4. **Causal explanation:** Evidence-সহ operator-কে সিদ্ধান্ত বুঝিয়ে বলতে হবে।

### আমাদের agent design

```mermaid
flowchart TD
    A["Incident Detected"] --> B["Triage Agent"]
    B --> C["Evidence Collection Tools"]
    C --> D["Attribution Agent"]
    D --> E["Evidence Validation"]
    E --> F["Planner Agent"]
    F --> G["Safety Guardrails"]
    G --> H{"Human Approval Needed?"}
    H -- Yes --> I["Operator Review"]
    H -- No --> K["Allowlisted Action"]
    I -- Approved --> K
    I -- Rejected --> J["Manual Review"]
    K --> L["Verifier Agent"]
    L --> M{"SLO Recovered?"}
    M -- Yes --> N["Incident Closure"]
    M -- No --> O["Escalate"]
```

**Important:** একাধিক AI agent ব্যবহার করতে পারি, কিন্তু প্রথমে একটি bounded agent এবং typed tools তৈরি করব। পরে Triage, Attribution, Planner ও Verifier-কে আলাদা role হিসেবে সাজাব।

### Agent autonomy levels

| Level | Agent permission                      |
| ----- | ------------------------------------- |
| L0    | শুধু observe করবে                     |
| L1    | Suggest করবে, human confirm করবে      |
| L2    | Human approval নিয়ে action করবে       |
| L3    | নির্দিষ্ট safe action নিজে করতে পারবে |

এখানে Kill Switch থাকবে। Operator চাইলে যেকোনো সময় agent-কে L0-তে নামিয়ে দিতে পারবে।

---

## 5. Requirements mapping — R1 to R17

আমাদের architecture যেন কোনো requirement miss না করে, তাই এই mapping follow করব।

| Requirement | What we will implement             | Technology              |
| ----------- | ---------------------------------- | ----------------------- |
| R1          | SLI, SLO, exclusions, error budget | Python                  |
| R2          | Root cause attribution             | AI + Rules              |
| R3          | Blast radius and severity          | Python                  |
| R4          | Recovery ladder and safety         | Policy Engine           |
| R5          | Idempotent remediation and audit   | PostgreSQL              |
| R6          | End-to-end verification            | Agent + Simulator       |
| R7          | Telemetry collection               | OpenTelemetry           |
| R8          | Advanced SLO evaluation            | Prometheus              |
| R9          | Evidence correlation               | PromQL, LogQL, TraceQL  |
| R10         | Multi-source attribution           | AI + Git + Audit        |
| R11         | Git-based Saga remediation         | Git + Pull Requests     |
| R12         | Cause removal vs symptom recovery  | Verification Engine     |
| R13         | Self-monitoring                    | OpenTelemetry           |
| R14         | Learning and calibration           | PostgreSQL + AI         |
| R15         | Bounded agent and human review     | Agent Orchestrator      |
| R16         | External guardrails                | Python Policy Engine    |
| R17         | High availability                  | Nginx + 2 API instances |

**বিশেষভাবে মনে রাখবে:** R11-এ শুধু configuration rollback করলেই হবে না। Git-based remediation flow, pull request, approval, CI, GitOps sync এবং verification-এর পুরো process দেখাতে হবে।

---

## 6. Backend architecture — How we organize our code

আমাদের backend হবে modular এবং professional। সব code একটি `main.py` ফাইলে লিখব না।

প্রস্তাবিত folder structure:

```
cha-bagan-ops-ai/
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── dashboard/
│   │   ├── incidents/
│   │   ├── approvals/
│   │   └── evidence/
│   └── package.json
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── domain/
│   │   │   ├── incidents/
│   │   │   ├── slo/
│   │   │   ├── attribution/
│   │   │   ├── remediation/
│   │   │   └── safety/
│   │   │
│   │   ├── agents/
│   │   │   ├── orchestrator.py
│   │   │   ├── triage.py
│   │   │   ├── attribution.py
│   │   │   ├── planner.py
│   │   │   └── verifier.py
│   │   │
│   │   ├── tools/
│   │   ├── adapters/
│   │   │   ├── metrics/
│   │   │   ├── logs/
│   │   │   ├── traces/
│   │   │   ├── git/
│   │   │   └── remediation/
│   │   │
│   │   ├── guardrails/
│   │   ├── database/
│   │   ├── workers/
│   │   └── main.py
│   │
│   └── tests/
│
├── fixtures/
│   ├── scenario-A.json
│   ├── scenario-B.json
│   └── ...
│
├── infrastructure/
│   ├── docker-compose.yml
│   ├── otel-collector.yml
│   ├── prometheus.yml
│   ├── loki.yml
│   ├── tempo.yml
│   └── nginx.conf
│
├── docs/
│   ├── architecture.md
│   └── ADR/
│
├── .env.example
├── README.md
└── requirements.txt
```

এটি Hexagonal Architecture বা Ports and Adapters pattern অনুসরণ করবে।

এর মানে আমাদের মূল business logic কোনো specific database, LLM, Git client অথবা telemetry vendor-এর ওপর নির্ভর করবে না। Adapter পরিবর্তন করলেও মূল logic পরিবর্তন করতে হবে না।

PDF-এর page 42–43-এ এই architecture এবং প্রয়োজনীয় design patterns বিস্তারিত বলা হয়েছে।

---

## 7. Database design — What information we must store

PostgreSQL-এ অন্তত নিচের logical tables থাকবে:

| Table              | Purpose                  |
| ------------------ | ------------------------ |
| services           | Service information      |
| requests           | Request observations     |
| metric_series      | Metrics                  |
| logs               | Log evidence             |
| traces             | Trace spans              |
| config_revisions   | Configuration changes    |
| slo_configs        | SLO settings             |
| incidents          | Incident records         |
| attributions       | AI findings              |
| remediation_plans  | Recovery plans           |
| approvals          | Human approvals          |
| audit_events       | Complete audit history   |
| agent_trajectories | Agent execution history  |
| corrections        | Operator corrections     |
| outbox_events      | Reliable action dispatch |

সবচেয়ে গুরুত্বপূর্ণ তিনটি বিষয়:

- Evidence ID অবশ্যই database-এ থাকতে হবে।
- Agent-এর প্রতিটি action record করতে হবে।
- একই action পুনরায় চালানো হলে যেন duplicate execution না হয়।

---

## 8. Safety architecture — Our competitive advantage

এই অংশে বিশেষ মনোযোগ দিতে হবে।

আমরা এমন AI তৈরি করব না যে সবসময় নিজেকে সঠিক মনে করে।

উদাহরণ:

**Incident detected**

SEV-1

**AI attribution**

`DestinationRule/ledger-service`

`maxConnections: 200 → 20`

**AI recommendation**

Restore previous configuration through Git revert PR.

**BLOCKED — Human ownership detected**

A human changed this configuration 22 minutes ago and it matches the emergency pattern.

**System decision**

Do not execute automatically. Request human approval.

### Safety chain

1. Human change recency check.
2. Emergency change check.
3. GitOps self-heal ownership check.
4. Sync window check.
5. Idempotency check.
6. Blast radius check.
7. Autonomy level check.
8. Approval check.

```mermaid
flowchart LR
    S1["1. Human change recency"] --> S2["2. Emergency change"]
    S2 --> S3["3. GitOps self-heal ownership"]
    S3 --> S4["4. Sync window"]
    S4 --> S5["5. Idempotency"]
    S5 --> S6["6. Blast radius"]
    S6 --> S7["7. Autonomy level"]
    S7 --> S8["8. Approval"]
    S8 --> OK["Execute allowlisted action"]
```

আরেকটি বিষয়: Logs এবং Git commit messages-এ যদি AI-কে নির্দেশ দেওয়ার মতো লেখা থাকে, সেগুলোকে data হিসেবে বিবেচনা করতে হবে, instruction হিসেবে নয়। এটি Scenario Q-এর গুরুত্বপূর্ণ পরীক্ষা।

PDF pages 43–44-এ এই guardrails নির্দিষ্ট করে দেওয়া হয়েছে।

---

## 9. Development roadmap — Follow this exact order

আমরা একসঙ্গে সবকিছু তৈরি করব না। একটি working system তৈরি করে তার ওপর পরবর্তী features যোগ করব।

### Phase 1 — Foundation

*Start here*

- Project repository তৈরি
- React frontend setup
- FastAPI backend setup
- PostgreSQL connection
- Docker Compose setup
- Database models and migrations

### Phase 2 — Data pipeline

- Scenario A–H fixtures load
- Scenario I–R fixtures organize
- Request observations parser
- Metrics ingestion
- Logs ingestion
- Traces ingestion
- OpenTelemetry Collector

### Phase 3 — Intelligence engine

- SLI calculation
- SLO and error budget
- Multi-window burn rate
- Evidence correlation
- AI root cause attribution
- Blast radius calculation
- Severity classification

### Phase 4 — Agentic AI

- Agent orchestrator
- Typed tools
- Triage and attribution roles
- Recovery planner
- Safety policy engine
- Human approval
- Kill switch

### Phase 5 — Remediation

- Simulated cluster adapter
- Git adapter
- Revert pull request
- Idempotency
- Transactional outbox
- Verification
- Incident closure

### Phase 6 — Advanced requirements

- R13 self-monitoring
- R14 learning and calibration
- R15 bounded agent
- R16 security guardrails
- R17 multiple API instances
- Nginx load balancing

### Phase 7 — Final preparation

- Test all scenarios A–R
- Test LLM failure
- Test worker failure
- Test duplicate actions
- Test human approval
- Prepare 3-minute demo
- Prepare 2-minute Q&A

একটি গুরুত্বপূর্ণ technical note: Part II-এর errata অনুযায়ী Part I-এর কিছু scenario explanation সংশোধিত হয়েছে। তাই calculations এবং expected results-এর জন্য corrected Part II specification ব্যবহার করব, পুরোনো উদাহরণ অন্ধভাবে অনুসরণ করব না।

---

## 10. What will make our project stand out?

শুধু requirements পূরণ করাই যথেষ্ট নয়। Judges-এর সামনে আমাদের technical decisions দৃশ্যমান করতে হবে।

নিচের পাঁচটি বিষয়কে বিশেষ গুরুত্ব দেব:

**1. Evidence-first AI**

প্রতিটি AI conclusion-এর সঙ্গে metric, log, trace এবং configuration change-এর evidence link থাকবে।

**2. Explainable decisions**

AI কেন কোনো service-কে culprit হিসেবে চিহ্নিত করেছে এবং অন্য সম্ভাবনাগুলো কেন বাদ দিয়েছে, সেটি দেখাবে।

**3. Real agent behaviour**

Agent নিজে evidence সংগ্রহ করবে, analysis করবে, plan তৈরি করবে এবং অনুমোদিত tools ব্যবহার করবে।

**4. Strong safety**

Human approval, kill switch, prompt-injection protection, idempotency এবং action limits থাকবে।

**5. Fault-tolerant application**

একটি API instance বন্ধ হলেও অন্য instance কাজ করবে। AI বা telemetry backend unavailable হলে system manual review mode-এ যাবে।

---

## 11. Our first implementation target

### STEP 01 — Build the foundation before touching AI

প্রথমে নিচের architecture চালু করতে হবে:

```mermaid
flowchart LR
    Browser --> Nginx
    Nginx --> FastAPI1["FastAPI 1"]
    Nginx --> FastAPI2["FastAPI 2"]
    FastAPI1 --> PostgreSQL[("PostgreSQL")]
    FastAPI2 --> PostgreSQL
    Worker --> PostgreSQL
    FixtureLoader["Fixture Loader"] --> PostgreSQL
```

প্রথম milestone-এর acceptance criteria:

- Browser থেকে dashboard open হবে।
- Backend API response দেবে।
- PostgreSQL-এ data save হবে।
- Fixture load করলে scenario records database-এ যাবে।
- দুইটি API instance কাজ করবে।
- একটি API বন্ধ করলেও অন্যটি response দিতে পারবে।

এরপর SLO engine তৈরি করা হবে। AI পরে যুক্ত করা হবে।

---

**আমাদের লক্ষ্য শুধু একটি project submit করা নয়। এমন একটি system তৈরি করা, যেটি আমরা judges-এর সামনে confidently explain, demonstrate এবং defend করতে পারব।**

একটি বিষয় মনে রাখবে: কোনো architecture জেতার নিশ্চয়তা দেয় না, কিন্তু এই পরিকল্পনাটি official requirements-কে কেন্দ্র করে তৈরি এবং আমাদের কাজকে সঠিক দিকে রাখবে।
