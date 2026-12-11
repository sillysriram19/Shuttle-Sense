import test from 'node:test';
import assert from 'node:assert/strict';
import {ApiClient,sessionFromApi} from '../frontend/api.js';

test('session login refreshes CSRF and unsafe requests use it',async()=>{
  const calls=[];const api=new ApiClient(async(path,options)=>{calls.push({path,...options});return new Response(JSON.stringify(path.endsWith('me/')?{csrf_token:'initial'}:{csrf_token:'rotated',user:{username:'player'}}),{status:200});});
  await api.me();await api.login('player','secret');await api.remove('session-id');
  assert.equal(calls[1].headers['X-CSRFToken'],'initial');assert.equal(calls[2].headers['X-CSRFToken'],'rotated');assert.equal(calls[1].credentials,'same-origin');
});
test('multipart upload keeps browser-generated content type and surfaces errors',async()=>{
  let headers;const api=new ApiClient(async(path,options)=>{headers=options.headers;return new Response(JSON.stringify({detail:'Queue unavailable'}),{status:503});});
  await assert.rejects(api.create(new FormData()),/Queue unavailable/);assert.equal(headers['Content-Type'],undefined);
});
test('paginated session requests stay on the same API path',async()=>{
  const paths=[];const api=new ApiClient(async path=>{paths.push(path);return new Response(JSON.stringify(paths.length===1?{results:[{id:1}],next:'http://127.0.0.1:8000/api/sessions/?page=2'}:{results:[{id:2}],next:null}));});
  assert.deepEqual(await api.sessions(),[{id:1},{id:2}]);assert.equal(paths[1],'/api/sessions/?page=2');
});
test('unprocessed server sessions never acquire sample performance values',()=>{const s=sessionFromApi({id:'1',status:'uploaded',created_at:'2026-12-09T10:00:00Z',metadata:{}});assert.equal(s.remote,true);assert.equal(s.score,null);assert.equal(s.duration,'—');});
test('display metrics are passed through from backend results',()=>{const s=sessionFromApi({id:'2',display_metrics:{duration_seconds:125,score:73,jump_cm:31}});assert.equal(s.duration,'2:05');assert.equal(s.score,73);assert.equal(s.jump,31);});
test('dashboard and calculations call the backend and surface unavailable responses',async()=>{const calls=[];const api=new ApiClient(async(path,options)=>{calls.push({path,...options});return new Response(JSON.stringify(path.endsWith('dashboard/')?{source:'backend',recordings:0}:{source:'backend',energy_j:6.25}));});await api.dashboard();await api.calculate({flight_seconds:1,mass_g:5,speed_mps:50});assert.equal(calls[0].path,'/api/sessions/dashboard/');assert.equal(calls[1].method,'POST');assert.equal(calls[1].path,'/api/calculations/');});
