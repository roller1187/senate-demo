#!/usr/bin/env bash
# Senate demo helper. Run from anywhere; uses your current `oc` login for admin actions
# and a throwaway kubeconfig when acting as a persona (your own login is never touched).
#
#   ./demo.sh preflight                  health check of every demo component
#   ./demo.sh key <persona>              mint a 4h MaaS API key as a persona (prints it)
#   ./demo.sh burst <persona> [model]    rapid-fire requests until the tier's token limit -> 429
#   ./demo.sh matrix                     who-can-call-what table (200 / 403) for all personas
#   ./demo.sh ask <persona> <model> "q"  one chat completion through MaaS
#   ./demo.sh gpu-down | gpu-up          scale the senate-demo GPU MachineSets to 0 / 1
#
# personas: senate-staffer | senate-developer | senate-aicoe
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
API=https://api.aromerot.redhat-openshift.com:6443
G=https://maas.apps.aromerot.redhat-openshift.com
CREDS="$DIR/05-identity/.credentials"
MODELS="granite-3-3-8b-instruct granite-4-0-h-tiny gpt-oss-20b qwen3-coder-next-nvfp4 granite-guardian-3-2-5b"
mpath() { case "$1" in qwen3-coder-next-nvfp4) echo demo-models/$1 ;; *) echo senate-demo-models/$1 ;; esac; }

persona_token() { # persona -> OpenShift token (throwaway kubeconfig)
  local u=$1 p kc; p=$(awk -v u="$u" '$1==u{print $2}' "$CREDS")
  [ -z "$p" ] && { echo "unknown persona $u" >&2; return 1; }
  kc=$(mktemp); KUBECONFIG=$kc oc login "$API" -u "$u" -p "$p" >/dev/null 2>&1 || { rm -f "$kc"; echo "login failed for $u" >&2; return 1; }
  KUBECONFIG=$kc oc whoami -t; rm -f "$kc"
}

mint_key() { # persona [hours]
  local t; t=$(persona_token "$1") || return 1
  curl -s -m 30 -X POST "$G/maas-api/v1/api-keys" -H "Authorization: Bearer $t" -H 'Content-Type: application/json' \
    -d "{\"name\":\"demo-$1-$(date +%H%M)\",\"expiresIn\":\"${2:-4}h\"}" | jq -r .key
}

LAST=$(mktemp -t demo-last); trap 'rm -f "$LAST"' EXIT
chat() { # key model prompt max_tokens -> writes body to $LAST, prints http code (000 = no response / timeout)
  : > "$LAST"
  curl -s --connect-timeout 10 -m "${CHAT_TIMEOUT:-90}" -o "$LAST" -w "%{http_code}" "$G/$(mpath "$2")/v1/chat/completions" \
    -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    -d "$(jq -nc --arg m "$2" --arg p "$3" --argjson n "${4:-200}" '{model:$m,max_tokens:$n,messages:[{role:"user",content:$p}]}')"
}

