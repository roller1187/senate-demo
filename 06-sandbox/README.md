# OpenShell agent sandbox (Developer Preview / midstream)

A senate research agent (gpt-oss-20b via MaaS, one `fetch_url` tool) running in an OpenShell sandbox whose
default-deny policy allows only www.senate.gov, www.govinfo.gov and the MaaS gpt-oss endpoint, all from
`/usr/bin/python3.12`. Everything else, google.com included, is refused and audited (OCSF events).
Follows opendatahub-io/agent-ops `guides/getting-started-openshell-openshift.md` (CLI/chart 0.1.7, ODH runtime `v0.1.7-rhaiv.0`).

| File | What |
|---|---|
| `00-agent-sandbox-operator.yaml` | Red Hat build of Agent Sandbox 0.9.0, in **its own namespace** (AllNamespaces-only operator; keeps its InstallPlan out of the Manual-approval upgrades in `openshift-operators`) |
| `10-build.yaml`, `agent/` | Workload image (UBI python-312 + openai/httpx + `agent.py`), built in-cluster into namespace `openshell` |
| `maas-provider-profile.yaml` | Provider profile `senate-maas`: only POST `/senate-demo-models/gpt-oss-20b/v1/chat/completions`, only from python; the key is injected by the proxy |
| `senate-agent-policy.yaml` | Base sandbox policy (filesystem + senate.gov/govinfo GET, python only) |
| `20-workbench-access.sh` | Lets the Senate Agent Lab workbench use the gateway for `04-dev/openshell-sandbox-lab.ipynb`: copies the client cert (role `openshell-user`) into `senate-demo-dev` and mounts it read-only. No secret material in git |

```bash
oc apply -f 06-sandbox/00-agent-sandbox-operator.yaml                 # wait for the CSV: Succeeded
oc create ns openshell
helm install openshell oci://ghcr.io/nvidia/openshell/helm-chart --version 0.1.7 -n openshell \
  -f <agent-ops>/examples/openshift/values-odh.yaml --set "pkiInitJob.serverDnsNames[0]=openshell-openshell.apps.<domain>" --wait
oc create route passthrough openshell --service=openshell --port=8080 --hostname=openshell-openshell.apps.<domain> -n openshell
# CLI: verified v0.1.7 binary on PATH; `openshell gateway add https://<route> --local --name openshift`, then copy
# secret openshell-client-tls (ca.crt, tls.crt, tls.key) to ~/.config/openshell/gateways/openshift/mtls/ (mode 600)
oc apply -f 06-sandbox/10-build.yaml && oc start-build senate-sandbox-agent -n openshell --from-dir=06-sandbox/agent --follow
openshell profile import -f 06-sandbox/maas-provider-profile.yaml
MAAS_API_KEY=<senate-developer key "senate-demo-sandbox-agent"> openshell provider create --name senate-maas --type senate-maas --credential MAAS_API_KEY
openshell sandbox create --name senate-agent --from <image ref of senate-sandbox-agent:latest> --provider senate-maas \
  --policy 06-sandbox/senate-agent-policy.yaml --no-auto-providers --detach
./demo.sh sandbox && ./demo.sh sandbox-logs
./06-sandbox/20-workbench-access.sh      # optional: the hands-on lab notebook (restarts the workbench)
```
The agent has two tools, `fetch_url` and `google_search` (Google Custom Search JSON API, never allowed by the base policy).
The lab notebook creates its own sandbox `senate-lab`; `./demo.sh reset` deletes it.
The agent's MaaS key is kept in `05-identity/.credentials` (`sandbox-agent-maas-key`) and is excluded from `./demo.sh reset`.

Teardown: `openshell sandbox delete senate-agent; openshell provider delete senate-maas; openshell profile delete senate-maas;
helm uninstall openshell -n openshell; oc delete ns openshell; oc delete -f 06-sandbox/00-agent-sandbox-operator.yaml` (then delete the CSV).
