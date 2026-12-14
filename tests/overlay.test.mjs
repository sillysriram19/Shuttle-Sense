import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

// Exercise the actual canvas renderer without starting the DOM application.
const source=readFileSync(new URL('../frontend/app.js',import.meta.url),'utf8');
const context=vm.createContext({});
vm.runInContext(source.slice(source.indexOf('function catmullRom('),source.indexOf('async function runLiveAutoCourt('))+
  source.slice(source.indexOf('const STICK_BONES='),source.indexOf("let uploadStickMode=")),context);

test('detail overlay draws knee, elbow, speed and trail; clean mode hides labels',()=>{
  const labels=[],paths=[];
  const ctx=new Proxy({measureText:t=>({width:t.length*7}),fillText:t=>labels.push(t),quadraticCurveTo:(...p)=>paths.push(p)},
    {get:(o,k)=>k in o?o[k]:()=>{}});
  const kp={'0':[.5,.2,1],'11':[.4,.3,1],'12':[.6,.3,1],'13':[.35,.4,1],'25':[.45,.7,1],'27':[.4,.9,1]};
  const options={kp,trail:[[.3,.9],[.35,.9],[.4,.9]],kneeDeg:95,elbowDeg:75,speedKmh:6.2};
  context.drawTrackedOverlay(ctx,640,360,options);
  assert.ok(labels.includes('Knee 95°'));
  assert.ok(labels.includes('Elbow 75°'));
  assert.ok(labels.includes('6.2 km/h'));
  assert.ok(paths.length>0,'trail must draw a curve');
  labels.length=0;paths.length=0;
  context.drawTrackedOverlay(ctx,640,360,{...options,detail:false});
  assert.equal(labels.length,0);assert.equal(paths.length,0);
});

test('missing calibration explains unavailable speed instead of inventing a value',()=>{
  const labels=[];
  const ctx=new Proxy({measureText:()=>({width:100}),fillText:t=>labels.push(t)},{get:(o,k)=>k in o?o[k]:()=>{}});
  context.drawTrackedOverlay(ctx,640,360,{kp:{'0':[.5,.2,1]},trail:[]});
  assert.ok(labels.includes('Speed: mark 4 court corners'));
});

test('trail survives one occluded ankle and recorded tracks retain elbow angles',()=>{
  assert.deepEqual(Array.from(context.visibleTrailFoot({'27':[.4,.8,.9],'28':[.6,.8,.05]})),[.4,.8]);
  const kp={'27':[.4,.8,.9]};
  const result=context.interpolateTrackAtTime([{t:0,kp,knee:100,elbow:60},{t:.2,kp,knee:120,elbow:80}],.1);
  assert.equal(result.kneeDeg,110);assert.equal(result.elbowDeg,70);assert.equal(result.trail.length,1);
});

test('speed measures known motion and rejects gaps, duplicate timestamps, and seeks',()=>{
  const samples=[];
  let speed=null;
  for(let i=0;i<=10;i++)speed=context.updateArcSpeedKmh(samples,i*.1,[i*.1,0],speed);
  assert.ok(Math.abs(speed-3.6)<.01);
  const length=samples.length;
  assert.equal(context.updateArcSpeedKmh(samples,1,[1,0],speed),speed);
  assert.equal(samples.length,length);
  assert.equal(context.updateArcSpeedKmh(samples,2,[1,0],speed),null);
  assert.equal(samples.length,1);
  assert.equal(context.updateArcSpeedKmh(samples,.1,[1,0],speed),null);
});

test('stationary foot jitter does not accumulate into running speed',()=>{
  const samples=[];
  let speed=null;
  for(let i=0;i<=20;i++)speed=context.updateArcSpeedKmh(samples,i*.1,[1+(i%2?.02:-.02),2],speed);
  assert.equal(speed,0);
});

test('recorded trail breaks on tracking gaps and uncertain joints are hidden',()=>{
  const kp={'27':[.4,.8,.9]};
  const result=context.interpolateTrackAtTime([{t:0,kp},{t:1,kp}],1);
  assert.equal(result.trail.length,1);
  assert.equal(context.visibleTrailFoot({'27':[.4,.8,.2]}),null);
});