case "${1:-}" in
  preflight)
    ok(){ printf "  \e[32m✔\e[0m %s\n" "$1"; }; bad(){ printf "  \e[31m✘\e[0m %s\n" "$1"; FAIL=1; }; FAIL=0
    echo "Cluster: $(oc whoami --show-server 2>/dev/null) as $(oc whoami 2>/dev/null)"
    echo "GPU nodes:"; oc get nodes -l 'nvidia.com/gpu.present=true' -L node.kubernetes.io/instance-type,nvidia.com/gpu.product,nvidia.com/gpu.count --no-headers | sed 's/^/  /'
    echo "Models:"
    for m in $MODELS; do ns=$(mpath "$m"); ns=${ns%%/*}
      r=$(oc get llminferenceservice "$m" -n "$ns" -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)
      [ "$r" = True ] && ok "$m" || bad "$m (Ready=$r)"; done
    echo "Platform:"
    [ "$(oc get datasciencecluster default-dsc -o jsonpath='{.status.conditions[?(@.type=="ModelsAsServiceReady")].status}')" = True ] && ok "MaaS ready" || bad "MaaS not ready"
    [ "$(curl -s -o /dev/null -w %{http_code} $G/maas-api/health)" = 200 ] && ok "MaaS gateway https://maas.apps…" || bad "MaaS gateway unreachable"
    for s in maas-subscription:senate-demo-staff maas-subscription:senate-demo-developers maas-subscription:senate-demo-aicoe; do n=${s#*:}
      ph=$(oc get maassubscription "$n" -n models-as-a-service -o jsonpath='{.status.phase}'); [ "$ph" = Active ] && ok "subscription $n" || bad "subscription $n ($ph)"; done
    [ "$(oc get llamastackdistribution senate-llama-stack -n senate-demo-agents -o jsonpath='{.status.phase}')" = Ready ] && ok "Llama Stack" || bad "Llama Stack"
    oc get deploy mcp-senate-data -n senate-demo-agents -o jsonpath='{.status.readyReplicas}' | grep -q 1 && ok "MCP senate-data" || bad "MCP senate-data"
    oc get pod senate-agent-lab-0 -n senate-demo-dev -o jsonpath='{.status.containerStatuses[*].ready}' | grep -qv false && ok "Workbench senate-agent-lab" || bad "Workbench (start it from the dashboard)"
    exp=$(oc get secret router-certs -n openshift-ingress -o jsonpath='{.data.tls\.crt}' | base64 -d | openssl x509 -noout -enddate | cut -d= -f2); echo "  ℹ wildcard TLS cert expires: $exp"
    echo "Smoke test (developer → gpt-oss-20b):"; k=$(mint_key senate-developer 1); c=$(chat "$k" gpt-oss-20b "Reply with OK" 20)
    [ "$c" = 200 ] && ok "inference 200" || bad "inference $c: $(head -c 200 $LAST)"
    [ $FAIL = 0 ] && echo -e "\n\e[32mREADY FOR DEMO\e[0m" || echo -e "\n\e[31mFIX THE ITEMS ABOVE\e[0m"
    ;;
  key) mint_key "${2:?persona}" "${3:-4}" ;;
  ask)
    k=$(mint_key "${2:?persona}" 1); c=$(chat "$k" "${3:?model}" "${4:?question}" 400)
    echo "HTTP $c"; jq -r '.choices[0].message.content // .error // .' $LAST 2>/dev/null || cat $LAST ;;
  burst)
    # Concurrent waves (like several users / an agent at once) so the per-minute budget is actually exceeded.
    who=${2:?persona}; m=${3:-granite-3-3-8b-instruct}; W=${WAVE:-6}; k=$(mint_key "$who" 1)
    echo "Persona $who → $m: waves of $W parallel requests (300-token answers) until the tier budget is exhausted"
    used=0; t0=$SECONDS; d=$(mktemp -d)
    for wave in $(seq 1 10); do
      for j in $(seq 1 $W); do
        ( curl -s --connect-timeout 10 -m 120 -o "$d/$j.json" -w "%{http_code}" "$G/$(mpath "$m")/v1/chat/completions" \
            -H "Authorization: Bearer $k" -H 'Content-Type: application/json' \
            -d "$(jq -nc --arg m "$m" '{model:$m,max_tokens:300,messages:[{role:"user",content:"Write a 250-word overview of how a bill becomes law."}]}')" > "$d/$j.code" ) &
      done; wait
      ok=0; lim=0; other=""
      for j in $(seq 1 $W); do c=$(cat "$d/$j.code")
        case "$c" in 200) ok=$((ok+1)); used=$((used+$(jq -r '.usage.total_tokens // 0' "$d/$j.json"))) ;; 429) lim=$((lim+1)) ;; *) other="$other $c" ;; esac; done
      printf "  wave %-2s t=%3ss  \e[32m%s×200\e[0m" "$wave" "$((SECONDS-t0))" "$ok"
      [ $lim -gt 0 ] && printf "  \e[31m%s×429 Too Many Requests\e[0m" "$lim"; [ -n "$other" ] && printf "  other:%s" "$other"
      printf "   (%s tokens served so far)\n" "$used"
      [ $lim -gt 0 ] && { echo "  → $who's tier budget for $m is exhausted; the gateway rejects calls before they reach the GPU."; break; }
    done; rm -rf "$d" ;;
  matrix)
    printf "%-17s" persona; for m in $MODELS; do printf "%-14s" "${m:0:12}"; done; echo
    for u in senate-staffer senate-developer senate-aicoe; do k=$(mint_key $u 1); printf "%-17s" $u
      for m in $MODELS; do c=$(chat "$k" "$m" hi 5); [ "$c" = 200 ] && printf "\e[32m%-14s\e[0m" "✔ 200" || printf "\e[31m%-14s\e[0m" "✘ $c"; done; echo; done ;;
  gpu-down|gpu-up)
    n=$([ "$1" = gpu-up ] && echo 1 || echo 0)
    for ms in $(oc get machinesets.machine.openshift.io -n openshift-machine-api -l app.kubernetes.io/part-of=senate-demo -o name); do
      oc scale "$ms" -n openshift-machine-api --replicas=$n; done
    [ $n = 1 ] && echo "Nodes take ~5 min + ~10 min GPU driver + model load. Capacity is NOT guaranteed (see 01-gpu/zone-hunt.sh)." ;;
  *) sed -n '2,13p' "$0" ;;
esac
