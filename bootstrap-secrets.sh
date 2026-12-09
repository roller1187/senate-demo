#!/usr/bin/env bash
# Create every Secret the demo needs, with freshly generated values. Nothing secret lives in git.
# Generated values are appended to 05-identity/.credentials (mode 600, git-ignored).
# Idempotent: existing Secrets are left untouched.
#
# Order: run after namespaces exist (02-maas/10-maas-postgres.yaml, 03-agents/00-namespaces.yaml)
#        and AFTER MaaS is healthy for the Llama Stack key (step 4).
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
CREDS="$DIR/05-identity/.credentials"
API=${API:-https://api.aromerot.redhat-openshift.com:6443}
G=${MAAS_URL:-https://maas.apps.aromerot.redhat-openshift.com}
LABEL=app.kubernetes.io/part-of=senate-demo
umask 077; touch "$CREDS"

exists() { oc get secret "$2" -n "$1" >/dev/null 2>&1; }
rand()   { openssl rand -base64 24 | tr -d '/+=' | cut -c1-${1:-16}; }
mk()     { # ns name --from-literal... ; labels the secret
  local ns=$1 name=$2; shift 2
  oc create secret generic "$name" -n "$ns" "$@" --dry-run=client -o yaml | oc label --local -f - $LABEL -o yaml | oc apply -f - >/dev/null
  echo "created $ns/$name"
}

# 1) Persona logins (htpasswd identity provider "senate-demo")
if ! exists openshift-config senate-demo-htpasswd; then
  f=$(mktemp); c=-c
  for u in senate-staffer senate-developer senate-aicoe; do
    p=$(rand 16); htpasswd $c -bB "$f" "$u" "$p" 2>/dev/null; c=; echo "$u $p" >> "$CREDS"
  done
  oc create secret generic senate-demo-htpasswd -n openshift-config --from-file=htpasswd="$f" --dry-run=client -o yaml \
    | oc label --local -f - $LABEL -o yaml | oc apply -f - >/dev/null; rm -f "$f"; echo "created openshift-config/senate-demo-htpasswd"
fi

# 2) MaaS API database (PostgreSQL in senate-demo) + connection secret read by OpenShift AI
if ! exists senate-demo maas-postgres; then
  pw=$(openssl rand -hex 16); echo "maas-db senate_maas $pw" >> "$CREDS"
  mk senate-demo maas-postgres --from-literal=POSTGRESQL_USER=senate_maas --from-literal=POSTGRESQL_PASSWORD="$pw" --from-literal=POSTGRESQL_DATABASE=maas
  mk redhat-ods-applications maas-db-config \
    --from-literal=DB_CONNECTION_URL="postgresql://senate_maas:${pw}@maas-postgres.senate-demo.svc.cluster.local:5432/maas?sslmode=disable"
fi

# 3) Llama Stack state database
if ! exists senate-demo-agents llama-stack-postgres; then
  pw=$(openssl rand -hex 16); echo "llama-stack-db llamastack $pw" >> "$CREDS"
  mk senate-demo-agents llama-stack-postgres --from-literal=POSTGRESQL_USER=llamastack --from-literal=POSTGRESQL_PASSWORD="$pw" \
    --from-literal=POSTGRESQL_DATABASE=llamastack --from-literal=POSTGRES_PASSWORD="$pw"
fi

# 4) Platform MaaS key for Llama Stack (minted by the AI CoE persona, 90-day max; callers override per request)
if ! exists senate-demo-agents maas-api-key; then
  p=$(awk '$1=="senate-aicoe"{print $2}' "$CREDS"); kc=$(mktemp)
  KUBECONFIG=$kc oc login "$API" -u senate-aicoe -p "$p" >/dev/null; t=$(KUBECONFIG=$kc oc whoami -t); rm -f "$kc"
  k=$(curl -s -X POST "$G/maas-api/v1/api-keys" -H "Authorization: Bearer $t" -H 'Content-Type: application/json' \
        -d '{"name":"senate-demo-llama-stack","expiresIn":"2160h"}' | jq -r .key)
  [ -n "$k" ] && [ "$k" != null ] || { echo "failed to mint MaaS key (is MaaS healthy?)" >&2; exit 1; }
  mk senate-demo-agents maas-api-key --from-literal=VLLM_API_TOKEN="$k"
fi
echo "done. credentials: $CREDS"
