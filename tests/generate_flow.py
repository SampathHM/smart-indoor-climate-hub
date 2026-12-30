import json, pathlib
base=pathlib.Path(__file__).resolve().parents[1]
F=[]; tab='climate-flow'; broker='local-broker'
F.append(dict(id=tab,type='tab',label='Climate Hub — local system',disabled=False,info='Original MQTT topics preserved. REST API + history + dynamic device control.'))
F.append(dict(id=broker,type='mqtt-broker',name='HiveMQ CE (Docker)',broker='hivemq',port='1883',clientid='climate-node-red',autoConnect=True,usetls=False,protocolVersion=4,keepalive=60,cleansession=True))
def n(id,type,name,x,y,wires=None,**kw):
    F.append(dict(id=id,type=type,z=tab,name=name,x=x,y=y,wires=wires or [],**kw))
def fn(id,name,code,x,y,wires): n(id,'function',name,x,y,wires,func=code,outputs=len(wires),timeout=0,noerr=0,initialize='',finalize='',libs=[])
def mi(id,topic,x,y,target): n(id,'mqtt in',topic,x,y,[[target]],topic=topic,qos='1',datatype='utf8',broker=broker,nl=False,rap=True,rh=0,inputs=0)
def mo(id,x,y): n(id,'mqtt out','Publish (msg.topic)',x,y,[],topic='',qos='',retain='',broker=broker)
DEFAULT="""const defaults={version:1,temp_min:20,temp_max:25,hum_min:30,hum_max:60,mode:'REAL',sim_temp:21.5,sim_hum:45,sample_ms:2500,publish_ms:5000,display_ms:1000,oled:true,payload:'extended',onboard_led:true};
const controls={version:1,mode:'AUTO',fan:false,alert_led:false,onboard_led:false,oled:true,buzzer_enabled:true,display_ms:1000,state_ms:15000};
let cfg={...defaults,...(flow.get('config','durable')||{})};
let ctl={...controls,...(flow.get('controls','durable')||{})};
const mqtt=(topic,payload,retain=true,qos=1)=>({topic,payload:typeof payload==='string'?payload:JSON.stringify(payload),retain,qos});
const desired=()=>{const active=flow.get('activeHigh')||false;return {version:ctl.version,fan:ctl.mode==='AUTO'?active:ctl.fan,alert_led:ctl.mode==='AUTO'?active:ctl.alert_led,onboard_led:ctl.onboard_led,oled:ctl.oled,buzzer_enabled:ctl.buzzer_enabled,display_ms:ctl.display_ms,state_ms:ctl.state_ms};};
"""
mi('telemetry','climate_system1122',160,100,'process')
fn('process','Validate + cache + OLED + alert + write',DEFAULT+'''let d;try{d=JSON.parse(msg.payload);}catch(e){node.warn('Invalid JSON');return null;}
if(!d||d.device!=='pico01'||typeof d.reading_ok!=='boolean')return null;
const numeric=v=>typeof v==='number'&&Number.isFinite(v);
const ok=d.reading_ok&&numeric(d.temperature)&&numeric(d.humidity)&&d.temperature>=-40&&d.temperature<=80&&d.humidity>=0&&d.humidity<=100;
const t=ok?(numeric(d.avg_temperature)?d.avg_temperature:d.temperature):null;
const h=ok?(numeric(d.avg_humidity)?d.avg_humidity:d.humidity):null;
const applied=flow.get('senderState')?.config||cfg;
const flags=[];if(!ok)flags.push('SENSOR ERROR');else {if(t>applied.temp_max)flags.push('HOT');else if(t<applied.temp_min)flags.push('COLD');if(h>applied.hum_max)flags.push('HUMID');else if(h<applied.hum_min)flags.push('DRY');}
const status=flags.join('+')||'NORMAL';const ts=Date.now();
const latest={...d,reading_ok:ok,temperature:ok?d.temperature:null,humidity:ok?d.humidity:null,avg_temperature:t,avg_humidity:h,status,alert:status!=='NORMAL',received_at:ts};
flow.set('latest',latest);
const prev=flow.get('prevFlags')||[];const hot=flags.includes('HOT'),humid=flags.includes('HUMID');
const oldHigh=flow.get('activeHigh')||false;const prevValid=flow.get('prevValidFlags')||[];
if(ok)flow.set('activeHigh',hot||humid);
const out=[mqtt('sujeewa/pico/oled',ok?`T:${t.toFixed(1)}C H:${h.toFixed(1)}%`:'T:-- H:--',true,1)];
if(ok&&(oldHigh!== (hot||humid)||!flow.get('outputSent'))){ctl={...ctl,version:ctl.version+1};flow.set('controls',ctl,'durable');out.push(mqtt('climate/receiver/control',desired()));flow.set('outputSent',true);}
if(ok){if(hot&&!prevValid.includes('HOT'))out.push(mqtt('sujeewa/pico/alert','ALERT3',false,0));else if(humid&&!prevValid.includes('HUMID'))out.push(mqtt('sujeewa/pico/alert','HUM1',false,0));else if(oldHigh&&!hot&&!humid)out.push(mqtt('sujeewa/pico/alert','LED_OFF',false,0));}
let event=null;
if(JSON.stringify(prev)!==JSON.stringify(flags)){event={id:`${ts}-${d.sequence}`,status,active:flags.length>0,received_at:ts,temperature:t,humidity:h,mode:d.mode};let events=flow.get('events','durable')||[];events.unshift(event);flow.set('events',events.slice(0,200),'durable');out.push(mqtt('climate/alerts',event,false,1));}
flow.set('prevFlags',flags);if(ok)flow.set('prevValidFlags',flags);
const last=flow.get('lastWriteTs')||0;const pointTs=Math.max(ts,last+1);flow.set('lastWriteTs',pointTs);
const mode=['REAL','SIM_MANUAL','SIM_AUTO','SIM_ERROR'].includes(d.mode)?d.mode:'UNKNOWN';
const fields=['reading_ok='+ok,'alert='+(flags.length>0)];
if(ok){fields.push('temperature='+d.temperature,'humidity='+d.humidity,'avg_temperature='+t,'avg_humidity='+h);if(numeric(d.comfort))fields.push('comfort='+d.comfort);}
if(numeric(d.sequence))fields.push('sequence='+d.sequence);if(numeric(d.sample))fields.push('sample='+d.sample);
const line='climate,device=pico01,mode='+mode+' '+fields.join(',')+' '+pointTs;
const write={method:'POST',url:'http://influxdb:8086/api/v2/write?org=University%20of%20Oulu&bucket=IoT-Ex4&precision=ms',headers:{Authorization:'Token '+env.get('INFLUX_TOKEN'),'Content-Type':'text/plain'},payload:line};
return [out,write,{payload:latest}];''',410,100,[['out'],['write'],['debug']])
mo('out',730,100)
n('write','http request','InfluxDB write',730,160,[['writecheck']],method='use',ret='txt',paytoqs='ignore',url='',persist=False,authType='',senderr=False,headers=[])
fn('writecheck','Check database write','if(msg.statusCode!==204)node.warn("Influx write failed: "+msg.statusCode+" "+msg.payload);return null;',960,160,[[]])
n('debug','debug','Latest validated data',740,220,[],active=True,tosidebar=True,console=False,tostatus=False,complete='payload',targetType='msg')
for i,(topic,key) in enumerate([('climate/sender/state','senderState'),('climate/receiver/state','receiverState'),('climate/sender/availability','senderAvailability'),('climate/receiver/availability','receiverAvailability')]):
    mi('in'+str(i),topic,170,300+i*45,'state'+str(i));
    code=f"try{{flow.set('{key}',"+("msg.payload" if 'Availability' in key else 'JSON.parse(msg.payload)')+");}catch(e){node.warn(e.message);}return null;"
    fn('state'+str(i),'Cache '+key,code,450,300+i*45,[[]])
