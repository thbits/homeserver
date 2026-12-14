# Panel SQL for the CrowdSec dashboard (frser-sqlite-datasource over crowdsec.db).
# $__from/$__to are Grafana global vars (epoch ms); $__interval_ms likewise.
EPOCH = "CAST(strftime('%s', substr({c},1,19)) AS INTEGER)"
LOCAL_ALERTS = f"""local_alerts AS (
  SELECT a.*, {EPOCH.format(c='a.created_at')} AS ts
  FROM alerts a
  WHERE a.source_scope = 'Ip' AND a.source_ip <> '' AND a.simulated = 0
    AND {EPOCH.format(c='a.created_at')} BETWEEN $__from/1000 AND $__to/1000
)"""
Q = {
'stat_alerts': f"WITH {LOCAL_ALERTS} SELECT count(*) AS alerts FROM local_alerts",
'stat_ips': f"WITH {LOCAL_ALERTS} SELECT count(DISTINCT source_ip) AS ips FROM local_alerts",
'stat_countries': f"WITH {LOCAL_ALERTS} SELECT count(DISTINCT source_country) AS countries FROM local_alerts WHERE source_country <> ''",
'stat_active_bans': "SELECT count(*) AS bans FROM decisions WHERE origin IN ('crowdsec','cscli') AND type = 'ban' AND until > strftime('%Y-%m-%d %H:%M:%S','now')",
'stat_blocklist': "SELECT count(*) AS ips FROM decisions WHERE origin NOT IN ('crowdsec','cscli') AND until > strftime('%Y-%m-%d %H:%M:%S','now')",
'map': f"""WITH {LOCAL_ALERTS}
SELECT source_ip AS ip, max(source_country) AS country, max(source_as_name) AS as_name,
       avg(source_latitude) AS latitude, avg(source_longitude) AS longitude, count(*) AS alerts
FROM local_alerts WHERE source_latitude IS NOT NULL AND source_latitude <> 0
GROUP BY source_ip ORDER BY alerts DESC""",
'timeline': f"""WITH {LOCAL_ALERTS}
SELECT CAST(ts / max(60, $__interval_ms/1000) AS INTEGER) * max(60, $__interval_ms/1000) AS time,
       replace(scenario, 'crowdsecurity/', '') AS scenario, count(*) AS alerts
FROM local_alerts GROUP BY 1, 2 ORDER BY 1""",
'top_countries': f"""WITH {LOCAL_ALERTS}
SELECT CASE WHEN source_country = '' THEN '??' ELSE source_country END AS country,
       count(*) AS alerts, count(DISTINCT source_ip) AS ips
FROM local_alerts GROUP BY 1 ORDER BY alerts DESC LIMIT 15""",
'top_scenarios': f"""WITH {LOCAL_ALERTS}
SELECT scenario, count(*) AS alerts, count(DISTINCT source_ip) AS ips
FROM local_alerts GROUP BY 1 ORDER BY alerts DESC LIMIT 15""",
'top_as': f"""WITH {LOCAL_ALERTS}
SELECT source_as_name AS "AS", source_as_number AS asn, count(*) AS alerts, count(DISTINCT source_ip) AS ips
FROM local_alerts WHERE source_as_name <> '' GROUP BY 1, 2 ORDER BY alerts DESC LIMIT 15""",
'top_ips': f"""WITH {LOCAL_ALERTS}
SELECT source_ip AS ip, max(source_country) AS country, max(source_as_name) AS as_name, count(*) AS alerts,
       group_concat(DISTINCT replace(scenario, 'crowdsecurity/', '')) AS scenarios,
       min(ts) AS first_seen, max(ts) AS last_seen
FROM local_alerts GROUP BY source_ip ORDER BY alerts DESC LIMIT 25""",
'active_bans': """SELECT d.value AS ip, a.source_country AS country, a.source_as_name AS as_name,
       replace(d.scenario, 'crowdsecurity/', '') AS scenario, d.origin,
       CAST(strftime('%s', substr(d.created_at,1,19)) AS INTEGER) AS banned_at,
       CAST(strftime('%s', substr(d.until,1,19)) AS INTEGER) AS expires
FROM decisions d LEFT JOIN alerts a ON a.id = d.alert_decisions
WHERE d.origin IN ('crowdsec','cscli') AND d.until > strftime('%Y-%m-%d %H:%M:%S','now')
ORDER BY d.created_at DESC""",
'latest_alerts': f"""WITH {LOCAL_ALERTS}
SELECT ts AS time, source_ip AS ip, source_country AS country, source_as_name AS as_name,
       replace(scenario, 'crowdsecurity/', '') AS scenario, events_count AS events,
       CASE WHEN EXISTS (SELECT 1 FROM decisions d WHERE d.alert_decisions = local_alerts.id) THEN 'banned' ELSE '' END AS action
FROM local_alerts ORDER BY ts DESC LIMIT 100""",
'blocklist_by_scenario': """SELECT origin, scenario, count(*) AS ips FROM decisions
WHERE origin NOT IN ('crowdsec','cscli') AND until > strftime('%Y-%m-%d %H:%M:%S','now')
GROUP BY 1, 2 ORDER BY ips DESC""",
'bouncers': """SELECT name, ip_address AS ip, type, version,
       CAST(strftime('%s', substr(last_pull,1,19)) AS INTEGER) AS last_pull, revoked
FROM bouncers ORDER BY last_pull DESC""",
}

