export class ApiError extends Error {
  constructor(message,status=0){super(message);this.status=status;}
}

export class ApiClient {
  constructor(fetcher=globalThis.fetch.bind(globalThis)){this.fetcher=fetcher;this.csrf='';}
  async request(path,{method='GET',body,blob=false,signal}={}){
    if(!path.startsWith('/api/'))throw new ApiError('Invalid API path.');
    const headers={'Accept':blob?'*/*':'application/json'};
    if(!['GET','HEAD'].includes(method))headers['X-CSRFToken']=this.csrf;
    if(body!==undefined&&!(body instanceof FormData)){headers['Content-Type']='application/json';body=JSON.stringify(body);}
    const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),method==='POST'&&body instanceof FormData?300000:20000);
    let response;
    try{response=await this.fetcher(path,{method,body,headers,credentials:'same-origin',signal:signal||controller.signal});}
    catch(error){throw new ApiError(error.name==='AbortError'?'Request timed out. Check the session list before retrying an upload.':'Cannot reach the Django backend.');}
    finally{clearTimeout(timeout);}
    if(response.status===204)return null;
    if(!response.ok){let message=`Request failed (${response.status}).`;try{const data=await response.json();message=data.detail||Object.entries(data).map(([k,v])=>`${k}: ${Array.isArray(v)?v.join(' '):String(v)}`).join(' ');}catch{}throw new ApiError(message,response.status);}
    if(blob)return response.blob();
    const data=await response.json();if(data.csrf_token)this.csrf=data.csrf_token;return data;
  }
  me(){return this.request('/api/auth/me/');}
  login(username,password){return this.request('/api/auth/login/',{method:'POST',body:{username,password}});}
  register(username,password){return this.request('/api/auth/register/',{method:'POST',body:{username,password}});}
  logout(){return this.request('/api/auth/logout/',{method:'POST',body:{}});}
  profile(){return this.request('/api/auth/profile/');}
  updateProfile(body){return this.request('/api/auth/profile/',{method:'PATCH',body});}
  dashboard(){return this.request('/api/sessions/dashboard/');}
  calculate(body){return this.request('/api/calculations/',{method:'POST',body});}
  async sessions(){let path='/api/sessions/',rows=[];while(path){const data=await this.request(path);if(Array.isArray(data))return data;rows.push(...data.results);if(data.next){const next=new URL(data.next,globalThis.location?.origin||'http://localhost');if(next.pathname!=='/api/sessions/')throw new ApiError('Invalid pagination URL.');path=next.pathname+next.search;}else path=null;}return rows;}
  create(form){return this.request('/api/sessions/',{method:'POST',body:form});}
  update(id,body){return this.request(`/api/sessions/${encodeURIComponent(id)}/`,{method:'PATCH',body});}
  remove(id){return this.request(`/api/sessions/${encodeURIComponent(id)}/`,{method:'DELETE'});}
  action(id,name){if(!['process','cancel'].includes(name))throw new ApiError('Invalid session action.');return this.request(`/api/sessions/${encodeURIComponent(id)}/${name}/`,{method:'POST',body:{}});}
  report(id,format='csv'){return this.request(`/api/sessions/${encodeURIComponent(id)}/report-${format}/`,{blob:true});}
  video(id){return this.request(`/api/sessions/${encodeURIComponent(id)}/recording/`,{blob:true});}
}

export function sessionFromApi(row){
  const duration=row.display_metrics?.duration_seconds;
  return {...row,remote:true,date:row.created_at?.slice(0,10)||'',type:'Uploaded video',duration:Number.isFinite(duration)?`${Math.floor(duration/60)}:${String(Math.floor(duration%60)).padStart(2,'0')}`:'—',score:row.display_metrics?.score??null,jump:row.display_metrics?.jump_cm??null};
}