n('boot','inject','Restore retained settings',160,510,[['restore']],props=[{'p':'payload'}],repeat='',crontab='',once=True,onceDelay=2,topic='',payload='',payloadType='date')
fn('restore','Restore desired state',DEFAULT+"flow.set('config',cfg,'durable');flow.set('controls',ctl,'durable');return [[mqtt('climate/sender/config',cfg),mqtt('climate/receiver/control',desired())]];",450,510,[['out']])
AUTH="""const key=env.get('API_KEY');msg.headers={'Content-Type':'application/json'};const reply=(status,payload)=>{msg.statusCode=status;msg.payload=payload;return msg;};if(!key||msg.req.headers['x-api-key']!==key)return [reply(401,{error:'Invalid API key'}),null];\n"""
def endpoint(id,method,path,code,y,extra=None):
    n('http'+id,'http in',method.upper()+' '+path,170,y,[[id]],url='/api/'+path,method=method,upload=False,swaggerDoc='')
    fn(id,path,AUTH+DEFAULT+code,460,y,[['response'],[extra or 'out']])
n('response','http response','API response',770,580,[],statusCode='',headers={})
endpoint('snapshot','get','snapshot',"return [reply(200,{latest:flow.get('latest')||null,config:cfg,controls:ctl,sender:flow.get('senderState')||null,receiver:flow.get('receiverState')||null,senderAvailability:flow.get('senderAvailability')||'unknown',receiverAvailability:flow.get('receiverAvailability')||'unknown'}),null];",580)
endpoint('settings','post','config', '''let p=msg.payload;if(!p||typeof p!=='object'||Array.isArray(p))return [reply(400,{error:'Expected JSON object'}),null];
const keys=Object.keys(defaults).filter(k=>k!=='version');if(Object.keys(p).some(k=>!keys.includes(k)))return [reply(400,{error:'Unknown setting'}),null];
let c={...cfg,...p,version:cfg.version+1};const num=(v,a,b)=>typeof v==='number'&&Number.isFinite(v)&&v>=a&&v<=b;
if(!num(c.temp_min,-40,80)||!num(c.temp_max,-40,80)||c.temp_min>=c.temp_max||!num(c.hum_min,0,100)||!num(c.hum_max,0,100)||c.hum_min>=c.hum_max||!num(c.sim_temp,-40,80)||!num(c.sim_hum,0,100)||!Number.isInteger(c.sample_ms)||!num(c.sample_ms,2500,60000)||!Number.isInteger(c.publish_ms)||!num(c.publish_ms,500,60000)||!Number.isInteger(c.display_ms)||!num(c.display_ms,500,60000)||!['REAL','SIM_MANUAL','SIM_AUTO','SIM_ERROR'].includes(c.mode)||!['compact','extended'].includes(c.payload)||typeof c.oled!=='boolean'||typeof c.onboard_led!=='boolean')return [reply(400,{error:'Invalid bounds, mode or intervals'}),null];
flow.set('config',c,'durable');return [reply(202,{desired:c,delivery:'pending device acknowledgement'}),mqtt('climate/sender/config',c)];''',640)
endpoint('control','post','control','''let p=msg.payload;if(!p||typeof p!=='object'||Array.isArray(p))return [reply(400,{error:'Expected JSON object'}),null];
const keys=Object.keys(controls).filter(k=>k!=='version');if(Object.keys(p).some(k=>!keys.includes(k)))return [reply(400,{error:'Unknown control'}),null];
ctl={...ctl,...p,version:ctl.version+1};if(!['AUTO','MANUAL'].includes(ctl.mode)||keys.filter(k=>!['mode','display_ms','state_ms'].includes(k)).some(k=>typeof ctl[k]!=='boolean')||!Number.isInteger(ctl.display_ms)||ctl.display_ms<500||ctl.display_ms>60000||!Number.isInteger(ctl.state_ms)||ctl.state_ms<1000||ctl.state_ms>60000)return [reply(400,{error:'Invalid control'}),null];
flow.set('controls',ctl,'durable');return [reply(202,{desired:desired(),delivery:'pending receiver acknowledgement'}),mqtt('climate/receiver/control',desired())];''',700)
endpoint('reset','post','reset', '''// Restore settings only. Preserve historical readings, alerts and monotonic versions.
cfg={...defaults,version:cfg.version+1};ctl={...controls,version:ctl.version+1};
flow.set('config',cfg,'durable');flow.set('controls',ctl,'durable');
return [reply(202,{config:cfg,controls:ctl,delivery:'pending device acknowledgement'}),[mqtt('climate/sender/config',cfg),mqtt('climate/receiver/control',desired())]];''',940)
endpoint('beep','post','beep',"return [reply(202,{delivery:'test event queued; not acknowledged'}),mqtt('sujeewa/pico/alert','TEST_BEEP',false,0)];",760)
endpoint('alerts','get','alerts',"return [reply(200,flow.get('events','durable')||[]),null];",820)
endpoint('history','get','history','''const periods={'1h':['1h','30s'],'24h':['24h','5m'],'7d':['7d','30m'],'30d':['30d','2h']};const p=periods[msg.req.query.range||'1h'];if(!p)return [reply(400,{error:'Invalid range'}),null];const mode=msg.req.query.mode||'REAL';if(!['REAL','SIM_MANUAL','SIM_AUTO','SIM_ERROR','ALL'].includes(mode))return [reply(400,{error:'Invalid mode'}),null];
const filter=mode==='ALL'?'':` |> filter(fn:(r)=>r.mode=="${mode}")`;
const query=`from(bucket:"IoT-Ex4") |> range(start:-${p[0]}) |> filter(fn:(r)=>r._measurement=="climate" and (r._field=="temperature" or r._field=="humidity" or r._field=="comfort"))${filter} |> group(columns:["_field"]) |> aggregateWindow(every:${p[1]},fn:mean,createEmpty:false) |> keep(columns:["_time","_field","_value"])`;
msg.method='POST';msg.url='http://influxdb:8086/api/v2/query?org=University%20of%20Oulu';msg.headers={Authorization:'Token '+env.get('INFLUX_TOKEN'),'Content-Type':'application/json',Accept:'application/csv'};msg.payload=JSON.stringify({query,dialect:{header:true,annotations:[],delimiter:','}});return [null,msg];''',880,'query')
n('query','http request','Influx query',750,880,[['parse']],method='use',ret='txt',paytoqs='ignore',url='',persist=False,authType='',senderr=False,headers=[])
fn('parse','CSV to chart points','''const code=msg.statusCode;msg.headers={'Content-Type':'application/json'};if(code!==200){msg.statusCode=502;msg.payload={error:'Influx query failed',detail:String(msg.payload).slice(0,300)};return msg;}
const points={};let head=null;for(const line of String(msg.payload).split(/\\r?\\n/)){if(!line||line.startsWith('#'))continue;const a=line.split(',');if(a.includes('_time')&&a.includes('_field')&&a.includes('_value')){head=a;continue;}if(!head)continue;const time=a[head.indexOf('_time')],field=a[head.indexOf('_field')],v=Number(a[head.indexOf('_value')]);if(!time||!['temperature','humidity','comfort'].includes(field)||!Number.isFinite(v)||!Number.isFinite(Date.parse(time)))continue;points[time]??={time};points[time][field]=v;}
msg.statusCode=200;msg.payload=Object.values(points).sort((a,b)=>Date.parse(a.time)-Date.parse(b.time));return msg;''',980,880,[['response']])
(base/'docker/node-red/flows.json').write_text(json.dumps(F,indent=2))
