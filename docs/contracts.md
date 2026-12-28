# InteropX • interface contract

Run python run.py (127.0.0.1:8765). Static web/index.html on / and web/app.html on /app and all /app/*, web directory served at /. All API communication same-origin JSON. Initial GET /api/state creates a cookie-backed private local demo session by default. If login required 401, POST /api/login {username,password}. POST /api/logout {}. Error {error:string}. Use POST /api/action {action:string, ...params} for all changes, returns full fresh state as in GET /api/state. Poll state for telemetry. GET /api/state?workspace=ID selects workspace, also use this query on POST action. No ambient workspace changes.

State JSON shape (types are descriptive, id may be string or number):
~~~
{user:{name,role},workspaces:[{id,name}],workspace:{id,name,industry},
 connectors:[{id,name,kind,status,simulated:boolean,version:number,fields:Field[],records:object[],history:[{version,fields}]}],
 sourceId,targetId,mappings:Rule[],mappingVersion:number,mappingHistory:[{version,mappings}],
 adapters:[{id,version,status,created,spec:{sourceId,targetId,sourceVersion,targetVersion,mappings,...},tests:null|TestResult}],
 executions:[{id,time,version,status,success:number,failed:number,duplicates:number,latency:number,detail:string}],
 audit:[{time,actor,action,detail,workspace,version}],
 drift:[{field,kind,severity,detail}],repair:null|{mappings,detail},benchmark:null|Benchmark,
 message?:string,preview?:object}
Field={name,type,required:boolean,sample,description?:string,enum?:array,format?:string,primary?:boolean}
Rule={source:string,target:string,op:string,params:object,confidence:number (0-100),reason:string}
TestResult={passed:boolean,coverage:number (0-100),cases:[{name,input,expected,actual,passed:boolean,error:string,ms:number}]}
Benchmark={rows:[{method,accuracy,coverage,unsupported,ms}],drift:{total,detected,correct},...}
~~~
New users have one initial proposed mapping and no adapters, two workspaces. Record arrays newest first (except connectors/fields). Status values lowercase. Adapter statuses draft, validated, pending, approved, staged, active, rejected, suspended, superseded. Execution statuses success, partial, failed, duplicate. Simulated CRM -> customer db retail, payment source -> reconciliation db finance. All target writes only to local simulated records.

POST actions and extra params
- workspace {name,industry:'retail'|'finance'} (returns selected new workspace)
- connector {name,kind:'json'|'csv'|'xlsx'|'openapi'|'rest'|'postgres'|'webhook'|'crm'|'erp',data:string} (text or raw xlsx base64, URL or environment key for external)
- testConnector {id}, discover {id}, toggleConnector {id} (simulate offline)
- recommend {sourceId,targetId}, saveMapping {mappings:Rule[]}, preview {record,mappings} (returns preview), generate {mappingVersion:number,reviewed:true} (from saved mappings)
- webhook {id,eventId,record} (authenticated event ingestion using the selected webhook connector)
- test {id,records?:object[],scenario?:'normal'|'timeout'|'partial'|'malformed'|'duplicate'|'missing'|'invalid'}; only normal full suite can grant validation
- request {id}, approve {id}, reject {id}, stage {id}, activate {id}, suspend {id}, rollback {id} (id=prior approved version), run {id}
- simulateDrift {} changes current simulated source, proposeRepair {}, applyRepair {} (saves proposed rules as new mapping, user generates adapter then tests etc)
- benchmark {}

Pure domain API in api.engine (no I/O except optional AI provider)
- infer(records) -> Field[]; types string, integer, number, boolean, object, array, date, datetime
- recommend(source_fields,target_fields) -> Rule[]
- validate(mappings,source_fields,target_fields) -> list[str] (blocking errors)
- transform(record,mappings,target_fields) -> dict or raise ValueError
- compare(before_fields,after_fields) -> drift[] (severity breaking, warning, compatible, info)
- sandbox(records,mappings,source_fields,target_fields,scenario='normal') -> TestResult
- benchmark() -> Benchmark
- See [engine.md](engine.md) for operation names, parameters, validation constraints, and provider configuration. See [server-fixtures.md](server-fixtures.md) for the two customer profiles.
