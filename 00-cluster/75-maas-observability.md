# MaaS usage dashboard (OpenShift AI → Observe & monitor → Dashboard → Usage)

Technology Preview in OpenShift AI 3.4. Showback, not billing-grade. Visible to cluster admins only.
Follows "Monitor Models-as-a-Service usage with observability" in the 3.4 MaaS guide.

```bash
# 1. Rate-limiter metrics (creates PodMonitor kuadrant-limitador-monitor)
oc patch kuadrant kuadrant -n kuadrant-system --type merge -p '{"spec":{"observability":{"enable":true}}}'
# 2. MaaS telemetry: adds user / subscription / model / cost_center / organization_id labels (TelemetryPolicy maas-telemetry)
oc patch tenants.maas.opendatahub.io default-tenant -n models-as-a-service --type merge -p \
  '{"spec":{"telemetry":{"enabled":true,"metrics":{"captureOrganization":true,"captureUser":true,"captureGroup":false,"captureModelUsage":true}}}}'
# 3. OpenShift AI observability stack (prerequisite: Red Hat build of OpenTelemetry, 70-opentelemetry-operator.yaml)
oc apply -f 00-cluster/70-opentelemetry-operator.yaml
oc patch dsci default-dsci --type merge -p '{"spec":{"monitoring":{"managementState":"Managed","namespace":"redhat-ods-monitoring","metrics":{"replicas":1,"storage":{"size":"5Gi","retention":"14d"}}}}}'
#    RHOAI 3.4.6 + Cluster Observability Operator 1.5.3 workarounds:
oc apply -f 00-cluster/90-rhoai-observability-workarounds.yaml   # Perses operator runs in openshift-operators here
./00-cluster/91-prometheus-web-tls-ca.sh                          # COO wants a Secret, RHOAI makes a ConfigMap
# 4. Dashboard menu item
oc patch odhdashboardconfig odh-dashboard-config -n redhat-ods-applications --type merge -p '{"spec":{"dashboardConfig":{"observabilityDashboard":true}}}'
```

Known issues (RHOAI 3.4.6 with COO 1.5.3):
- RHOAI can't create its default `cluster-prometheus-datasource` (`caCert` needs a namespace), which left the Cluster/Models
  tabs showing "No datasource found … 'undefined'" and the monitoring status not Ready. `90-rhoai-observability-workarounds.yaml`
  creates it with a valid schema; afterwards the monitoring status is Ready and all three tabs have data.
- The operator rewrites PersesDashboard `dashboard-0-cluster-admin` ~1.3×/s (v1alpha1→v1alpha2 conversion never converges).
  Steady extra API load: on this shared cluster this, plus the stack install, overloaded 3× m6i.2xlarge masters
  (now m6i.4xlarge). Install on a control plane with headroom and watch it.

Revert: remove the flag, restore `spec.monitoring` from `backup/dsci-monitoring.before.json`, wait for the collectors to go,
then uninstall the OpenTelemetry operator (Subscription + CSV), delete the workaround objects (`-l senate-demo/workaround`), and set
`spec.observability.enable=false` on Kuadrant and `spec.telemetry.enabled=false` on the Tenant.
