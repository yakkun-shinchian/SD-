// Node 22+, sharp, @napi-rs/canvas, ffmpeg. Use matching 9:16 stills.
const {createCanvas,loadImage}=require("@napi-rs/canvas");
const fs=require('node:fs'),{spawn}=require('node:child_process'),{once}=require('node:events');
const {frame,fps,seconds,rings}=require('./YakubonMotion.jsx');
const [orig,plate,out,mode='123']=process.argv.slice(2);
async function main(){
 if(!out || fs.existsSync(out)|| !/^(123|1|2|3)$/.test(mode))throw Error('preview.cjs original.png clean.png NEW.mp4 [123|1|2|3]');
 const bg=await Promise.all([orig,plate].map(f=>require("sharp")(fs.readFileSync(f)).png().toBuffer().then(b=>loadImage(b))));
 if(bg.some(i=>Math.abs(i.width/i.height-9/16)>.005))throw Error("9:16 only");
 const canvas=createCanvas(1080,1920), c=canvas.getContext("2d");
 let encoder;
 try{
 function draw({level,data}){
 const [x,y,s]=data.shift();
 c.setTransform(1,0,0,1,0,0);c.globalAlpha=1;c.fillStyle='black';c.fillRect(0,0,1080,1920);
 c.drawImage(bg[level===1?0:1],x-540*s,y-960*s,1080*s,1920*s);
 data.sort((a,b)=>a[6]-b[6]);
 for(const [x,y,sx,sy,a,alpha] of data){
 c.save();c.translate(x,y);c.rotate(a*Math.PI/180);c.scale(sx,sy);c.globalAlpha=alpha;
 const grad=c.createRadialGradient(0,0,0,0,0,25);
 for(const [p,i] of [[0,6],[.41,5],[.67,4],[.84,3],[.94,1],[1,0]])grad.addColorStop(p,'rgb('+rings[i][3].map(v=>Math.round(255*v)).join(',')+')');
 c.fillStyle=grad;c.beginPath();c.arc(0,0,25,0,2*Math.PI);c.fill();
 for(const [r,w,color] of [[21,3.6,'#ff8467'],[21,1.7,'#ffe5bb'],[11,1.8,'#ff4834']]){
 c.lineWidth=w;c.strokeStyle=color;c.beginPath();c.arc(0,0,r,r===11?.7:3.48,r===11?2.6:5.37);c.stroke();}
 c.restore();}
 return canvas.toBuffer('image/jpeg',96);
 };
 encoder=spawn('ffmpeg',['-loglevel','error','-n','-f','image2pipe','-framerate',String(fps),'-vcodec','mjpeg','-i','-','-c:v','libx264','-threads','4','-preset','veryfast','-crf','15','-vf','scale=in_range=full:out_range=tv,format=yuv420p','-color_range','tv','-pix_fmt','yuv420p','-movflags','+faststart',out],{stdio:['pipe','ignore','inherit']});
 const done=once(encoder,'close');
 for(const level of mode.split('').map(Number)){
 for(let f=0;f<fps*seconds;f++){
 const data=frame(level,f);
 if(!data.every(row=>row.every(Number.isFinite)))throw Error('invalid motion');
 const buf=draw({level,data});
 if(!encoder.stdin.write(buf))await once(encoder.stdin,'drain');
 }
 console.log('L'+level+' ok');
 }
 encoder.stdin.end(); if((await done)[0])throw Error('encode error');
 }finally{if(encoder&&encoder.exitCode===null)encoder.kill();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