Q['map_country'] = f"""WITH {LOCAL_ALERTS}
SELECT source_country AS country, count(*) AS alerts, count(DISTINCT source_ip) AS ips
FROM local_alerts WHERE source_country <> '' GROUP BY 1 ORDER BY alerts DESC"""
Q['by_scenario'] = f"""WITH {LOCAL_ALERTS}
SELECT replace(scenario, 'crowdsecurity/', '') AS scenario, count(*) AS alerts
FROM local_alerts GROUP BY 1 ORDER BY alerts DESC"""
Q['by_as'] = f"""WITH {LOCAL_ALERTS}
SELECT source_as_name AS as_name, count(*) AS alerts
FROM local_alerts WHERE source_as_name <> '' GROUP BY 1 ORDER BY alerts DESC LIMIT 12"""
Q['top_ips_bar'] = f"""WITH {LOCAL_ALERTS}
SELECT source_ip || ' (' || max(source_country) || ')' AS ip, count(*) AS alerts
FROM local_alerts GROUP BY source_ip ORDER BY alerts DESC LIMIT 15"""
Q['alerts_history'] = f"""WITH {LOCAL_ALERTS}
SELECT la.id AS alert_id, la.ts AS date, la.scenario, la.source_ip AS ip, la.source_country AS country,
       la.source_as_name AS as_name, la.events_count AS events,
       CAST(strftime('%s', substr(la.started_at,1,19)) AS INTEGER) AS started,
       CAST(strftime('%s', substr(la.stopped_at,1,19)) AS INTEGER) AS stopped,
       CASE WHEN EXISTS (SELECT 1 FROM decisions d WHERE d.alert_decisions = la.id) THEN 'banned' ELSE '' END AS action,
       m.machine_id AS machine, la.message
FROM local_alerts la LEFT JOIN machines m ON m.id = la.machine_alerts
ORDER BY la.ts DESC"""
Q['decisions_list'] = """SELECT d.value, d.scope, d.type, d.origin, d.scenario AS reason,
       CAST(strftime('%s', substr(d.until,1,19)) AS INTEGER) AS until,
       CAST(strftime('%s', substr(d.created_at,1,19)) AS INTEGER) AS date,
       a.source_country AS country, a.source_as_name AS as_name, d.simulated AS simulation, d.alert_decisions AS alert_id
FROM decisions d LEFT JOIN alerts a ON a.id = d.alert_decisions
WHERE d.until > strftime('%Y-%m-%d %H:%M:%S','now') AND d.origin IN (${origin:sqlstring})
ORDER BY d.created_at DESC LIMIT 5000"""
Q['origin_var'] = "SELECT DISTINCT origin FROM decisions ORDER BY origin"
Q['decisions_by_origin'] = """SELECT origin, count(*) AS decisions FROM decisions
WHERE until > strftime('%Y-%m-%d %H:%M:%S','now') GROUP BY 1 ORDER BY 2 DESC"""

