# Applied to datasciencecluster.datasciencecluster.opendatahub.io/default-dsc (shared cluster object; not labeled)
oc patch datasciencecluster.datasciencecluster.opendatahub.io/default-dsc --type merge -p '{"spec":{"components":{"llamastackoperator":{"managementState":"Managed"}}}}'
# Revert: set managementState back to Removed

# maas-controller starves at the shipped 512Mi/500m on this cluster (cluster-wide informers) -> liveness kills
oc set resources deploy/maas-controller -n redhat-ods-applications -c manager --limits=cpu=2,memory=2Gi --requests=cpu=200m,memory=512Mi

# Dashboard feature flags for MaaS / Gen AI studio (shared object)
oc patch odhdashboardconfig odh-dashboard-config -n redhat-ods-applications --type merge -p '{"spec":{"dashboardConfig":{"modelAsService":true,"maasAuthPolicies":true,"genAiStudio":true,"vLLMDeploymentOnMaaS":true}}}'
oc label ns redhat-ods-applications maas.opendatahub.io/gateway-access=true   # maas-api route must attach to maas-default-gateway
oc rollout restart deploy/llmisvc-controller-manager -n redhat-ods-applications   # stale AuthPolicy CRD discovery after RHCL install
