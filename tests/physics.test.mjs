import test from 'node:test';
import assert from 'node:assert/strict';
import {jumpHeight,kineticEnergy,movement} from '../frontend/physics.js';
test('flight-time estimate respects SI units',()=>{assert.equal(jumpHeight(1),1.22625);assert.throws(()=>jumpHeight(0));assert.throws(()=>jumpHeight(NaN));});
test('shuttle mass converted from grams to kilograms',()=>{assert.equal(kineticEnergy(5,50),6.25);assert.throws(()=>kineticEnergy(-1,50));});
test('movement uses actual irregular timestamps',()=>{const result=movement([{t:0,x:0,y:0},{t:.5,x:3,y:4},{t:2.5,x:3,y:6}]);assert.equal(result.distance,7);assert.deepEqual(result.speeds,[10,1]);assert.throws(()=>movement([{t:1,x:0,y:0},{t:1,x:1,y:1}]));});
