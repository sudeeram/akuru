# AKURU and OpenClaw architecture

Prepared: 2026-11-01, from the repository, deployment configuration and recorded production verification. This is a software/deployment overview, not a fresh inspection of the VM.

Solid arrows below describe AKURU's implemented topology. AI provider calls require credentials and enabled feature/release gates; their presence in the diagram does not claim that every AI feature is enabled in production.

## AKURU software and deployment

```mermaid
flowchart TB
    People["Admin · Parent · Student<br/>Web / tablet / mobile browser"]
    AI["OpenAI APIs<br/>Only when configured and enabled"]

    subgraph OCI["OCI Ubuntu server"]
        N["Nginx<br/>HTTPS entry point · HTTP redirects to HTTPS"]
        Web["React + TypeScript portal<br/>Vite / Vinext<br/>TanStack Router + Query<br/>Loopback :5181"]
        API["FastAPI API<br/>Loopback :8000<br/>Session authentication · CSRF · role checks"]
        Core["Domain services<br/>Accounts / family isolation / enrolments<br/>Textbook topics / review / publication<br/>Flashcards / assessments / mastery / study plans<br/>Tutor sessions / text / voice capability gates"]
        Retrieval["Grounded retrieval<br/>Published versions · eligible topics<br/>Exact citations and source access"]
        Router["AI provider / account router<br/>Priority · failover · structured validation<br/>Usage / provenance / release gates"]
        DB[("PostgreSQL + pgvector<br/>Authoritative records and embeddings")]
        Redis[("Redis<br/>Document queue · rate limits")]
        Files[("Private local document storage<br/>Outside Git checkout<br/>/data/akuru/documents or configured path")]
        Worker["Background worker<br/>PDF / OCR / extraction<br/>Document processing · worked-answer jobs"]
        OC["OpenClaw Gateway — installed<br/>Separate Docker container<br/>Network disabled · no published ports<br/>No AKURU / database / document mounts"]

        N -->|Portal routes| Web
        N -->|/api/v1| API
        API --> Core
        Core --> Retrieval
        Core --> DB
        Retrieval --> DB
        Core --> Files
        Core --> Redis
        Redis --> Worker
        Worker --> DB
        Worker --> Files
        Core --> Router
        Worker --> Router
    end

    People -->|HTTPS| N
    Web -->|Browser API calls through Nginx| N
    Router -->|Conditional provider requests| AI
    classDef isolated fill:#fff3cd,stroke:#a66a00,color:#523600;
    class OC isolated;
```

The browser fetches private learning assets through authenticated APIs; it never receives filesystem access, database credentials or unrestricted storage keys. PostgreSQL remains authoritative; Redis is not the master record of jobs, content or student performance. Local filesystem storage is primary in the deployment; the storage abstraction also supports optional OCI Object Storage. Encrypted backups and protected runtime environment files live outside the source checkout. Nginx is the public application boundary; SSH remains an operator-only administration path.

## Planned OpenClaw connection

Every dotted connection and the integration/plugin components below are **planned**, not active. OpenClaw's current `network_mode: none` must be deliberately replaced by reviewed restricted networking before any external connection can work.

```mermaid
flowchart LR
    Student["Student's Telegram account"]
    Telegram["Telegram Bot API<br/>Private messages only"]

    subgraph OC["OpenClaw container — planned connected mode"]
        Gateway["Gateway + Telegram channel<br/>Separate sessions per sender"]
        Plugin["AKURU Quick Mock plugin<br/>Trusted sender context<br/>Bounded, typed tools"]
        Agent["Exam practice agent<br/>Generate mock · ask questions<br/>Mark submitted answers · feedback"]
        State[("Isolated temporary mock state<br/>Paper / answers / results<br/>Per-student isolation and expiry")]
    end

    subgraph AK["AKURU FastAPI boundary"]
        Integration["Restricted integration APIs<br/>Revocable service credential<br/>Student–Telegram pairing / revocation"]
        Authorization["Authoritative authorization<br/>Linked active student · enrolled subject<br/>Grade / cumulative term coverage<br/>Published, approved eligible sources"]
        Context["Bounded source context<br/>Textbook / specification evidence<br/>Past-paper questions<br/>Mark schemes / examiner reports"]
    end

    Provider["OpenClaw's configured AI provider<br/>Separate provider authentication"]
    Student -.-> Telegram
    Gateway -.->|Outbound long polling — no new public ingress| Telegram
    Gateway -.-> Plugin
    Plugin -.->|Authenticated calls carrying trusted sender identity| Integration
    Integration -.-> Authorization
    Authorization -.-> Context
    Context -.->|Authorized evidence returned to plugin| Plugin
    Plugin -.-> Agent
    Agent -.-> Provider
    Agent -.-> State
    Agent -.->|Questions and post-submission feedback| Gateway
```

### Responsibility split

- **AKURU** owns identity, linking, enrolments, published sources, access rules and the evidence supplied to OpenClaw. The model cannot choose a different student's identity.
- **OpenClaw** would run the temporary Telegram practice conversation and use its own configured provider to create and mark the mock from authorized evidence. It receives no direct database or document-directory access.
- **Temporary Telegram results** remain in isolated plugin state and do not update AKURU PostgreSQL assessment records, mastery or study plans under the current plan. AKURU can retain safe pairing/audit/invocation metadata without storing the mock conversation or answers.
- **Account separation** uses trusted numeric Telegram sender IDs paired with AKURU students, not Telegram usernames or model-supplied student IDs. Each call rechecks authorization and revocation.

For example, a student's Chemistry request first resolves the paired AKURU account and eligible scope; only then does the plugin receive a bounded evidence package. Another student's chat has its own session and temporary answers. Formal AKURU web assessments continue through AKURU's own assessment workflow.

## References

- [AKURU software architecture](01-system-architecture.md)
- [OpenClaw recorded installation and security upgrade](../openclaw/docs/02-openclaw-installation.md)
- [Current isolated Compose configuration](../openclaw/deploy/compose.yaml)
- [Planned integration APIs and identity pairing](../openclaw/todo/planned/03-AKURU-INTEGRATION-APIS.md)
- [Planned plugin and Telegram Quick Mock](../openclaw/todo/planned/04-PLUGIN-AND-TELEGRAM-QUICK-MOCK.md)
- [Evaluation and release gates](../openclaw/todo/planned/05-EVALUATION-AND-RELEASE.md)
