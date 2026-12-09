#!/usr/bin/env bash
# Publish the existing Qwen3-Coder-Next (demo-models) through the MaaS gateway. Backup in backup/.
set -e
oc label ns demo-models maas.opendatahub.io/gateway-access=true --overwrite
oc patch llminferenceservice qwen3-coder-next-nvfp4 -n demo-models --type merge -p '{
  "spec":{"router":{"route":{},"gateway":{"refs":[{"name":"maas-default-gateway","namespace":"openshift-ingress"}]}}}}'
