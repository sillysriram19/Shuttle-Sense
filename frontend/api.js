export class ApiError extends Error {
  constructor(message,status=0){super(message);this.status=status;}
}

export class ApiClient {
  constructor(fetcher=globalThis.fetch.bind(globalThis)){this.fetcher=fetcher;this.csrf='';}
  async request(path,{method='GET',body,blob=false,signal,timeoutMs}={}){
    if(!path.startsWith('/api/'))throw new ApiError('Invalid API path.');
    const headers={'Accept':blob?'*/*':'application/json'};
    if(!['GET','HEAD'].includes(method))headers['X-CSRFToken']=this.csrf;
    if(body!==undefined&&!(body instanceof FormData)){headers['Content-Type']='application/json';body=JSON.stringify(body);}
    const waitMs=timeoutMs??(method==='POST'&&body instanceof FormData?300000:20000);
    const controller=new AbortController();
    let timedOut=false;
    const abortFromCaller=()=>controller.abort();
    if(signal?.aborted)controller.abort();
    else signal?.addEventListener('abort',abortFromCaller,{once:true});
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},waitMs);
    try{
      const response=await this.fetcher(path,{method,body,headers,credentials:'same-origin',signal:controller.signal});
      if(response.status===204)return null;
      if(!response.ok){let message=`Request failed (${response.status}).`;try{const data=await response.json();message=data.detail||Object.entries(data).map(([k,v])=>`${k}: ${Array.isArray(v)?v.join(' '):String(v)}`).join(' ');}catch{}throw new ApiError(message,response.status);}
      if(blob)return await response.blob();
      const data=await response.json();if(data.csrf_token)this.csrf=data.csrf_token;return data;
    }catch(error){
      if(error instanceof ApiError)throw error;
      if(controller.signal.aborted)throw new ApiError(timedOut?'Request timed out. Check My videos before trying again.':'Request cancelled.');
      throw new ApiError('Cannot connect right now. Please try again.');
    }finally{
      clearTimeout(timeout);signal?.removeEventListener('abort',abortFromCaller);
    }
  }
  async paginated(path,expectedPath){
    const rows=[],seen=new Set();
    while(path){
      if(seen.has(path))throw new ApiError('Repeated pagination page.');
      seen.add(path);
      const data=await this.request(path);
      if(Array.isArray(data))return rows.concat(data);
      if(!Array.isArray(data.results))throw new ApiError('Invalid paginated response.');
      rows.push(...data.results);
      if(!data.next)break;
      const next=new URL(data.next,globalThis.location?.origin||'http://localhost');
      if(next.pathname!==expectedPath)throw new ApiError('Invalid pagination URL.');
      path=next.pathname+next.search;
    }
    return rows;
  }

  me(){return this.request('/api/auth/me/');}
  login(username,password){return this.request('/api/auth/login/',{method:'POST',body:{username,password}});}
  register(username,password){return this.request('/api/auth/register/',{method:'POST',body:{username,password}});}
  logout(){return this.request('/api/auth/logout/',{method:'POST',body:{}});}
  profile(){return this.request('/api/auth/profile/');}
  updateProfile(body){return this.request('/api/auth/profile/',{method:'PATCH',body});}
  dashboard(){return this.request('/api/sessions/dashboard/');}
  calculate(body){return this.request('/api/calculations/',{method:'POST',body});}
  sessions(){return this.paginated('/api/sessions/','/api/sessions/');}
  create(form){return this.request('/api/sessions/',{method:'POST',body:form});}
  update(id,body){return this.request(`/api/sessions/${encodeURIComponent(id)}/`,{method:'PATCH',body});}
  detectCourt(form){return this.request('/api/sessions/detect-court/',{method:'POST',body:form});}
  refineCourt(form){return this.request('/api/sessions/refine-court/',{method:'POST',body:form});}
  detectPose(form,signal){return this.request('/api/sessions/detect-pose/',{method:'POST',body:form,signal});}
  remove(id){return this.request(`/api/sessions/${encodeURIComponent(id)}/`,{method:'DELETE'});}
  action(id,name){if(!['process','cancel'].includes(name))throw new ApiError('Invalid session action.');return this.request(`/api/sessions/${encodeURIComponent(id)}/${name}/`,{method:'POST',body:{}});}
  feedback(id,text){return this.request(`/api/sessions/${encodeURIComponent(id)}/feedback/`,{method:'POST',body:{text}});}
  report(id,format='csv'){return this.request(`/api/sessions/${encodeURIComponent(id)}/report-${format}/`,{blob:true});}
  video(id){return this.request(`/api/sessions/${encodeURIComponent(id)}/recording/`,{blob:true,timeoutMs:300000});}
  prepareTrackedVideo(id){return this.request(`/api/sessions/${encodeURIComponent(id)}/prepare-tracked-video/`,{method:'POST',body:{}});}
  trackedVideoStatus(id){return this.request(`/api/sessions/${encodeURIComponent(id)}/tracked-video/?status=1`);}
  trackedVideo(id){return this.request(`/api/sessions/${encodeURIComponent(id)}/tracked-video/`,{blob:true,timeoutMs:600000});}
  goals(date=''){return this.paginated('/api/goals/'+(date?`?date=${encodeURIComponent(date)}`:''),'/api/goals/');}
  createGoal(body){return this.request('/api/goals/',{method:'POST',body});}
  updateGoal(id,body){return this.request(`/api/goals/${encodeURIComponent(id)}/`,{method:'PATCH',body});}
  deleteGoal(id){return this.request(`/api/goals/${encodeURIComponent(id)}/`,{method:'DELETE'});}
}

export function sessionFromApi(row){
  const duration=row.display_metrics?.duration_seconds;
  return {...row,remote:true,date:row.created_at?.slice(0,10)||'',type:'Uploaded video',duration:Number.isFinite(duration)?`${Math.floor(duration/60)}:${String(Math.floor(duration%60)).padStart(2,'0')}`:'—',score:row.display_metrics?.score??null,jump:row.display_metrics?.jump_cm??null,jump_in:row.display_metrics?.jump_in??null};
}
