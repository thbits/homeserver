"""Builds the CrowdSec Grafana dashboards (Metabase-template equivalents) from queries.py."""
import json,sys,os
from queries import Q
DS={"type":"frser-sqlite-datasource","uid":"crowdsec-db"}
LINKS=[{"title":"CrowdSec","type":"dashboards","tags":["crowdsec"],"asDropdown":True,"includeVars":False,"keepTime":True}]
class D:
    def __init__(s): s.p=[]
    def add(s,ptype,title,key,x,y,w,h,qtype="table",timecols=(),desc="",fc=None,opts=None,**kw):
        p={"id":len(s.p)+1,"type":ptype,"title":title,"description":desc,"datasource":DS,"gridPos":{"x":x,"y":y,"w":w,"h":h},
           "targets":[{"refId":"A","datasource":DS,"queryType":qtype,"queryText":Q[key],"rawQueryText":Q[key],"timeColumns":list(timecols)}],
           "fieldConfig":fc or {"defaults":{},"overrides":[]},"options":opts or {}}
        p.update(kw); s.p.append(p)
    def row(s,title,y): s.p.append({"id":len(s.p)+1,"type":"row","title":title,"collapsed":False,"gridPos":{"x":0,"y":y,"w":24,"h":1},"panels":[]})
def stat(d,title,key,x,w,color,desc):
    d.add("stat",title,key,x,0,w,4,desc=desc,fc={"defaults":{"color":{"mode":"fixed","fixedColor":color},"unit":"short"},"overrides":[]},
          opts={"reduceOptions":{"calcs":["lastNotNull"],"fields":"","values":False},"colorMode":"background","graphMode":"none","textMode":"value","justifyMode":"center"})
def pie(d,title,key,x,y,w,h,field):
    d.add("piechart",title,key,x,y,w,h,fc={"defaults":{"color":{"mode":"palette-classic"}},"overrides":[]},
          opts={"pieType":"donut","reduceOptions":{"values":True,"calcs":[],"fields":f"/^{field}$/"},"displayLabels":["percent"],
                "legend":{"displayMode":"table","placement":"right","values":["value","percent"]},"tooltip":{"mode":"single"}})
def bars(d,title,key,x,y,w,h,field,desc=""):
    d.add("bargauge",title,key,x,y,w,h,desc=desc,fc={"defaults":{"color":{"mode":"continuous-YlRd"},"min":0},"overrides":[]},
          opts={"orientation":"horizontal","displayMode":"gradient","showUnfilled":True,"valueMode":"color","namePlacement":"left",
                "reduceOptions":{"calcs":[],"fields":f"/^{field}$/","values":True}})
def bar_cell(f): return {"matcher":{"id":"byName","options":f},"properties":[{"id":"custom.cellOptions","value":{"type":"gauge","mode":"basic"}},{"id":"color","value":{"mode":"continuous-YlRd"}}]}
def table(d,title,key,x,y,w,h,timecols=(),sort=None,desc="",overrides=()):
    d.add("table",title,key,x,y,w,h,timecols=timecols,desc=desc,
          fc={"defaults":{"custom":{"align":"auto","filterable":True}},"overrides":list(overrides)},
          opts={"showHeader":True,"cellHeight":"sm","footer":{"show":False},"sortBy":[sort] if sort else []})
def dashboard(uid,title,d,desc,time="now-7d",templating=()):
    return {"uid":uid,"title":title,"tags":["crowdsec"],"links":LINKS,"timezone":"browser","schemaVersion":39,"editable":False,
            "time":{"from":time,"to":"now"},"refresh":"1m","graphTooltip":1,"description":desc,
            "panels":d.p,"templating":{"list":list(templating)},"annotations":{"list":[]}}

# ---- CS - Main Dashboard
m=D()
stat(m,"Total Alerts","stat_alerts",0,4,"orange","Alerts raised by this CrowdSec engine in the time range (community blocklist updates excluded).")
stat(m,"Active Decisions (local)","stat_active_bans",4,5,"dark-red","IPs banned right now by this engine or cscli: the Traefik bouncer answers them with 403.")
stat(m,"Attacking IPs","stat_ips",9,5,"red","Distinct source IPs behind the alerts.")
stat(m,"Countries","stat_countries",14,5,"purple","Distinct source countries.")
stat(m,"Community blocklist","stat_blocklist",19,5,"blue","IPs blocked right now from CrowdSec's community blocklist (CAPI) and lists.")
m.add("geomap","Map","map_country",0,4,14,13,desc="Alerts per source country. Bubble size and color = alerts; hover for details.",
      fc={"defaults":{"color":{"mode":"continuous-YlRd"}},"overrides":[]},
      opts={"view":{"id":"zero","lat":25,"lon":10,"zoom":1.4},"controls":{"showZoom":True,"mouseWheelZoom":True,"showAttribution":True},
            "basemap":{"type":"default","name":"Basemap","config":{}},
            "layers":[{"type":"markers","name":"Countries","tooltip":True,
                       "location":{"mode":"lookup","lookup":"country","gazetteer":"public/gazetteer/countries.json"},
                       "config":{"showLegend":True,"style":{"size":{"field":"alerts","min":5,"max":30,"fixed":5},"color":{"field":"alerts"},
                                 "opacity":0.6,"symbol":{"mode":"fixed","fixed":"img/icons/marker/circle.svg"},
                                 "text":{"mode":"field","field":"country","fixed":""},
                                 "textConfig":{"fontSize":10,"offsetX":0,"offsetY":0,"textAlign":"center","textBaseline":"middle"}}}}],
            "tooltip":{"mode":"details"}})
