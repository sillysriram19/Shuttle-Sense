export function showAuthScreen({connection,onAuthenticate}){
  const form=document.querySelector('#entry-form');
  const status=document.querySelector('#entry-status');
  const submit=document.querySelector('#entry-submit');
  document.body.classList.add('signed-out');
  document.querySelector('#entry-loading').hidden=!connection.checking;
  form.hidden=connection.checking;
  status.textContent=connection.error||'';
  let register=false;
  const toggle=document.querySelector('#entry-toggle');
  const ageWrap=document.querySelector('#entry-age-wrap');
  const ageConsent=document.querySelector('#entry-age-consent');
  if(ageWrap)ageWrap.hidden=true;
  if(ageConsent)ageConsent.checked=false;
  toggle.onclick=()=>{register=!register;document.querySelector('#entry-title').textContent=register?'Start your next chapter.':'Welcome back.';submit.textContent=register?'Create account':'Sign in';toggle.textContent=register?'Already have an account? Sign in':'New to Shuttle Sense? Create an account';form.elements.password.autocomplete=register?'new-password':'current-password';if(ageWrap)ageWrap.hidden=!register;if(ageConsent)ageConsent.checked=false;status.textContent='';};
  form.onsubmit=async event=>{
    event.preventDefault();
    if(register&&ageConsent&&!ageConsent.checked){status.textContent='Please confirm you are 13+ or have parent/guardian permission.';ageConsent.focus();return;}
    submit.disabled=true;toggle.disabled=true;status.textContent='';
    try{await onAuthenticate(form.elements.username.value,form.elements.password.value,register);form.reset();}
    catch(error){status.textContent=error.message;}
    finally{submit.disabled=false;toggle.disabled=false;}
  };
  document.querySelector('#entry-show-password').onclick=()=>{const input=form.elements.password;input.type=input.type==='password'?'text':'password';document.querySelector('#entry-show-password').textContent=input.type==='password'?'Show':'Hide';};
}
