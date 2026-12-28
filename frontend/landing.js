let viewChanging=false;
function switchView(showLanding){
  if(viewChanging)return;
  const update=()=>{
    document.body.classList.toggle('landing-open',showLanding);
    window.scrollTo({top:0,behavior:'instant'});
    requestScrollEffects();
  };
  const finish=()=>{
    viewChanging=false;
    if(!showLanding&&document.body.classList.contains('signed-out'))document.querySelector('#entry-form input')?.focus();
  };
  if(document.startViewTransition&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
    viewChanging=true;
    document.startViewTransition(update).finished.then(finish,finish);
  }else{update();finish();}
}
document.querySelectorAll('[data-enter]').forEach(button=>button.addEventListener('click',()=>switchView(false)));
document.querySelector('#back-to-home').addEventListener('click',()=>switchView(true));
const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{
  if(entry.isIntersecting){entry.target.classList.add('revealed');observer.unobserve(entry.target);}
}),{threshold:.1,rootMargin:'0px 0px -35px 0px'});
document.querySelectorAll('.landing-section-title,.landing-features article,.landing-steps>div:first-child,.landing-steps li,.landing-about .about-heading,.about-grid article,.landing-trust,.showcase-copy,.showcase-visual,.faq-intro,.faq-list details,.landing-final').forEach(el=>{
  el.classList.add('reveal-ready');observer.observe(el);
});

const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
let scrollFrame=0;
function updateScrollEffects(){
  scrollFrame=0;
  if(!document.body.classList.contains('landing-open'))return;
  const maxScroll=Math.max(1,document.documentElement.scrollHeight-innerHeight);
  document.documentElement.style.setProperty('--scroll-progress',`${Math.min(100,Math.max(0,scrollY/maxScroll*100))}%`);
  if(reducedMotion.matches)return;
  const visual=document.querySelector('.landing-visual');
  if(visual){
    const rect=visual.getBoundingClientRect();
    const offset=Math.max(-22,Math.min(22,(innerHeight/2-(rect.top+rect.height/2))*.075));
    visual.style.setProperty('--scroll-shift',`${offset}px`);
  }
}
function requestScrollEffects(){if(!scrollFrame)scrollFrame=requestAnimationFrame(updateScrollEffects);}
addEventListener('scroll',requestScrollEffects,{passive:true});
addEventListener('resize',requestScrollEffects,{passive:true});
reducedMotion.addEventListener?.('change',requestScrollEffects);
requestScrollEffects();
