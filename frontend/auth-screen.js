export function showAuthScreen({connection,onAuthenticate,onRetry}){
  const form=document.querySelector('#entry-form');
  const status=document.querySelector('#entry-status');
  const submit=document.querySelector('#entry-submit');
  document.body.classList.add('signed-out');
  document.querySelector('#entry-loading').hidden=!connection.checking;
  form.hidden=connection.checking;
  status.textContent=connection.error||'';
  let register=false;
  const toggle=document.querySelector('#entry-toggle');
  toggle.onclick=()=>{register=!register;document.querySelector('#entry-title').textContent=register?'Start your next chapter.':'Welcome back.';submit.textContent=register?'Create account':'Sign in';toggle.textContent=register?'Already have an account? Sign in':'New to Shuttle Sense? Create an account';form.elements.password.autocomplete=register?'new-password':'current-password';form.elements.password.minLength=register?10:1;status.textContent=register?'Choose a password with at least 10 characters.':'';};
  form.onsubmit=async event=>{
    event.preventDefault();submit.disabled=true;toggle.disabled=true;status.textContent=register?'Creating your account…':'Signing in…';
    try{await onAuthenticate(form.elements.username.value,form.elements.password.value,register);form.reset();}
    catch(error){status.textContent=error.message;}
    finally{submit.disabled=false;toggle.disabled=false;}
  };
  document.querySelector('#entry-show-password').onclick=()=>{const input=form.elements.password;input.type=input.type==='password'?'text':'password';document.querySelector('#entry-show-password').textContent=input.type==='password'?'Show':'Hide';};
  document.querySelector('#entry-retry').onclick=onRetry;
}
