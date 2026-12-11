document.querySelectorAll('[data-enter]').forEach(button=>button.addEventListener('click',()=>{
  document.body.classList.remove('landing-open');
  window.scrollTo({top:0,behavior:'instant'});
  if(document.body.classList.contains('signed-out'))document.querySelector('#entry-form input')?.focus();
}));
document.querySelector('#back-to-home').addEventListener('click',()=>{
  document.body.classList.add('landing-open');
  window.scrollTo({top:0,behavior:'instant'});
});
const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{
  if(entry.isIntersecting){entry.target.classList.add('revealed');observer.unobserve(entry.target);}
}),{threshold:.12});
document.querySelectorAll('.landing-features article,.landing-steps li,.landing-final').forEach(el=>{
  el.classList.add('reveal-ready');observer.observe(el);
});