# ---- Login & WAF section -------------------------------------------------
# Authelia's own DB (authentication_logs: every 1FA/2FA attempt). Its time
# column carries a UTC offset, which strftime('%s', ...) honours.
AUTH_TS = "CAST(strftime('%s', time) AS INTEGER)"
AUTH_RANGE = f"{AUTH_TS} BETWEEN $__from/1000 AND $__to/1000"
Q['login_failed_stat'] = f"SELECT count(*) AS failed FROM authentication_logs WHERE successful = 0 AND {AUTH_RANGE}"
Q['login_ok_stat'] = f"SELECT count(*) AS successful FROM authentication_logs WHERE successful = 1 AND {AUTH_RANGE}"
Q['login_timeline'] = f"""SELECT CAST({AUTH_TS} / max(60, $__interval_ms/1000) AS INTEGER) * max(60, $__interval_ms/1000) AS time,
       CASE successful WHEN 1 THEN 'successful' ELSE 'failed' END AS result, count(*) AS logins
FROM authentication_logs WHERE {AUTH_RANGE} GROUP BY 1, 2 ORDER BY 1"""
Q['login_failed_by_ip'] = f"""SELECT remote_ip AS ip, count(*) AS failed, group_concat(DISTINCT username) AS users,
       max({AUTH_TS}) AS last_attempt
FROM authentication_logs WHERE successful = 0 AND {AUTH_RANGE}
GROUP BY remote_ip ORDER BY failed DESC LIMIT 20"""
Q['login_failed_table'] = f"""SELECT {AUTH_TS} AS time, username AS user, auth_type AS method, remote_ip AS ip,
       CASE banned WHEN 1 THEN 'yes' ELSE '' END AS regulated
FROM authentication_logs WHERE successful = 0 AND {AUTH_RANGE}
ORDER BY id DESC LIMIT 200"""
# crowdsec.db: login brute-force bans (homeserver/authelia-bf) and AppSec/WAF
# blocks (alerts with kind 'waf', scenario = the rule that matched; details
# are in the alert's events as a [{key, value}] JSON list).
Q['authelia_bans_stat'] = f"WITH {LOCAL_ALERTS} SELECT count(*) AS bans FROM local_alerts WHERE scenario = 'homeserver/authelia-bf'"
Q['waf_blocks_stat'] = f"WITH {LOCAL_ALERTS} SELECT count(*) AS blocks FROM local_alerts WHERE kind = 'waf'"
EVMETA = "(SELECT json_extract(j.value, '$.value') FROM events e, json_each(e.serialized) j WHERE e.alert_events = la.id AND json_extract(j.value, '$.key') = '{k}' LIMIT 1)"
Q['waf_table'] = f"""WITH {LOCAL_ALERTS}
SELECT la.ts AS time, la.source_ip AS ip, la.source_country AS country, la.source_as_name AS as_name,
       replace(la.scenario, 'crowdsecurity/', '') AS rule,
       {EVMETA.format(k='message')} AS message,
       {EVMETA.format(k='target_fqdn')} AS host,
       {EVMETA.format(k='uri')} AS uri
FROM local_alerts la WHERE la.kind = 'waf' ORDER BY la.ts DESC LIMIT 200"""
Q['waf_by_rule'] = f"""WITH {LOCAL_ALERTS}
SELECT replace(scenario, 'crowdsecurity/', '') AS rule, count(*) AS blocks, count(DISTINCT source_ip) AS ips
FROM local_alerts WHERE kind = 'waf' GROUP BY 1 ORDER BY blocks DESC"""
