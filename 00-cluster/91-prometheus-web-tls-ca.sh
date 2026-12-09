#!/usr/bin/env bash
# RHOAI 3.4.6 + COO 1.5.3: MonitoringStack webTLSConfig.certificateAuthority references prometheus-web-tls-ca as a Secret,
# but RHOAI creates it as a ConfigMap. Copy the injected service CA into a Secret of the same name.
set -euo pipefail
f=$(mktemp); trap 'rm -f "$f"' EXIT
oc get cm prometheus-web-tls-ca -n redhat-ods-monitoring -o jsonpath='{.data.service-ca\.crt}' > "$f"
oc create secret generic prometheus-web-tls-ca -n redhat-ods-monitoring --from-file=service-ca.crt="$f" --dry-run=client -o yaml \
  | oc label --local -f - senate-demo/scope=cluster-infra senate-demo/workaround=rhoai-346-web-tls-ca -o yaml | oc apply -f -
