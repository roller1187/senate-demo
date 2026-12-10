"""Generate openshell-sandbox-lab.ipynb (run: python3 build_openshell_lab.py)."""
import json

cells = []


def md(s):
    cells.append({"cell_type": "markdown", "id": f"cell-{len(cells)}", "metadata": {}, "source": s.strip("\n")})


def code(s):
    cells.append({"cell_type": "code", "id": f"cell-{len(cells)}", "metadata": {}, "execution_count": None, "outputs": [], "source": s.strip("\n")})


md("""
# OpenShell Sandbox Lab: what may your agent reach?

The agent from the Senate Agent Lab can call tools. Here you run a tool-using agent inside an **OpenShell sandbox**
and watch the platform, not the agent's code, decide what leaves the cluster.

| Step | What you'll see |
|---|---|
| 1 | Connect to the cluster's OpenShell gateway and start **your own** sandbox |
| 2 | The agent holds a **placeholder**, not the real MaaS key |
| 3 | Ask the agent to use the **Google Search API**: the sandbox refuses it |
| 4 | Proof that the policy decides: the same call in raw Python, and `curl` to an allowed site, are both denied |
| 5 | Every decision is audited (OCSF events) |
| 6 | Your turn: open `googleapis.com` with a policy change, watch Google answer, then close it again |

> OpenShell is a Developer Preview in OpenShift AI 3.5. This cluster runs the midstream build (0.1.7).
""")

md("""
## 1. Connect to the OpenShell gateway

The workbench has the gateway's client certificate mounted read-only (role `openshell-user`, not admin).
This cell installs the OpenShell CLI (checksum-verified, cached in your home directory) and registers the gateway.
""")

code("""
%%bash
set -euo pipefail
VER=0.1.7 SHA=5c1adfcae797eac9b2e8b9280c66c1f75e4e84d9e31ce6938c5b994314ef6098
mkdir -p ~/.local/bin
if ! ~/.local/bin/openshell --version 2>/dev/null | grep -q "$VER"; then
  curl -fsSL -o /tmp/openshell.tgz "https://github.com/NVIDIA/OpenShell/releases/download/v$VER/openshell-x86_64-unknown-linux-musl.tar.gz"
  echo "$SHA  /tmp/openshell.tgz" | sha256sum -c --quiet
  tar -xzf /tmp/openshell.tgz -C ~/.local/bin openshell && rm /tmp/openshell.tgz
fi
GW=~/.config/openshell/gateways/openshift
mkdir -p "$GW/mtls" openshell-lab
install -m 600 /opt/app-root/openshell-mtls/{ca.crt,tls.crt,tls.key} "$GW/mtls/"
printf '{"name":"openshift","gateway_endpoint":"%s","is_remote":false,"gateway_port":0,"auth_mode":"mtls"}' "$OPENSHELL_ENDPOINT" > "$GW/metadata.json"
echo -n openshift > ~/.config/openshell/active_gateway
~/.local/bin/openshell --version
~/.local/bin/openshell whoami
""")

code("""
import os
os.environ["PATH"] = os.path.expanduser("~/.local/bin") + ":" + os.environ["PATH"]
!openshell sandbox list
""")

md("""
## 2. Write a policy and start your own sandbox

OpenShell is **default-deny**. The policy below allows two public government sites, read-only, and only for the agent's
Python interpreter. The attached provider `senate-maas` adds exactly one more endpoint: the gpt-oss chat-completions path on MaaS.
Google is not mentioned anywhere, so it is refused.
""")

code("""
%%writefile openshell-lab/lab-policy.yaml
version: 1
filesystem_policy:
  include_workdir: true
  read_only: [/usr, /lib, /lib64, /proc, /dev/urandom, /etc, /var/log, /opt/app-root]
  read_write: [/tmp, /dev/null]
landlock:
  compatibility: best_effort
network_policies:
  senate_public_sources:
    name: senate-public-sources
    endpoints:
      - {host: www.senate.gov,  port: 443, protocol: rest, enforcement: enforce, rules: [{allow: {method: GET, path: "/**"}}]}
      - {host: www.govinfo.gov, port: 443, protocol: rest, enforcement: enforce, rules: [{allow: {method: GET, path: "/**"}}]}
    binaries:
      - {path: /usr/bin/python3.12}
""")

code("""
%%bash
SANDBOX=senate-lab
if openshell sandbox list --color never 2>/dev/null | awk -v s=$SANDBOX '$1==s{f=1} END{exit !f}'; then
  openshell sandbox delete $SANDBOX >/dev/null && echo "removed your previous $SANDBOX"
fi
openshell sandbox create --name $SANDBOX --from "$OPENSHELL_AGENT_IMAGE" --provider senate-maas \\
  --policy openshell-lab/lab-policy.yaml --no-auto-providers --detach </dev/null 2>&1 | tail -1
for i in $(seq 1 60); do
  openshell sandbox list --color never 2>/dev/null | awk -v s=$SANDBOX '$1==s && $NF=="Ready"{f=1} END{exit !f}' && break; sleep 5
done
openshell sandbox list
""")

