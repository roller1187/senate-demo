#!/usr/bin/env bash
# Rotate a senate-demo GPU MachineSet across instance types x AZs until EC2 grants capacity.
# Only touches MachineSets named aromerot-hqjv7-senate-demo-gpu-* (never the existing gpu-worker-* sets).
# Usage: zone-hunt.sh [max_cycles]
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
TEMPLATE="$DIR/machineset-senate-demo-gpu.json"   # cloned from aromerot-hqjv7-gpu-worker-us-east-1b
NS=openshift-machine-api
PREFIX=aromerot-hqjv7-senate-demo-gpu-
# "type:zone zone ..." in priority order (zones = where AWS offers the type)
CANDIDATES=(
  "g6e.12xlarge:1a 1b 1c 1d"
  "g6e.24xlarge:1a 1b 1c 1d"
  "g7e.12xlarge:1a 1b 1c"
  "g7e.24xlarge:1a 1b 1c"
  "g7e.48xlarge:1a 1b 1c"
  "g6.48xlarge:1a 1b 1c 1d 1f"
  "g6.12xlarge:1a 1b 1c 1d 1f"
  "g5.48xlarge:1a 1b 1c 1d 1f"
  "g5.12xlarge:1a 1b 1c 1d 1f"
  "p4d.24xlarge:1a 1b 1c 1d"
  "p4de.24xlarge:1b 1c"
  "p5.48xlarge:1a 1b 1c 1d 1f"
  "p5en.48xlarge:1a 1c"
  "p6-b200.48xlarge:1c"
)
MAX_CYCLES=${1:-200}
WAIT_PER_TRY=90

ms_for() { echo "${PREFIX}${1//./-}-us-east-$2"; }   # e.g. ...-gpu-g6e-12xlarge-us-east-1a   # type zone

render() { # type zone
  local t=$1 z=$2 n; n=$(ms_for "$t" "$z")
  jq --arg n "$n" --arg t "$t" --arg az "us-east-$z" --arg sn "aromerot-hqjv7-subnet-private-us-east-$z" '
    .metadata.name=$n
    | .spec.selector.matchLabels["machine.openshift.io/cluster-api-machineset"]=$n
    | .spec.template.metadata.labels["machine.openshift.io/cluster-api-machineset"]=$n
    | .spec.template.spec.providerSpec.value.instanceType=$t
    | .spec.template.spec.providerSpec.value.placement.availabilityZone=$az
    | .spec.template.spec.providerSpec.value.subnet.filters[0].values=[$sn]' "$TEMPLATE"
}

has_instance() { # machineset name -> true if any of its machines has an EC2 instance
  oc get machines.machine.openshift.io -n $NS -l "machine.openshift.io/cluster-api-machineset=$1" -o json 2>/dev/null \
    | jq -e '[.items[].status.providerStatus.instanceId // empty] | length > 0' >/dev/null
}

cleanup_all_except() { # delete senate-demo GPU machinesets other than $1, keeping any that already got capacity
  for ms in $(oc get machinesets.machine.openshift.io -n $NS -o name 2>/dev/null | grep "/${PREFIX}" | grep -v "/$1\$"); do
    has_instance "${ms#*/}" && continue
    oc delete -n $NS "$ms" --wait=false >/dev/null 2>&1 || true
  done
}

for cycle in $(seq 1 "$MAX_CYCLES"); do
  for cand in "${CANDIDATES[@]}"; do
    t=${cand%%:*}; zones=${cand#*:}
    for z in $zones; do
      n=$(ms_for "$t" "$z")
      has_instance "$n" && continue
      cleanup_all_except "$n"
      render "$t" "$z" | oc apply -f - >/dev/null 2>&1 || { echo "cycle=$cycle $t/$z apply-failed"; continue; }
      end=$((SECONDS + WAIT_PER_TRY)); result=timeout
      while [ $SECONDS -lt $end ]; do
        j=$(oc get machines.machine.openshift.io -n $NS -l "machine.openshift.io/cluster-api-machineset=$n" -o json 2>/dev/null)
        inst=$(jq -r '.items[0].status.providerStatus.instanceId // empty' <<<"$j")
        if [ -n "$inst" ]; then result="instance $inst"; break; fi
        # launch failures only show up in the machine-controller log
        mname=$(jq -r '.items[0].metadata.name // empty' <<<"$j")
        if [ -n "$mname" ]; then
          errs=$(oc logs -n $NS deploy/machine-api-controllers -c machine-controller --since=60s 2>/dev/null \
                 | grep "$mname" | grep -oE 'failed to launch instance: [^:]*: [A-Za-z]+|not supported in your requested Availability Zone|VcpuLimitExceeded|Unsupported' | sort -u)
          if grep -q InsufficientInstanceCapacity <<<"$errs"; then result=no-capacity; break; fi
          if [ -n "$errs" ]; then result="error: $(tr '\n' ' ' <<<"$errs" | cut -c1-200)"; break; fi
        fi
        sleep 10
      done
      echo "cycle=$cycle $t us-east-$z -> $result"
      if [[ $result == instance* ]]; then
        render "$t" "$z" > "$DIR/machineset-${n#aromerot-hqjv7-}.json"
        echo "SUCCESS machineset=$n type=$t zone=us-east-$z $result"
        exit 0
      fi
    done
  done
  echo "cycle=$cycle complete - no capacity anywhere"
done
echo "GAVE-UP after $MAX_CYCLES cycles"
exit 1
