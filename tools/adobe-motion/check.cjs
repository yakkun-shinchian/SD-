const assert=require('node:assert/strict');
const {fps,seconds,frame}=require('./YakubonMotion.jsx');
for(let l=1;l<=3;l++){
 let first=frame(l,0),prev=first;
 for(let f=1;f<=fps*seconds;f++){
  let cur=frame(l,f);
  assert.equal(cur.length,l===1?1:36);
  if(l===2)assert.deepEqual(cur[0],[540,960,1,1,0,1]);
  cur.forEach((v,i)=>{
   assert(v.every(Number.isFinite));
   assert(v[2]>0 && v[3]>0 && v[5]>=0 && v[5]<=1);
   if(i){
    const delta=(v[8]-prev[i][8]+1)%1;
    assert(delta>0 && delta<0.03);
    if(v[8]<prev[i][8])assert(Math.max(v[5],prev[i][5])<.3);
   }
   if(f===fps*seconds) v.forEach((value,k)=>assert(Math.abs(value-first[i][k])<1e-5));
  });
  prev=cur;
 }
 console.log('L'+l+' motion OK');
}
