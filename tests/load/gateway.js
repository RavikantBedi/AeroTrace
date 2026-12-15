import http from 'k6/http'
import { check } from 'k6'
import { Counter } from 'k6/metrics'

const base = __ENV.BASE_URL || 'http://127.0.0.1:8000'
const uploads = new Counter('accepted_uploads')
export const options = {
  scenarios: {
    burst: { executor:'per-vu-iterations', vus:100, iterations:1, maxDuration:'1m' },
    ingest: { executor:'per-vu-iterations', exec:'ingest', vus:5, iterations:1, maxDuration:'1m' },
  },
  thresholds: { checks:['rate==1'],http_req_failed:['rate==0'] },
}

export default function () {
  const batch = Array.from({length:5},()=>['GET',base+'/healthz'])
  for(const response of http.batch(batch)){
    check(response,{'live gateway':r=>r.status===200 && r.json('status')==='ok'})
  }
}

export function ingest(){
  const headers = {Authorization:'Bearer '+__ENV.ACCESS_TOKEN,'Content-Type':'application/json'}
  const points = Array.from({length:500},(_,i)=>({seconds:i,speed:i%10,battery:12+__VU/1000+Number(__ENV.RUN_ID)/1e15}))
  const url=base+'/api/v1/telemetry?filename=benchmark.json&flight_id='+__ENV.FLIGHT_ID
  const response=http.post(url,JSON.stringify(points),{headers})
  if(check(response,{'accepted unique log':r=>r.status===202 && !r.json('duplicate')})){
    uploads.add(1)
  }
}
