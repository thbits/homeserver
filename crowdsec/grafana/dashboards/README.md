CrowdSec's official Grafana dashboards, from
https://github.com/crowdsecurity/grafana-dashboards/tree/0d34f686930a/dashboards_v5

The only change from upstream: the export placeholder `${DS_PROMETHEUS}` and
the author's hard-coded datasource uid `IH0jqv6nz` are replaced with
`prometheus`, the uid of the provisioned datasource (file provisioning does not
resolve `__inputs`). `__inputs` is removed.