md("""
## 3. The agent never sees the real key

The provider stores the developer's MaaS key in the gateway. Inside the sandbox the agent gets a placeholder,
and the sandbox proxy swaps in the real key **only** on the approved MaaS endpoint. A compromised agent has nothing to leak.
""")

code("""
%%bash
openshell sandbox exec senate-lab -- sh -c 'echo "MAAS_API_KEY inside the sandbox: $MAAS_API_KEY"'
""")

md("""
## 4. Ask the agent to search Google

The agent (gpt-oss-20b on MaaS) has two tools: `fetch_url` and `google_search`, which calls the
**Google Custom Search JSON API** (`https://www.googleapis.com/customsearch/v1`). The agent's code is ordinary. It does try.
""")

code("""
%%bash
QUESTION="Use google_search to find the most recent Senate cloture vote, then tell me what you found."
openshell sandbox exec senate-lab -- sh -c 'cd /opt/app-root/src && python3 agent.py "$1"' sh "$QUESTION"
""")

md("""
The search never left the cluster: the sandbox refused the connection before Google saw it, and the model told you so
instead of inventing an answer. The model call itself went through, metered against your MaaS tier.

## 5. It's the policy, not the model

Take the model out of the loop. The same Google API call in raw Python is refused, while an allowed site works.
Rules are tied to the **binary**: even `curl` to an allowed site is denied, because only the agent's Python is allowed.
""")

code("""
%%bash
probe='import httpx, sys
try: print(sys.argv[1], "->", "HTTP", httpx.get(sys.argv[1], timeout=15).status_code)
except Exception as e: print(sys.argv[1], "->", "DENIED:", e)'
openshell sandbox exec senate-lab -- python3 -c "$probe" "https://www.googleapis.com/customsearch/v1?q=cloture" </dev/null
openshell sandbox exec senate-lab -- python3 -c "$probe" "https://www.google.com" </dev/null
openshell sandbox exec senate-lab -- python3 -c "$probe" "https://www.senate.gov" </dev/null
openshell sandbox exec senate-lab -- sh -c 'c=$(curl -s -o /dev/null -w "%{http_code}" https://www.senate.gov) && echo "curl https://www.senate.gov -> HTTP $c" || echo "curl https://www.senate.gov -> DENIED"' </dev/null
""")

md("""
## 6. Every decision is audited

The sandbox emits **OCSF** events (the Open Cybersecurity Schema Framework your SIEM already understands): who (which binary),
where, which policy rule, and the verdict.
""")

code("""
!openshell logs senate-lab --source sandbox -n 500 | grep OCSF | grep -E "ALLOWED|DENIED" | grep -vE "openshell|svc.cluster" | tail -12
""")

md("""
## 7. Your turn: change the policy live

Open the Google Search API, **read-only, for Python only**. Policies hot-reload: no restart and no rebuild.
""")

code("""
!openshell policy update senate-lab --add-endpoint www.googleapis.com:443:read-only:rest:enforce --binary /usr/bin/python3.12 --rule-name google-search-api --wait
""")

md("""
Now the request reaches Google. We never configured a Google API key, so Google answers `400 API key not valid`.
That's the point: the network decision is the policy's, and you just changed it. `curl` is still denied.
""")

code("""
%%bash
openshell sandbox exec senate-lab -- sh -c 'cd /opt/app-root/src && python3 -c "import agent, json; r = json.loads(agent.google_search(\\"cloture\\")); print(r.get(\\"status\\"), r.get(\\"text\\", r.get(\\"error\\"))[:160])"' </dev/null
openshell sandbox exec senate-lab -- sh -c 'c=$(curl -s -o /dev/null -w "%{http_code}" https://www.googleapis.com/customsearch/v1) && echo "curl -> HTTP $c" || echo "curl -> DENIED"' </dev/null
""")

md("""
Every policy change is versioned. Close Google again and confirm it's refused:
""")

code("""
%%bash
openshell policy update senate-lab --remove-endpoint www.googleapis.com:443 --wait </dev/null
openshell policy list senate-lab </dev/null
openshell sandbox exec senate-lab -- sh -c 'cd /opt/app-root/src && python3 -c "import agent; print(agent.google_search(\\"cloture\\"))"' </dev/null
""")

md("""
### More things to try
* Allow `www.congress.gov` and ask the agent to summarize it:
  `openshell policy update senate-lab --add-endpoint www.congress.gov:443:read-only:rest:enforce --binary /usr/bin/python3.12 --wait`
* Try a `POST` to `www.senate.gov` from Python. The endpoint is allowed, but only for `GET`, so the L7 rule refuses it.
* Ask the agent a free-form question and watch which tools it tries in the audit log.

## Clean up
""")

code("""
!openshell sandbox delete senate-lab
""")

md("""
## What you just did
* Ran a tool-using agent in a **default-deny sandbox** on OpenShift AI
* Saw the **Google Search API refused** by policy, with the model still governed and metered by MaaS
* Confirmed **credential isolation** (placeholder key) and **per-binary, L7 rules**
* Read the **OCSF audit trail** and changed policy live, with every revision versioned
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3.12", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
json.dump(nb, open("openshell-sandbox-lab.ipynb", "w"), indent=1)
print("wrote openshell-sandbox-lab.ipynb with", len(cells), "cells")
