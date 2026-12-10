#!/usr/bin/env bash
# Give the senate-agent-lab workbench access to the OpenShell gateway (for 04-dev/openshell-sandbox-lab.ipynb).
#  - copies the gateway's client certificate (role: openshell-user, not admin) into senate-demo-dev
#  - mounts it read-only in the workbench and sets the gateway endpoint and agent image
# Idempotent. Patching the Notebook restarts the workbench pod. No secret material is written to git.
set -euo pipefail
NS=senate-demo-dev NB=senate-agent-lab SECRET=senate-demo-openshell-client

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
oc extract secret/openshell-client-tls -n openshell --to="$tmp" --keys=ca.crt,tls.crt,tls.key >/dev/null
oc create secret generic "$SECRET" -n "$NS" --from-file="$tmp" --dry-run=client -o yaml \
  | oc label --local -f - app.kubernetes.io/part-of=senate-demo -o yaml | oc apply -f -

if oc get notebook "$NB" -n "$NS" -o jsonpath='{.spec.template.spec.volumes[*].name}' | grep -qw openshell-mtls; then
  echo "workbench already wired"; exit 0
fi
c=$(oc get notebook "$NB" -n "$NS" -o json | jq '[.spec.template.spec.containers[].name] | index("senate-agent-lab")')
oc patch notebook "$NB" -n "$NS" --type json -p "[
 {\"op\":\"add\",\"path\":\"/spec/template/spec/volumes/-\",\"value\":{\"name\":\"openshell-mtls\",\"secret\":{\"secretName\":\"$SECRET\",\"defaultMode\":288}}},
 {\"op\":\"add\",\"path\":\"/spec/template/spec/containers/$c/volumeMounts/-\",\"value\":{\"name\":\"openshell-mtls\",\"mountPath\":\"/opt/app-root/openshell-mtls\",\"readOnly\":true}},
 {\"op\":\"add\",\"path\":\"/spec/template/spec/containers/$c/env/-\",\"value\":{\"name\":\"OPENSHELL_ENDPOINT\",\"value\":\"https://openshell.openshell.svc:8080\"}},
 {\"op\":\"add\",\"path\":\"/spec/template/spec/containers/$c/env/-\",\"value\":{\"name\":\"OPENSHELL_AGENT_IMAGE\",\"value\":\"image-registry.openshift-image-registry.svc:5000/openshell/senate-sandbox-agent:latest\"}}
]"
echo "workbench wired; it restarts now"
