# Applied to oauth/cluster (shared object). Revert by removing the "senate-demo" entry from spec.identityProviders.
oc patch oauth cluster --type json -p '[{"op":"add","path":"/spec/identityProviders/-","value":{"name":"senate-demo","mappingMethod":"claim","type":"HTPasswd","htpasswd":{"fileData":{"name":"senate-demo-htpasswd"}}}}]'
# Passwords: 05-identity/.credentials (mode 600, local only)
