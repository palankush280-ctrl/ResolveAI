# Architecture

```mermaid
flowchart LR
    C([Customer]) --> PORTAL[Customer portal at /]
    S([Staff]) --> CONSOLE[Staff console at /console/]
    PORTAL -->|customer session cookie| API[FastAPI backend<br/>two sign-ins, roles, rate limits]
    CONSOLE -->|staff session cookie| API
    API --> G
    subgraph Agents [LangGraph agent team]
        G[Guard] --> T[Triage] --> SU[Supervisor] --> K[Knowledge - RAG] --> A[Action] --> R[Reply] --> Q[QA] --> F[Finalize]
    end
    G -. attack or legal threat .-> E[Escalate to a human]
    SU -. angry or unclear .-> E
    K -. not covered by policy .-> E
    Agents -. any system error .-> E
    Q -. failed twice, use safe template .-> R
    A --> TL[Tool layer in code<br/>ownership, policy rules,<br/>limits, audit log]
    TL --> DB[(SQLite: shop data, users, tickets)]
    TL -- above the limit or unclear --> AP[(Human approval queue)]
    K --> VDB[(Chroma: policy index)]
    AP --> CONSOLE
    AP -. decision and reply .-> PORTAL
```

## Two sites, two sign-ins

| | Customer portal (`/`) | Staff console (`/console/`) |
|---|---|---|
| Sign-in | `/auth/login`, customers only, with sign-up | `/staff/auth/login`, staff only, no sign-up |
| Cookie | `resolveai_session` | `resolveai_staff` |
| Can | send requests, see own requests, orders and the team's replies | approve or reject, reply to handed-over requests, see traces, activity and quality |
| Admins also | | manage the team |

The cookies are separate, so one browser can be signed in to both, and a customer session can never reach a staff page (and the other way round). A token placed in the wrong cookie is refused. Identity comes from the session, never from a request body, so nobody can act as another customer by typing a different email.

## Closing the loop

A request that needs a person is linked to its approval (`tickets` and `approvals` share the ticket id). When a person approves, rejects, or replies, the customer's request is updated to *Resolved* with the person's message, and the customer's page refreshes on its own while a request is waiting.

## The rule that shapes everything

**The model proposes, code decides.** Language models can be talked into things, so every rule that matters is plain Python that no message can argue with:

| Concern | Where it is enforced |
|---|---|
| Who are you? Can you see this page? | `src/auth.py`, `src/api.py`: sessions, roles |
| Whose order is this? | `src/tools/common.py`: identity from the session, never from the ticket |
| Is a refund allowed, and for how much? | `src/tools/orders.py`: the refund policy as code |
| Does a human need to approve? | `src/tools/refunds.py`: above $50 or unclear cases go to the queue |
| Which tools may the model call? | `src/tools/registry.py` allowlist, plus a per-case allowlist in `src/agents/action.py` |
| Can an attack reach the model? | `src/guardrails.py`: injection and legal checks run before any LLM call |
| Does personal data reach the model or logs? | `src/pii.py`: masked first, in prompts, traces and stored tickets |
| Can the reply promise something untrue? | `src/agents/qa.py`: rule checks, then a safe template fallback |
| What if the model or a service is down? | `src/graph.py`: any failing step escalates to a human instead of crashing |
| How long can one ticket run? | `src/agents/supervisor.py`: hard 14-step budget, then escalate |

## Agents

| Agent | Job | Uses an LLM? |
|---|---|---|
| Guard | normalize, detect injection and legal threats, mask PII, extract order IDs | no |
| Triage | classify intent, sentiment, what the customer wants | yes |
| Supervisor | build the plan, escalate angry or unclear tickets, enforce the step budget | no |
| Knowledge | answer from policy with citations | yes |
| Action | choose a step from an allowlist; code fills arguments and amounts | only when there is a real choice |
| Reply | write the message from verified facts | yes, with template fallback |
| QA | block false promises and PII leaks | no |
