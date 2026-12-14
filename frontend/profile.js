const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export function renderProfile({user,onSave,onLogout}){
  const details=user.details||{};
  const field=(label,name,type='text',options={})=>{
    let value=name in user?user[name]:details[name];
    if(name==='email'&&!value&&user.username?.includes('@'))value=user.username;
    const attrs=Object.entries(options).filter(([key])=>key!=='choices').map(([key,val])=>`${key}="${escape(val)}"`).join(' ');
    let control=`<input name="${name}" type="${type}" value="${escape(value)}" ${attrs}>`;
    if(type==='select')control=`<select name="${name}"><option value="">Not specified</option>${options.choices.map(([key,text])=>`<option value="${key}" ${value===key?'selected':''}>${text}</option>`).join('')}</select>`;
    if(type==='textarea')control=`<textarea name="${name}" rows="3" maxlength="1000" ${options.required?'required':''}>${escape(value)}</textarea>`;
    return `<label class="field">${label}${control}</label>`;
  };
  const row=(...fields)=>`<div class="form-row">${fields.join('')}</div>`;
  const choices=user.profile_choices||{};
  const phoneCodes=choices.phone_codes||[];
  const rawPhone=String(details.phone||'').trim();
  const matchedCode=phoneCodes.find(([code])=>rawPhone.startsWith(code))?.[0]||phoneCodes[0]?.[0]||'+91';
  const localPhone=rawPhone.startsWith(matchedCode)?rawPhone.slice(matchedCode.length).trim():rawPhone;
  const phoneField=`<label class="field">Phone number *<span class="phone-input"><select id="phone-code" aria-label="Country phone code">${phoneCodes.map(([code,label])=>`<option value="${escape(code)}" ${code===matchedCode?'selected':''}>${escape(label)}</option>`).join('')}</select><input id="phone-local" type="tel" maxlength="24" autocomplete="tel-national" required placeholder="98765 43210" value="${escape(localPhone)}"></span></label>`;
  const nameFields=row(field('First name *','first_name','text',{maxlength:150,autocomplete:'given-name',required:true}),field('Last name *','last_name','text',{maxlength:150,autocomplete:'family-name',required:true}));
  const contactFields=field('Email address *','email','email',{maxlength:254,autocomplete:'email',required:true})+row(phoneField,field('Date of birth *','date_of_birth','date',{max:new Date().toLocaleDateString('en-CA'),required:true}));
  const addressFields=field('Address line 1','address_line1','text',{maxlength:200,autocomplete:'address-line1'})+field('Address line 2 (optional)','address_line2','text',{maxlength:200,autocomplete:'address-line2'})+row(field('City / town','city','text',{maxlength:100,autocomplete:'address-level2'}),field('State / province','state','text',{maxlength:100,autocomplete:'address-level1'}))+row(field('Postal / ZIP code','postal_code','text',{maxlength:20,autocomplete:'postal-code'}),field('Country','country','text',{maxlength:100,autocomplete:'country-name'}));
  const badmintonFields=row(field('Dominant hand','dominant_hand','select',{choices:choices.dominant_hand||[]}),field('Skill level','skill_level','select',{choices:choices.skill_level||[]}))+row(field('Preferred format','preferred_format','select',{choices:choices.preferred_format||[]}),field('Years playing','years_playing','number',{min:0,max:100,step:1}))+field('Club / academy','club','text',{maxlength:150})+row(field('Height (inches)','height_in','number',{min:12,max:120,step:0.1}),field('Weight (kg)','weight_kg','number',{min:10,max:400,step:0.1}));
  const section=(title,description,fields)=>`<section class="card panel profile-details profile-section"><h2>${title}</h2><p class="muted">${description}</p>${fields}</section>`;
  const initials=[user.first_name,user.last_name].filter(Boolean).map(n=>n[0]).join('')||user.username.slice(0,2);
  const joined=user.joined_at?new Intl.DateTimeFormat(undefined,{month:'long',year:'numeric'}).format(new Date(user.joined_at)):'—';
  const onboardingBanner=!user.profile_complete?'<p class="notice" role="status" style="margin-bottom:20px"><strong>One quick step:</strong> Fill in the * boxes below and click Save to start using the app.</p>':'';
  document.querySelector('#content').innerHTML=`<div class="heading"><div><span class="eyebrow">ACCOUNT</span><h1>Your profile</h1><p>Fill in the * boxes so we know who you are. Everything else is optional.</p></div></div>${onboardingBanner}<div class="profile-layout"><section class="card profile-summary"><div class="profile-avatar" aria-hidden="true">${escape(initials.toUpperCase())}</div><h2>${escape(user.name)}</h2><p class="muted">@${escape(user.username)}</p><span class="badge profile-role">${escape(user.role)}</span><hr><dl><div><dt>Joined</dt><dd>${escape(joined)}</dd></div><div><dt>App</dt><dd>Shuttle Sense</dd></div></dl></section><div><form id="profile-form">${section('About you','Required boxes are marked with *.',nameFields+contactFields)}${section('Address (optional)','Only you can see this.',addressFields)}${section('Badminton info (optional)','Height helps us estimate your jump height better.',badmintonFields)}${section('Account','Your login username.',`<label class="field">Username<input value="${escape(user.username)}" readonly></label><label class="field">Role<input value="${escape(user.role)}" readonly></label><p id="profile-status" role="status" aria-live="polite"></p><button class="primary" id="save-profile">Save</button>` )}</form><section class="card panel profile-signout"><div><h2>Log out</h2><p class="muted">Your videos and settings stay saved in your account.</p></div><button class="outline" id="profile-logout">Log out</button></section></div></div>`;
  const form=document.querySelector('#profile-form'),status=document.querySelector('#profile-status');
  form.onsubmit=async event=>{
    event.preventDefault();const button=document.querySelector('#save-profile');button.disabled=true;status.textContent='Saving your profile…';status.className='';
    const values=Object.fromEntries(new FormData(form));
    const phoneCode=document.querySelector('#phone-code')?.value||'';
    const phoneLocal=(document.querySelector('#phone-local')?.value||'').trim();
    values.phone=phoneLocal?(phoneCode?`${phoneCode} ${phoneLocal}`:phoneLocal):'';
    for(const req of ['first_name','last_name','email','phone','date_of_birth']){if(!String(values[req]||'').trim()){status.textContent='Please fill in all required personal and contact details.';status.className='error';button.disabled=false;return;}}
    for(const name of ['date_of_birth','years_playing','height_in','weight_kg'])if(values[name]==='')values[name]=null;
    try{await onSave(values);}catch(error){status.textContent=error.message;status.className='error';status.scrollIntoView({block:'center',behavior:'smooth'});}finally{button.disabled=false;}
  };
  document.querySelector('#profile-logout').onclick=async()=>{const button=document.querySelector('#profile-logout');button.disabled=true;try{await onLogout();}catch(error){status.textContent=error.message;status.className='error';}finally{button.disabled=false;}};
}
