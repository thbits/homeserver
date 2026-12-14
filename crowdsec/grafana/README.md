# CrowdSec dashboards (Grafana)

Grafana reads CrowdSec's own SQLite database (`$DATADIR/crowdsec/data/crowdsec.db`,
mounted read-only) and, for login attempts, Authelia's `db.sqlite3` (only that
file, read-only) through the `frser-sqlite-datasource` plugin. Nothing else is
collected or stored: Grafana has no volume, no accounts, and everything below is
provisioned at start.

The three dashboards mirror the old CrowdSec Metabase template
(`cscli dashboard`, removed in CrowdSec 1.7):

| Dashboard | Contents |
|---|---|
| CS - Main Dashboard (home) | totals, country map, by scenario/AS, scenarios timeline, top IPs, active bans, top countries/scenarios/AS, community blocklist, bouncers; **Login & WAF**: Authelia logins (failed/successful, by IP, recent failures), login brute-force bans, AppSec/WAF blocks by rule |
| CS - Alerts History | every alert (IP, country, AS, scenario, events, start/stop, banned?, machine, message) |
| CS - Actives Decisions List | decisions in force, filterable by origin (local `crowdsec`/`cscli`, community `CAPI`/lists) |

Community blocklist "update" pseudo-alerts are excluded from the alert views.

## Editing

Don't hand-edit the JSON in `dashboards/`: the panel SQL lives in
`src/queries.py` and the layout in `src/build.py`. Regenerate with:

```sh
cd crowdsec/grafana/src && python3 build.py ../dashboards
```

Queries can be tried against a copy of the DB with `sqlite3`. `$__from` and
`$__to` are epoch milliseconds, and CrowdSec timestamps are converted to epoch
seconds with `strftime('%s', substr(col,1,19))`.
