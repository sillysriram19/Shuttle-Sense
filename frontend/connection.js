import {ApiClient,sessionFromApi} from './api.js';

export const api=new ApiClient();
export const connection={user:null,available:false,checking:true,error:'',sessionsLoaded:false};
export function userLabel(){return connection.user?.name||'Guest';}
export function statusLabel(){return connection.checking?'Connecting…':!connection.available?'Backend offline':connection.user?'Connected':'Sign in';}
export async function identify(){
  connection.checking=true;
  try{const data=await api.me();connection.available=true;connection.user=data.user;connection.error='';return data;}
  catch(error){connection.available=false;connection.user=null;connection.error=error.message;throw error;}
  finally{connection.checking=false;}
}
export async function loadSessions(){return (await api.sessions()).map(sessionFromApi);}
