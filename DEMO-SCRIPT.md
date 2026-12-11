# Senate Demo: Presenter Flow

**OpenShift AI: Models-as-a-Service, Token Management, and Agentic AI for Developers**

| | |
|---|---|
| Duration | ~42 min (+ optional 4-min chargeback lab, + Q&A) |
| Audience | Senate IT leadership, platform/security teams, application developers |
| Cluster | `aromerot.redhat-openshift.com` (OpenShift 4.22, OpenShift AI 3.4) |
| Helper | `./demo.sh` (run from the repo root; uses your `oc` login for admin views, throwaway logins for personas) |

> **Presenting from two screens:** the lab guide at `https://maas.apps.aromerot.redhat-openshift.com/labs.html` (what to click and run, with deep links) and the speaker notes in `presenter/speaker-notes.pdf`. Both are generated from `presenter/flow.py` (`python3 presenter/flow.py`, then rebuild the landing image). This file stays the long-form reference; keep them in step.

> **The story in one line:** *One governed platform where the AI team serves models once, every office gets fair, metered access with their own keys, and developers build tool-using agents on top, all on infrastructure the Senate controls.*

---

## Contents
1. [Pre-demo checklist (T-60 min)](#1-pre-demo-checklist-t-60-min)
2. [Act 0: Framing (3 min)](#act-0-framing-3-min)
3. [Act 1: Models-as-a-Service (10 min)](#act-1-models-as-a-service-10-min)
4. [Act 2: Token management (12 min)](#act-2-token-management-12-min)
5. [Act 3: Agentic AI for developers (15 min)](#act-3-agentic-ai-for-developers-15-min)
6. [Act 4 (optional): Chargeback, the bill (4 min)](#act-4-optional-chargeback-the-bill-4-min)
7. [Close (2 min)](#close-2-min)
8. [If something breaks](#if-something-breaks)
9. [Likely questions](#likely-questions)
10. [After the demo: cost & teardown](#after-the-demo-cost--teardown)

---

## 1. Pre-demo checklist (T-60 min)

### Reset and health
```bash
oc login --web https://api.aromerot.redhat-openshift.com:6443   # your admin login
./demo.sh reset            # wipes every trace of earlier runs (~70 s), then runs preflight: must end with READY FOR DEMO
./demo.sh matrix           # optional: expect the access table in Act 2 (all ✔/✘ exactly as shown there)
```
`reset` returns the environment to a never-used state:
- re-applies the subscription tiers from git, which undoes Act 2e
- deletes every persona API key; the Llama Stack service key stays
- deletes agent responses, conversations, vector stores and uploaded files
- replaces the notebook with the clean copy, with no outputs, checkpoints or saved layout, and restarts the workbench and Llama Stack
- restarts the staffer's and developer's playgrounds (kept, chat history cleared)
- logs the personas out everywhere
- waits out the one-minute token window

Run it after every dry run and once more before the customer arrives, **then** log in the browser tabs below. Logging in first would just get you logged out by the reset.

The helper commands (`preflight`, `ask`, `burst`, `matrix`) clean up after themselves, so their throwaway keys never show up in a persona's key list. Only `./demo.sh key` leaves a key, because you asked for one.
If preflight shows a GPU node missing, see [If something breaks](#if-something-breaks). **GPU nodes cannot be guaranteed to come back after scale-down**, so don't scale down the day before.

### Warm the models
The first request after a long idle period can be slower. Run `./demo.sh ask senate-aicoe gpt-oss-20b "Reply OK"` and the same for `granite-3-3-8b-instruct`.

### Browser tabs (in this order)
Use **three separate browser profiles or windows** (or one normal and two private) so the three logins don't collide:

| Tab | URL | Logged in as |
|---|---|---|
| A | `https://maas.apps.aromerot.redhat-openshift.com/` (landing page) | n/a |
| B | `https://console-openshift-console.apps.aromerot.redhat-openshift.com` | **you** (admin) |
| C | `https://rh-ai.apps.aromerot.redhat-openshift.com` | **you** (admin) |
| D | OpenShift AI dashboard | **senate-staffer** (login provider **senate-demo**) |
| E | OpenShift AI dashboard → Projects → `senate-demo-dev` → workbench **Senate Agent Lab** → open | **senate-developer** |

Persona passwords: `05-identity/.credentials` (local only, never committed).

### Terminal
Large font, dark theme, `cd` to the repo root. Pre-type nothing secret on screen. Your `oc` login expires about daily, so run `oc login --web …` the morning of the demo, or every `demo.sh` command fails with *Unauthorized*. `demo.sh` never needs a persona login from you: it signs in as personas with throwaway sessions.

**Login cues:** every step below starts with a 🔑 line. **SWITCH →** means change tab or login before you start that step; *Stay* means keep the current one. The lab guide shows the same as a yellow *Switch to…* box, and the speaker notes as a black SWITCH bar.

### Notebook prep
In tab E, open `senate-agent-lab.ipynb`. After `reset` it has no outputs and a fresh kernel. Create a fresh developer key now (`./demo.sh key senate-developer`) and keep it in your clipboard manager, ready for the notebook's key prompt. (Or create it live in Act 1 as the developer, which is the better story.)

---

## Act 0: Framing (3 min)

> 🔑 **SWITCH →** **Tab A - MaaS Landing Page** · no login (public page)

**Show:** Tab A (landing page).

**Say:**
- "Every office wants GenAI. What we hear from Senate IT is three concerns: **control** (where does the data go?), **cost** (GPUs are scarce and expensive; who pays for what?), and **sprawl** (every team standing up its own model, its own keys, its own rules)."
- "What you'll see today runs entirely on this OpenShift cluster: the models, the gateway, the agent framework, the tools. Nothing calls a public AI API."
- "Three parts: **Models-as-a-Service** (serve once, share safely), **token management** (fair, enforced budgets per tier), and **agentic AI** (how developers build on top)."

---

## Act 1: Models-as-a-Service (10 min)

### 1a. The platform view (admin) — 3 min
> 🔑 **SWITCH →** **Tab B - OpenShift Console** · you (admin), then **Tab C - OpenShift AI (admin)** · you (admin)

**Show:** Tab B (OpenShift console) → *Compute → Nodes*. Switch the filter dropdown from **Name** to **Label** and enter `nvidia.com/gpu.present=true`.

> **About this label:** Node Feature Discovery (NFD) scans each node's PCI devices and labels nodes that have an NVIDIA card (`feature.node.kubernetes.io/pci-10de.present=true`; 10de is NVIDIA's PCI vendor ID). The NVIDIA GPU Operator keys off that label: it installs the driver, container toolkit and device plugin only on those nodes and sets `nvidia.com/gpu.present=true`. It's the reliable GPU filter because node names (`ip-10-0-…`) don't say anything about hardware.
>
> Click into a node. Three different things, don't mix them up on screen:
>
> | What | Where | Example (A10G node) |
> |---|---|---|
> | `nvidia.com/gpu.product`, `nvidia.com/gpu.count` | Node **labels** (Details tab), set by the GPU Operator; they describe the hardware | `NVIDIA-A10G`, `4` |
> | `nvidia.com/gpu` | Node **Capacity / Allocatable** (further down): the resource the scheduler counts | `4` |
> | `nvidia.com/gpu: 1` | The **model pod's** `resources.limits`: what each model asks for | `1` |
>
> Show the request: `oc get pods -n senate-demo-models -o 'custom-columns=MODEL POD:.metadata.name,GPUS REQUESTED:.spec.containers[*].resources.limits.nvidia\.com/gpu,NODE:.spec.nodeName'`
>
> Talking point: "The node advertises its GPUs as a resource, `nvidia.com/gpu`: four on this one. Each model's pod asks for `nvidia.com/gpu: 1`, and the scheduler places it on a node with a free GPU. No one hand-assigns hardware."
>
> Terminal fallback: `oc get nodes -l nvidia.com/gpu.present=true -L nvidia.com/gpu.product,nvidia.com/gpu.count,node.kubernetes.io/instance-type`

**Say:** "Three GPU servers: an 8× L40S node running a large coding model, and two nodes our AI team added for this demo, with 1× L40S and 4× A10G. GPUs are the scarcest resource we have."

**Show:** Tab C (OpenShift AI dashboard, admin) → Projects → `senate-demo-models` → *Models* **[verify in dry run]**.
Fallback (terminal):
```bash
oc get llminferenceservice -n senate-demo-models; oc get llminferenceservice qwen3-coder-next-nvfp4 -n demo-models
```
**Say:** "Five models: IBM Granite for everyday staff work, OpenAI's open-weight gpt-oss for agents, a Qwen coding model, and Granite Guardian for guardrails. All are served with vLLM on OpenShift AI, from Red Hat's validated model images."

### 1b. The consumer view (staffer) — 4 min
> 🔑 **SWITCH →** **Tab D - OpenShift AI (senate-staffer)** · **senate-staffer** (login provider *senate-demo*). Fallback in the terminal: your admin `oc` login; `demo.sh` signs in as the persona for you.

**Show:** Tab D (logged in as `senate-staffer`) → **Gen AI studio → AI asset endpoints**, project **Senate Demo - Staff Workspace** (`senate-demo-staff`). **Expected:** one model, `granite-3-3-8b-instruct`, Ready.

**Say:** "A staffer signs in with their normal identity. They see a catalog, not infrastructure. No GPUs, no YAML. And they only see what their tier allows: **one** model. The developer sees four here; the AI Center of Excellence sees all five. Same page, filtered by subscription."

> AI asset endpoints and Playground are project-scoped. Without a project the staffer gets "You must create a project to begin"; their project comes from `05-identity/20-staff-project.yaml`.

**Show:** **Gen AI studio → API keys → Create** **[verify in dry run]**. Name it `demo`, and copy it.

**Say:** "Every key is **personal** and bound to the person's subscription tier. When someone leaves, their keys go with them. No shared credentials pasted into scripts."

Fallback (terminal): `./demo.sh key senate-staffer`

### 1c. It's just an OpenAI-compatible API — 3 min
> 🔑 **SWITCH →** **Terminal** · your admin `oc` login; `demo.sh` signs in as senate-staffer for you (no browser change). Optional Playground: Tab D - OpenShift AI (senate-staffer).

**Show:** Terminal.
```bash
./demo.sh ask senate-staffer granite-3-3-8b-instruct "In two sentences, what is a Senate cloture vote?"
```
**Expected:** `HTTP 200` and a two-sentence answer.

**Say:** "Standard OpenAI API. Anything that speaks OpenAI (Python SDKs, LangChain, VS Code assistants, commercial tools) points at this URL and works. No code changes, no vendor lock-in."

Optional: show the **Playground** in Gen AI studio (Tab D, Staff Workspace) with Granite 8B. The staffer's and developer's playgrounds are pre-created (`./demo.sh playgrounds`). Reset keeps them and restarts them, so chat history is cleared. If the page ever shows **Create playground**, run `./demo.sh playgrounds` (~30 s). The developer's playground is in *Senate Demo - Developer Workspace*, not *Agents*, where developers only have view rights.

---

## Act 2: Token management (12 min)

### 2a. Tiers — 2 min
> 🔑 **SWITCH →** **Tab A - MaaS Landing Page** · no login. Optional subscription YAML: Tab C - OpenShift AI (admin) or Tab B - OpenShift Console · you (admin).

**Show:** Tab A (landing page), scroll to the **Subscription tiers** table.

Then click **Access control** (top right of the table): every cell flips from its token budget to what the gateway returns for that persona, ✔ 200 or ✘ 403, the same as `./demo.sh matrix` in 2b. Click **Token budgets** to flip back. Direct link: `https://maas.apps.aromerot.redhat-openshift.com/#access`.

| Tier (group) | Granite 8B | Granite 4 Tiny | gpt-oss 20B | Qwen3 Coder | Guardian |
|---|---|---|---|---|---|
| Senate Staff (Basic) | 5K/min | ✘ | ✘ | ✘ | ✘ |
| Committee Developers (Standard) | 50K | 50K | 250K | 20K | ✘ |
| AI Center of Excellence (Premium) | 500K | 500K | 500K | 500K | 500K |

**Say:** "The AI Center of Excellence defines **who can use which model** and **how many tokens per minute**. Tiers map to groups that already exist in the identity system."

**Show (admin, optional):** Tab B → *Home → Search* → `MaaSSubscription` in `models-as-a-service` → `senate-demo-staff` → YAML. Point at `tokenRateLimits: limit: 5000, window: 1m` and `tokenMetadata.costCenter`.

### 2b. Access control — 3 min
> 🔑 **SWITCH →** **Terminal** · your admin `oc` login; `demo.sh` signs in as each persona for you.

**Show:** Terminal.
```bash
./demo.sh matrix
```
**Expected:**
```
persona          granite-3-3-  granite-4-0-  gpt-oss-20b   qwen3-coder-  granite-guar
senate-staffer   ✔ 200         ✘ 403         ✘ 403         ✘ 403         ✘ 403
senate-developer ✔ 200         ✔ 200         ✔ 200         ✔ 200         ✘ 403
senate-aicoe     ✔ 200         ✔ 200         ✔ 200         ✔ 200         ✔ 200
```
**Say:** "Same endpoints, three identities, three different answers. A 403 means *not in your subscription*. It's decided at the gateway, before a request ever reaches a GPU."

### 2c. Budgets enforced live — 4 min
> 🔑 Stay: Terminal

**Show:** Terminal.
```bash
./demo.sh burst senate-staffer
```
**Expected (≈40 s):**
```
wave 1  t= 13s  6×200   (2250 tokens served so far)
wave 2  t= 25s  6×200   (4500 tokens served so far)
wave 3  t= 37s  6×200   (6750 tokens served so far)
wave 4  t= 38s  0×200  6×429 Too Many Requests
→ senate-staffer's tier budget for granite-3-3-8b-instruct is exhausted; the gateway rejects calls before they reach the GPU.
```
**Say:**
- "This simulates several people in one office, or a runaway script, hammering the model."
- "Look at **wave 4: rejected in under a second**. The gateway counts **tokens**, not just requests, and stops the staffer at their budget. The GPU stays free for everyone else. One noisy neighbor can't starve the Senate."
- "Budgets reset every minute. Every request is attributed to a person, a tier and a cost center, which is the basis for showback and chargeback."

> **Presenter notes**
> - Requests already in flight are allowed to finish, so usage can briefly exceed the limit (6,750 vs 5,000). That's expected; the *next* request is blocked.
> - If you re-run the burst, wait **60 seconds** first so the window resets.
> - Changes to tiers take **up to ~60 s** to apply (authorization cache).

### 2d. Showback: who used what — 2 min
> 🔑 **SWITCH →** **Tab C - OpenShift AI (admin)** · **you (admin)**. Not Tab D - OpenShift AI (senate-staffer): the Usage dashboard is admin-only.

**Show:** Tab C (OpenShift AI dashboard, **admin**) → **Observe & monitor → Dashboard → Usage**. Set **Time period** to *Last 1 hour* (or *Last 5 minutes*) so only today's demo traffic shows.

**Say:** "Every token from the last few minutes, attributed: the staffer we just throttled, the developer, by subscription and model. Filter by user or tier, and export to CSV for showback to finance."

Point at **Total rate limited**: that's the staffer's burst from 2c.

> **Presenter notes**
> - Technology Preview in OpenShift AI 3.4, positioned for showback, not invoices (Prometheus estimates, default retention 14 days here).
> - Metrics land within ~30–60 s of a request. If the tables look empty, widen the time period.
> - `./demo.sh reset` can't erase metrics history, which is why you narrow the time period.

### 2e. (Optional) Change a tier live — 1 min
> 🔑 Stay: Tab C - OpenShift AI (admin) · you (admin), then the terminal for the burst

Edit `senate-demo-staff` in the console and set `limit: 20000`. Wait 60 s, re-run the burst, and it now goes further. **Set it back to 5000 afterwards.**

---

## Act 3: Agentic AI for developers (15 min)

> 🔑 **SWITCH →** **Tab E - Jupyter Notebooks** · **senate-developer** (Senate Agent Lab notebook). Stay here through 3d.

**Say:** "Now the developer's day. They've got a workbench in their project, which is a governed Jupyter environment on the same cluster. They're going to build an agent that answers real questions about the Senate using **live** data."

### 3a. Section 1, "Connect to Models-as-a-Service" (3 min)
- **pip install cell**: packages are preinstalled, so it runs in ~2 s.
- **Key prompt cell**: paste the developer's API key. **Expected:** catalog of 4 models with `ready=True`.
  **Say:** "The developer only sees what their tier allows to call. Same key, same governance as the staffer, different tier."
- **First chat cell**: Granite answers the cloture question. Point at `usage`: "every token is metered."

### 3b. Section 2, "Token management in action" (1 min)
**Expected:** 8× `200 OK`.
**Say:** "Developers get a bigger budget. This burst runs clean. We saw the staffer's limit earlier."

### 3c. Section 3, "Build an agent" (7 min)
**Say (on the `agent_client` cell):** "This is **Llama Stack**, the agent API that ships with OpenShift AI. One API for models, agents, tools, RAG and safety. Note the header: the developer's **own MaaS key** travels with every agent call, so agent usage is metered against *their* tier."

**Say (before the first `ask(...)`):** "We gave the agent an **MCP server**, the Model Context Protocol, the open standard for connecting agents to tools. This one exposes public senate.gov and GovInfo data: senators, committee rosters, this week's hearings, bill status."

- **`r1 = ask(...)`:** *"What hearings are scheduled for the rest of this week?"*
  **Expected:** `🔧 list_committee_hearings(...)` then a day-by-day list (Judiciary, Commerce, Intelligence, Aging, Veterans' Affairs, Armed Services, HSGAC, HELP…) citing `senate.gov/.../hearings.xml`.
  **Say:** "The model *decided* to call the tool, read live data, and cited the source. That's this week's actual schedule."
- **`r2 = ask(...)`:** follow-up: chair and ranking member of Judiciary and the ranking member's other committees.
  **Expected:** tools `get_committee` → `find_senator_committees`; Grassley (Chair), Durbin (Ranking), plus Durbin's other assignments with sources.
  **Say:** "Multi-turn, multi-step: it chained two tools on its own, and remembered the context from the previous question."
- **`r3 = ask(...)`:** S. 5 status.
  **Expected:** `get_bill` → Laken Riley Act, Sen. Britt, 53 cosponsors, Public Law 119-1 (latest action 2025-01-29).

### 3d. Section 4, "RAG" (3 min)
- **Vector store cell:** downloads the enrolled text of S. 5 from GovInfo into a **vector store** that Llama Stack manages (embeddings run on-cluster, CPU).
- **`r4 = ask(...)`:** *"What must DHS do…? Who sponsored it and how do I contact their office?"*
  **Expected:** `📄 file_search` calls over the bill text **plus** `🔧 get_bill` and `🔧 list_senators`, then an answer that quotes the bill, names Sen. Britt and gives her office phone, with citations.
  **Say:** "Document knowledge *and* live systems in one answer. Swap the bill for your office's policy manuals, CRS reports or constituent-case data, and the documents never leave this cluster."

### 3e. (Optional) Sandboxed agent: enforceable boundaries — 4 min
> 🔑 **SWITCH →** **Terminal** · your admin `oc` login (the `openshell` CLI uses its own client certificate). Hands-on notebook: Tab E - Jupyter Notebooks · senate-developer.

**Say:** "Agents act on their own, so 'the prompt says don't' isn't a control. OpenShell, the open-source agent sandbox from NVIDIA with Red Hat as a founding contributor, enforces it from *outside* the agent."

**Show:** Terminal.
```bash
./demo.sh sandbox          # agent asked to read senate.gov AND google.com
```
**Expected:** `🔧 fetch_url(https://www.senate.gov) → HTTP 200`, `🔧 fetch_url(https://www.google.com) → BLOCKED/FAILED: … Permission denied`, then an honest answer that Google was unreachable, with `tokens: … metered by MaaS`.

```bash
./demo.sh sandbox-logs     # the audit trail (OCSF events)
```
Point at the three kinds of decision:
- `ALLOWED … python3.12 -> www.senate.gov:443 [policy: senate_public_sources]`: an allow-listed source.
- `ALLOWED POST …/gpt-oss-20b/v1/chat/completions [policy: _provider_senate_maas]`: the model call through MaaS.
- `DENIED … python3.12 -> www.google.com:443`: everything else is denied by default. Nobody had to write a "block Google" rule.

**Say:**
- "The policy is **default-deny**. This agent may read senate.gov and GovInfo and call one model endpoint, and nothing else. It isn't trusting the agent to behave."
- "The agent never holds the real API key. It sees a placeholder, and the sandbox proxy injects the key only on the approved MaaS endpoint, so a compromised agent can't exfiltrate it."
- "Rules are per **binary**: even `curl` inside the same sandbox is denied senate.gov, because only the agent's Python is allowed."
- "And it's still governed: the agent's tokens are metered against the developer tier in MaaS, and show up in the Usage dashboard."

**Optional live change** (policies hot-reload, no restart):
```bash
openshell policy update senate-agent --add-endpoint www.congress.gov:443:read-only:rest:enforce --binary /usr/bin/python3.12 --wait
./demo.sh sandbox "Fetch https://www.congress.gov and summarize it in one sentence."
```
Then remove it again: `openshell policy update senate-agent --remove-endpoint www.congress.gov:443 --wait`.

**Hands-on version:** in tab E, open `openshell-sandbox-lab.ipynb`. The agent tries the **Google Custom Search API** and is refused. Raw Python and `curl` show it's the policy, not the model. You open `www.googleapis.com` for Python only, watch Google answer (`400 API key not valid`), and close it again. Every revision is listed by `openshell policy list`. `openshell policy list senate-agent` shows every revision, so the change itself is audited.

> **Presenter notes:** OpenShell is a Developer Preview in OpenShift AI 3.5. This cluster runs the midstream build (gateway `0.1.7-rhaiv.0`) on OpenShift AI 3.4, so present it as "what's coming", not a supported feature. Setup: `06-sandbox/README.md`.

### 3f. (Optional) Same agent, no code: Playground + MCP — 3 min
> 🔑 **SWITCH →** **Tab D - OpenShift AI (senate-developer)** · **senate-developer**: open it in Tab E's browser profile (or sign Tab D out of senate-staffer first), project **Senate Demo - Developer Workspace**

**Show:** **Gen AI studio → AI asset endpoints → MCP servers**: **senate-data** is listed, status healthy. Then **Playground** (same project), pick **gpt-oss-20b**, turn on the **senate-data** MCP server, and ask *"What Senate committee hearings are scheduled for the rest of this week?"*

**Expected:** a `list_committee_hearings` tool call in the chat, then this week's hearings with senate.gov sources (same as `r1` in the notebook). **[verify in dry run]**

**Say:**
- "Same MCP server the developer used in code, now in the platform's catalog. The platform team curates this list: tools aren't self-published to everyone."
- "Anyone with access can try an agent with live Senate tools without writing a line of code. When it works, the notebook shows them the code."

> **Presenter notes:** the catalog is the ConfigMap `gen-ai-aa-mcp-servers` in `redhat-ods-applications` (`03-agents/30-mcp-dashboard-registry.yaml`); the dashboard never discovers MCP servers by itself. Use gpt-oss-20b: Granite models don't do MCP tool calls reliably here.

**Wrap Act 3:** "About 20 lines of standard OpenAI-style code. No AI platform team ticket was needed. The developer got a key, a workbench and an agent API, and governance came along automatically."

---

## Act 4 (optional): Chargeback, the bill (4 min)

### 4a. From showback to a bill — 2 min
> 🔑 **SWITCH →** **Terminal** · your admin `oc` login

```bash
./demo.sh chargeback 45m          # pick a window that starts after your reset
open /tmp/senate-chargeback.csv   # the CSV finance would get (Numbers / Excel)
```
**Expected** (amounts depend on the session):
```
COST CENTER    SUBSCRIPTION             USER              MODEL                      CALLS  429s    TOKENS       COST
ai-coe         senate-demo-aicoe        senate-aicoe      granite-3-3-8b-instruct        1              64    $0.0000
committee-dev  senate-demo-developers   senate-developer  gpt-oss-20b                   60          93,624    $0.1123
committee-dev  senate-demo-developers   senate-developer  granite-3-3-8b-instruct       19           6,384    $0.0038
senate-staff   senate-demo-staff        senate-staffer    granite-3-3-8b-instruct       52    12    18,350    $0.0110
                                                                                     TOTAL   118,422    $0.1272
```
**Say:**
- "Showback told us who used what. Chargeback puts a price on it. Every office's subscription carries its **cost center**, and every token the gateway counts is tagged with it. No spreadsheets, no log scraping."
- "Here's the bill for this session: the staffer we throttled, with their 429s, and the developer's agent runs, by cost center, person and model."
- "Look at the biggest line: the **agent**. Agents use many times the tokens of a chat, because every tool step is another model call. That's why per-tier budgets matter before agents go into production."
- "The rate card is yours: GPU amortization, power, support. Change one file and the bill reprices."

### 4b. It's just metrics, with a cost-center label — 2 min
> 🔑 **SWITCH →** **Tab B - OpenShift Console** · you (admin)

**Show:** Tab B → *Observe → Metrics*, run the query below (the lab guide has a link with it filled in), and point at the `cost_center` label. Then the `tokenMetadata.costCenter` field on the `senate-demo-staff` MaaSSubscription.
```
sum by (cost_center, user, model) (increase(authorized_hits{user!=""}[1h]))
```
**Say:** "Nothing proprietary: Prometheus metrics with the cost center attached at the gateway. Your FinOps tooling can pull it from the API on a schedule. The AI CoE sets the cost center once, on the subscription, and every new user in that group is billed correctly from their first token."

> **Presenter notes**
> - Rates are illustrative: `02-maas/rate-card.tsv` (USD per 1M tokens). Put the customer's numbers in if you know them.
> - On-cluster tokens are cheap, so the amounts are small. The point is attribution. "Why so cheap?": owned GPUs, and the rate card is where amortization goes.
> - The report reads Limitador's counters through Thanos (`02-maas/chargeback.py`): the billing-grade source, not the Tech Preview dashboard. Counters first seen inside the window are counted from zero.
> - Run it after Act 3, so the developer's agent traffic is on the bill.

---

## Close (2 min)

> 🔑 **SWITCH →** **Tab A - MaaS Landing Page** · no login

**Say:**
1. **Serve once, share safely.** One GPU pool, a model catalog, personal keys.
2. **Fair and accountable.** Per-tier model access and token budgets enforced at the gateway, with attribution for chargeback.
3. **Developers move fast inside the guardrails.** Llama Stack + MCP + RAG on the same platform.
4. **Your infrastructure, your data.** Runs anywhere OpenShift runs, including air-gapped and FIPS environments.

Architecture, if asked:
```
 Staff / Developers / Apps ──(personal API key)──►  MaaS Gateway  (Gateway API + Red Hat Connectivity Link)
                                                    │  Authorino: key → user → group → allowed models     (401/403)
                                                    │  Limitador: tokens/min per subscription per model    (429)
                                                    ▼
             ┌──────────── KServe LLMInferenceService (vLLM) on GPU nodes ────────────┐
             │ Granite 3.3 8B │ Granite 4 Tiny │ gpt-oss 20B │ Qwen3 Coder │ Guardian │
             └─────────────────────────────────────────────────────────────────────────┘
                                                    ▲
 Developer workbench ──► Llama Stack (agents, RAG, vector store, embeddings) ──► MCP: senate-data (senate.gov, GovInfo)
```

---

## If something breaks

| Symptom | Likely cause | Fix (fast) |
|---|---|---|
| `000` / no response from `demo.sh` | Laptop/VPN network blip | Re-run the command. Check `curl -s https://maas.apps.aromerot.redhat-openshift.com/maas-api/health` |
| 403 for a model that should work | Tier change < 60 s ago (auth cache) | Wait 60 s and retry |
| Burst never hits 429 | Window didn't reset, or the model is slow | Wait 60 s; run `WAVE=10 ./demo.sh burst senate-staffer` |
| Agent cell returns `500 … Too Many Requests` | Developer exhausted their gpt-oss budget (agents use ~10K tokens per step) | Wait 60 s and re-run the cell. *Talking point: budgets apply to agents too.* |
| Agent answers without calling tools | Model choice (Granite models don't do MCP tool calls reliably here) | Keep `AGENT_MODEL = "maas-gpt-oss-20b/gpt-oss-20b"` |
| Notebook can't reach Llama Stack | NetworkPolicy | Check `spec.network.allowedFrom.namespaces` includes `senate-demo-dev` in `03-agents/10-llama-stack.yaml` |
| A GPU node is gone | Scaled down / AWS reclaimed | `./demo.sh gpu-up`, but capacity is **not guaranteed**. Use `01-gpu/zone-hunt.sh` to search across instance types and zones |
| Leftovers from a dry run on screen (old keys, outputs, extra vector stores) | Skipped the reset | `./demo.sh reset`, then log the tabs in again |
| Workbench stopped | Idle culling | Dashboard → `senate-demo-dev` → start **Senate Agent Lab** (~1 min) |

---

## Likely questions

**Does any data leave the cluster?** No model calls leave the cluster. The only outbound calls in this demo are the MCP tool fetching *public* senate.gov / GovInfo pages, and that's a tool choice, not a platform requirement. Internal MCP servers work the same way.

**Can this run air-gapped or with FIPS?** Yes. OpenShift and OpenShift AI support disconnected installs, models ship as OCI images (mirrorable), and OpenShift runs in FIPS mode. (We've validated FIPS 140-3 on ROSA GovCloud for other workloads.)

**How do budgets map to chargeback?** Each subscription carries `organizationId` and `costCenter`, and every request's tokens are attributed per user, subscription and model. You saw this in the Usage dashboard (2d), with CSV export for showback, and as a priced bill per cost center in Act 4 (`./demo.sh chargeback`), which reads the gateway rate-limiter's (Limitador's) counters directly. The dashboard is a Technology Preview and positioned for showback.

**Can we also offer commercial models (OpenAI, Anthropic, Azure) under the same governance?** Yes. MaaS has an `ExternalModel` resource, so external providers sit behind the same keys, tiers and limits, and the platform holds the provider credentials, not the user.

**How are keys managed?** Self-service in the dashboard, hashed at rest, maximum 90-day expiry (configurable), and revocable. Identity comes from your existing IdP (Entra ID, Okta, Keycloak, LDAP).

**Guardrails?** Granite Guardian is deployed for harm/risk detection; TrustyAI guardrails and Llama Stack shields plug it in front of agents.

**Why several models?** Right-sizing: small models for everyday staff work (cheap, fast), larger reasoning models for agents, specialized models for code. The platform lets you route each tier to the right cost/quality point.

**Do we have to train the models on Senate data? How is that data secured?** No training is needed. The models stay general-purpose, and Senate documents are brought in at question time with **RAG**: the agent searches a vector store and answers from those passages, with citations (Act 3, the S. 5 bill text). The vector store, embeddings and models all run on-cluster, inside your security boundary, under your existing access controls (OpenShift RBAC, project isolation, network policies): no prompts or documents go to a third party. Updating knowledge means uploading a new document, not retraining. Fine-tuning (e.g. with InstructLab) is optional, for style or domain vocabulary, and it also runs on-cluster.

**How do I give one user in a tier a temporary increase to their token limit?** Create a temporary `MaaSSubscription` owned by just that user (`spec.owner.users: [jsmith]`) with a higher `priority` than their tier (e.g. 15 above Senate Staff's 10), a bigger `tokenRateLimits`, and optionally its own `costCenter` so the boost shows separately on the bill. Everyone else in the tier is unaffected. The user then **creates a new API key**: a key is bound to the user's highest-priority subscription when it's created, so keys made before the boost stay on the tier budget (tested on this cluster: an old key hit 429 at ~6.7K tokens, a new key ran past 11K). When the period ends, delete the subscription; automation (Ansible, a GitOps PR with an expiry date, or a CronJob) creates and removes it on schedule and leaves an audit trail.

**What does the developer need to install?** Nothing beyond a standard Python SDK. The workbench is provisioned by the platform.

---

## After the demo: cost & teardown

GPU nodes cost money every hour they run.

```bash
./demo.sh gpu-down       # scale senate-demo GPU MachineSets to 0 (models go Pending)
./demo.sh gpu-up         # bring them back (~20 min; AWS capacity NOT guaranteed)
```

Full cleanup (everything created for this demo carries `app.kubernetes.io/part-of=senate-demo`):
```bash
oc get all,cm,secret,pvc,llminferenceservice,maasmodelref -A -l app.kubernetes.io/part-of=senate-demo
oc delete maassubscription,maasauthpolicy -n models-as-a-service -l app.kubernetes.io/part-of=senate-demo
oc delete ns senate-demo senate-demo-models senate-demo-agents senate-demo-dev
oc delete machinesets.machine.openshift.io -n openshift-machine-api -l app.kubernetes.io/part-of=senate-demo
oc delete group senate-demo-staff senate-demo-developers senate-demo-aicoe
```
Shared, cluster-level changes (operators, the MaaS gateway, the OAuth identity provider, dashboard flags) are listed in `00-cluster/` and `05-identity/`, with notes on reverting them. They're labeled `senate-demo/scope=cluster-infra` where possible; remove those deliberately, since other workloads may come to depend on them.

**Expiry dates to watch:** wildcard TLS cert **24 Dec 2026**; Llama Stack service MaaS key **8 Mar 2027**.
