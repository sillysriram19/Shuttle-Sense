const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export function renderProfile({user,onSave,onLogout}){
  const details=user.details||{};
  const field=(label,name,type='text',options={})=>{
    const value=name in user?user[name]:details[name];
    const attrs=Object.entries(options).filter(([key])=>key!=='choices').map(([key,val])=>`${key}="${escape(val)}"`).join(' ');
    let control=`<input name="${name}" type="${type}" value="${escape(value)}" ${attrs}>`;
    if(type==='select')control=`<select name="${name}"><option value="">Not specified</option>${options.choices.map(([key,text])=>`<option value="${key}" ${value===key?'selected':''}>${text}</option>`).join('')}</select>`;
    if(type==='textarea')control=`<textarea name="${name}" rows="3" maxlength="1000">${escape(value)}</textarea>`;
    return `<label class="field">${label}${control}</label>`;
  };
  const row=(...fields)=>`<div class="form-row">${fields.join('')}</div>`;
  const nameFields=row(field('First name','first_name','text',{maxlength:150,autocomplete:'given-name'}),field('Last name','last_name','text',{maxlength:150,autocomplete:'family-name'}));
  const contactFields=field('Email address','email','email',{maxlength:254,autocomplete:'email'})+row(field('Phone number','phone','tel',{maxlength:30,autocomplete:'tel'}),field('Date of birth','date_of_birth','date',{max:new Date().toLocaleDateString('en-CA')}))+field('About you / training goals','bio','textarea');
  const addressFields=field('Address line 1','address_line1','text',{maxlength:200,autocomplete:'address-line1'})+field('Address line 2 (optional)','address_line2','text',{maxlength:200,autocomplete:'address-line2'})+row(field('City / town','city','text',{maxlength:100,autocomplete:'address-level2'}),field('State / province','state','text',{maxlength:100,autocomplete:'address-level1'}))+row(field('Postal / ZIP code','postal_code','text',{maxlength:20,autocomplete:'postal-code'}),field('Country','country','text',{maxlength:100,autocomplete:'country-name'}));
  const badmintonFields=row(field('Dominant hand','dominant_hand','select',{choices:[['right','Right-handed'],['left','Left-handed'],['both','Ambidextrous']]}),field('Skill level','skill_level','select',{choices:[['beginner','Beginner'],['intermediate','Intermediate'],['advanced','Advanced'],['competitive','Competitive']]}))+row(field('Preferred format','preferred_format','select',{choices:[['singles','Singles'],['doubles','Doubles'],['mixed','Mixed doubles'],['all','All formats']]}),field('Years playing','years_playing','number',{min:0,max:100,step:1}))+field('Club / academy','club','text',{maxlength:150})+row(field('Height (cm)','height_cm','number',{min:30,max:300,step:0.1}),field('Weight (kg)','weight_kg','number',{min:10,max:400,step:0.1}));
  const section=(title,description,fields)=>`<section class="card panel profile-details profile-section"><h2>${title}</h2><p class="muted">${description}</p>${fields}</section>`;
  const initials=[user.first_name,user.last_name].filter(Boolean).map(n=>n[0]).join('')||user.username.slice(0,2);
  const joined=user.joined_at?new Intl.DateTimeFormat(undefined,{month:'long',year:'numeric'}).format(new Date(user.joined_at)):'—';
  document.querySelector('#content').innerHTML=`<div class="heading"><div><span class="eyebrow">YOUR ACCOUNT</span><h1>Your profile.</h1><p>Personal details, address and playing preferences. Additional fields are optional.</p></div></div><div class="profile-layout"><section class="card profile-summary"><div class="profile-avatar" aria-hidden="true">${escape(initials.toUpperCase())}</div><h2>${escape(user.name)}</h2><p class="muted">@${escape(user.username)}</p><span class="badge profile-role">${escape(user.role)}</span><hr><dl><div><dt>Member since</dt><dd>${escape(joined)}</dd></div><div><dt>Workspace</dt><dd>Shuttle Sense</dd></div></dl></section><div><form id="profile-form">${section('Personal & contact details','Keep your player information up to date.',nameFields+contactFields)}${section('Address','Saved privately to your account.',addressFields)}${section('Badminton profile','Tell us about your playing preferences.',badmintonFields)}${section('Account information','Your username and permissions are managed separately.',`<label class="field">Username<input value="${escape(user.username)}" readonly></label><label class="field">Account role<input value="${escape(user.role)}" readonly></label><p id="profile-status" role="status" aria-live="polite"></p><button class="primary" id="save-profile">Save all changes</button>` )}</form><section class="card panel profile-signout"><div><h2>Sign out of your workspace</h2><p class="muted">Your saved profile and sessions stay in your account.</p></div><button class="outline" id="profile-logout">Log out</button></section></div></div>`;
  const form=document.querySelector('#profile-form'),status=document.querySelector('#profile-status');
  form.onsubmit=async event=>{
    event.preventDefault();const button=document.querySelector('#save-profile');button.disabled=true;status.textContent='Saving your profile…';status.className='';
    const values=Object.fromEntries(new FormData(form));
    for(const name of ['date_of_birth','years_playing','height_cm','weight_kg'])if(values[name]==='')values[name]=null;
    try{await onSave(values);}catch(error){status.textContent=error.message;status.className='error';status.scrollIntoView({block:'center',behavior:'smooth'});}finally{button.disabled=false;}
  };
  document.querySelector('#profile-logout').onclick=async()=>{const button=document.querySelector('#profile-logout');button.disabled=true;try{await onLogout();}catch(error){status.textContent=error.message;status.className='error';}finally{button.disabled=false;}};
}
