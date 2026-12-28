const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export function renderProfile({user,onSave,onLogout}){
  const details=user.details||{};
  const field=(label,name,type='text',options={})=>{
    const value=name in user?user[name]:details[name];
    const attrs=Object.entries(options).filter(([key])=>key!=='choices').map(([key,val])=>`${key}="${escape(val)}"`).join(' ');
    let control=`<input name="${name}" type="${type}" value="${escape(value)}" ${attrs}>`;
    if(type==='select')control=`<select name="${name}" ${options.choices.length?'':'disabled'}>${options.choices.map(([key,text])=>`<option value="${escape(key)}" ${(value??'')===key?'selected':''}>${escape(text)}</option>`).join('')}</select>`;
    return `<label class="field">${label}${control}</label>`;
  };
  const row=(...fields)=>`<div class="form-row">${fields.join('')}</div>`;
  const choices=user.profile_choices||{};
  const nameFields=row(field('First name (optional)','first_name','text',{maxlength:150,autocomplete:'given-name'}),field('Last name (optional)','last_name','text',{maxlength:150,autocomplete:'family-name'}));
  const badmintonFields=row(field('Dominant hand (optional)','dominant_hand','select',{choices:choices.dominant_hand||[]}),field('Skill level (optional)','skill_level','select',{choices:choices.skill_level||[]}))+field('Height in feet (optional — used for jump estimates)','height_ft','text',{inputmode:'decimal',placeholder:'e.g. 5.75'});
  const section=(title,description,fields)=>`<section class="card panel profile-details profile-section"><h2>${title}</h2><p class="muted">${description}</p>${fields}</section>`;
  const initials=[user.first_name,user.last_name].filter(Boolean).map(n=>n[0]).join('')||user.username.slice(0,2);
  const joined=user.joined_at?new Intl.DateTimeFormat(undefined,{month:'long',year:'numeric'}).format(new Date(user.joined_at)):'—';
  document.querySelector('#content').innerHTML=`<div class="heading"><div><span class="eyebrow">ACCOUNT</span><h1>Your profile</h1><p>Only your username is required. Everything here is optional.</p></div></div><div class="profile-layout"><section class="card profile-summary"><div class="profile-avatar" aria-hidden="true">${escape(initials.toUpperCase())}</div><h2>${escape(user.name)}</h2><p class="muted">@${escape(user.username)}</p><span class="badge profile-role">${escape(user.role)}</span><hr><dl><div><dt>Joined</dt><dd>${escape(joined)}</dd></div><div><dt>App</dt><dd>Shuttle Sense</dd></div></dl></section><div><form id="profile-form" novalidate>${section('Display name (optional)','Shown in your workspace.',nameFields)}${section('Badminton info (optional)','Height helps us estimate your jump height better.',badmintonFields)}${section('Account','Your login username.',`<label class="field">Username<input value="${escape(user.username)}" readonly></label><label class="field">Role<input value="${escape(user.role)}" readonly></label><p id="profile-status" role="status" aria-live="polite"></p><button class="primary" id="save-profile">Save</button>` )}</form><section class="card panel profile-signout"><div><h2>Log out</h2><p class="muted">Your videos and settings stay saved in your account.</p></div><button class="outline" id="profile-logout">Log out</button></section></div></div>`;
  const form=document.querySelector('#profile-form'),status=document.querySelector('#profile-status');
  form.onsubmit=async event=>{
    event.preventDefault();const button=document.querySelector('#save-profile');button.disabled=true;status.textContent='';status.className='';
    const values=Object.fromEntries(new FormData(form));
    if(values.height_ft==='')values.height_ft=null;
    try{await onSave(values);}catch(error){status.textContent=error.message;status.className='error';status.scrollIntoView({block:'center',behavior:'smooth'});}finally{button.disabled=false;}
  };
  document.querySelector('#profile-logout').onclick=async()=>{const button=document.querySelector('#profile-logout');button.disabled=true;try{await onLogout();}catch(error){status.textContent=error.message;status.className='error';}finally{button.disabled=false;}};
}