pie(m,"By Scenario","by_scenario",14,4,10,13,"alerts")
m.add("timeseries","Scenarios Timeline","timeline",0,17,24,8,qtype="time series",timecols=("time",),
      fc={"defaults":{"custom":{"drawStyle":"bars","fillOpacity":80,"stacking":{"mode":"normal","group":"A"},"lineWidth":1,"showPoints":"never"},"unit":"short","min":0},"overrides":[]},
      opts={"legend":{"displayMode":"table","placement":"right","calcs":["sum"],"sortBy":"Total","sortDesc":True},"tooltip":{"mode":"multi","sort":"desc"}})
bars(m,"Top IPs","top_ips_bar",0,25,12,11,"alerts","Source IPs with the most alerts (country in brackets).")
pie(m,"By AS Name","by_as",12,25,12,11,"alerts")
table(m,"Blocked right now (active local bans)","active_bans",0,36,24,9,timecols=("banned_at","expires"),sort={"displayName":"banned_at","desc":True},
      desc="Local decisions still in force: these IPs get 403 from the Traefik bouncer until 'expires'.")
table(m,"Top attacking IPs","top_ips",0,45,24,10,timecols=("first_seen","last_seen"),sort={"displayName":"alerts","desc":True},overrides=[bar_cell("alerts")])
table(m,"Top countries","top_countries",0,55,8,9,sort={"displayName":"alerts","desc":True},overrides=[bar_cell("alerts")])
table(m,"Top scenarios","top_scenarios",8,55,16,9,sort={"displayName":"alerts","desc":True},overrides=[bar_cell("alerts")])
table(m,"Top networks (AS)","top_as",0,64,12,9,sort={"displayName":"alerts","desc":True},overrides=[bar_cell("alerts")])
table(m,"Community blocklist (active)","blocklist_by_scenario",12,64,12,9,sort={"displayName":"ips","desc":True},overrides=[bar_cell("ips")])
table(m,"Bouncers","bouncers",0,73,24,7,timecols=("last_pull",),sort={"displayName":"last_pull","desc":True},desc="Registered bouncers and when each last pulled decisions.")

# ---- CS - Alerts History
h=D()
stat(h,"Alerts","stat_alerts",0,8,"orange","Alerts in the time range.")
stat(h,"Attacking IPs","stat_ips",8,8,"red","Distinct source IPs.")
stat(h,"Countries","stat_countries",16,8,"purple","Distinct source countries.")
table(h,"Alerts History","alerts_history",0,4,24,22,timecols=("date","started","stopped"),sort={"displayName":"date","desc":True},
      desc="Every alert in the time range. Columns are filterable (funnel icon in the header).")

# ---- CS - Actives Decisions List
v=D()
v.add("piechart","Active decisions by origin","decisions_by_origin",0,0,8,8,
      fc={"defaults":{"color":{"mode":"palette-classic"}},"overrides":[]},
      opts={"pieType":"donut","reduceOptions":{"values":True,"calcs":[],"fields":"/^decisions$/"},"displayLabels":["value"],
            "legend":{"displayMode":"table","placement":"right","values":["value"]}})
stat(v,"Active local bans","stat_active_bans",8,8,"dark-red","Banned by this engine or cscli.")
stat(v,"Community blocklist","stat_blocklist",16,8,"blue","From CAPI and subscribed lists.")
for p in v.p[1:]: p["gridPos"]["h"]=8
table(v,"Actives Decisions List","decisions_list",0,8,24,20,timecols=("until","date"),sort={"displayName":"date","desc":True},
      desc="Decisions in force for the selected origins (top of the page). Community lists are large; the table shows the newest 5000.")
origin_var={"name":"origin","label":"Origin","type":"query","datasource":DS,"refresh":1,"multi":True,"includeAll":True,
            "query":{"queryText":Q['origin_var'],"rawQueryText":Q['origin_var'],"queryType":"table","timeColumns":[]},
            "definition":Q['origin_var'],"current":{"selected":True,"text":["crowdsec"],"value":["crowdsec"]},"options":[],"sort":1}

out=sys.argv[1]; os.makedirs(out,exist_ok=True)
for fn,dash in (("crowdsec-main.json",dashboard("crowdsec-main","CS - Main Dashboard",m,"Attacks, bans and blocklists from CrowdSec's own database (crowdsec.db, read-only).")),
                ("crowdsec-alerts-history.json",dashboard("crowdsec-alerts","CS - Alerts History",h,"All alerts raised by this CrowdSec engine.")),
                ("crowdsec-decisions.json",dashboard("crowdsec-decisions","CS - Actives Decisions List",v,"Decisions currently in force.",templating=[origin_var]))):
    json.dump(dash,open(os.path.join(out,fn),"w"),indent=2); print(fn,len(dash["panels"]),"panels")
