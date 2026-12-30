// Dessins de Noël (guirlande, pommes de pin, baies, boules), partagés par la carte et la vidéo de fêtes. `g` est la toile en cours, « ECH » sa finesse.
let g,ECH=2;
let graine=7;const A=()=>{graine=(graine*16807)%2147483647;return graine/2147483647},E=(a,b)=>a+A()*(b-a);
const or=(x0,y0,x1,y1)=>{const q=g.createLinearGradient(x0,y0,x1,y1);[['#8a5a12',0],['#e3bf6c',.25],['#a8741f',.5],['#efd18a',.75],['#8a5a12',1]].forEach(([c,s])=>q.addColorStop(s,c));return q};
// aiguilles
const VERTS=['#12301f','#1a4029','#235236','#2f6a45','#437f57','#5f9870'];
function aiguille(x,a,X,Y,l,c,e){x.strokeStyle=c;x.lineWidth=e;x.lineCap='round';x.beginPath();x.moveTo(X,Y);const b=a+E(-.16,.16);x.quadraticCurveTo(X+Math.cos(a)*l*.5,Y+Math.sin(a)*l*.5,X+Math.cos(b)*l,Y+Math.sin(b)*l);x.stroke()}
function rameau(x,X,Y,a,L,k){ // une pousse, garnie d'aiguilles : les sombres dessous, les claires dessus
  const pts=[],courbe=E(-.012,.012);let px=X,py=Y,b=a;const n=Math.round(L/2.2);for(let i=0;i<=n;i++){pts.push([px,py,b]);px+=Math.cos(b)*2.2;py+=Math.sin(b)*2.2;b+=courbe*.6+.0025*Math.cos(b)}
  for(let c=0;c<3;c++){pts.forEach(([u,v,w],i)=>{const t=i/n,l=k*(t<.12?.55+t*4:1.05-.5*t*t)*E(.8,1.12);
      for(const s of[-1,1])for(let r=0;r<(c<2?2:1);r++)aiguille(x,w+s*(E(.5,.95)-(c==2?.25:0)-.3*t),u+E(-1,1),v+E(-1,1),l*(c==2?.72:1),VERTS[Math.min(5,c*2+Math.floor(E(0,2)))],c==2?1.15:1.55)});
    if(c==1){x.strokeStyle='#5a3d22';x.lineWidth=k*.1;x.beginPath();pts.forEach(([u,v],i)=>i?x.lineTo(u,v):x.moveTo(u,v));x.stroke()}}
  return pts}
function branche(x,X,Y,a,L,k){const t=rameau(x,X,Y,a,L,k),n=t.length;for(let i=Math.round(n*.1);i<n*.82;i+=Math.round(n*.085)){const[u,v,w]=t[i],s=(i/Math.round(n*.085))%2<1?1:-1;rameau(x,u,v,w+s*E(.5,.8),L*(1-i/n)*.62+18,k*.86)}}
function baie(x,X,Y,r){const q=x.createRadialGradient(X-r*.35,Y-r*.4,r*.1,X,Y,r);q.addColorStop(0,'#ff9d86');q.addColorStop(.3,'#d23a2b');q.addColorStop(.8,'#8d1614');q.addColorStop(1,'#5b0a0c');x.fillStyle=q;x.beginPath();x.arc(X,Y,r,0,7);x.fill();x.fillStyle='rgba(255,255,255,.8)';x.beginPath();x.ellipse(X-r*.35,Y-r*.42,r*.2,r*.13,-.6,0,7);x.fill()}
function pomme(x,X,Y,r,a){x.save();x.translate(X,Y);x.rotate(a); // écailles en quinconce, du haut vers le bas, ouvertes sur les bords
 x.fillStyle='#2c1809';x.beginPath();x.ellipse(0,0,r*.6,r*.98,0,0,7);x.fill();
 const n=8;for(let j=n-1;j>=0;j--){const v=(j+.5)/n,y=(v-.52)*r*2,l=r*.74*Math.sin(Math.PI*(.12+.8*v))**.8;const m=j%2?4:5;for(let o=0;o<m;o++){const i=[0,m-1,1,m-2,2][o];const f=(i-(m-1)/2)/((m-1)/2)*(j%2?.74:1),u=f*l,w=r*.3*(1-.25*Math.abs(f))*(.72+.4*Math.sin(Math.PI*v)),d=f*.75;
  x.save();x.translate(u,y);x.rotate(-d);const q=x.createLinearGradient(0,-w,0,w);q.addColorStop(0,'#3a210f');q.addColorStop(.5,'#74492a');q.addColorStop(.85,'#a97545');q.addColorStop(1,'#e2bd8a');x.shadowColor='rgba(20,8,0,.65)';x.shadowBlur=6;x.shadowOffsetY=3;x.fillStyle=q;x.beginPath();x.moveTo(-w*.42,-w);x.bezierCurveTo(-w*1.05,-w*.1,-w*.8,w*.62,0,w*.95);x.bezierCurveTo(w*.8,w*.62,w*1.05,-w*.1,w*.42,-w);x.closePath();x.fill();
  x.shadowColor='transparent';x.strokeStyle='rgba(246,222,180,.75)';x.lineWidth=1.1;x.beginPath();x.moveTo(-w*.62,w*.42);x.quadraticCurveTo(-w*.35,w*.82,0,w*.93);x.quadraticCurveTo(w*.35,w*.82,w*.62,w*.42);x.stroke();x.strokeStyle='rgba(40,20,6,.4)';x.beginPath();x.moveTo(0,-w*.5);x.lineTo(0,w*.75);x.stroke();x.restore()}}x.restore()}
const poser=(k,dx,dy,f,o)=>{g.save();g.shadowColor=`rgba(58,40,14,${o})`;g.shadowBlur=f*ECH;g.shadowOffsetX=dx*ECH;g.shadowOffsetY=dy*ECH;g.drawImage(k,0,0,k.width/ECH,k.height/ECH);g.restore()};
function boule(X,Y,r,h,c){g.strokeStyle=or(X-1,h,X+1,Y);g.lineWidth=1.6;g.beginPath();g.moveTo(X,h);g.lineTo(X,Y-r-24);g.stroke();
 g.save();g.filter='blur(16px)';g.fillStyle='rgba(58,40,14,.34)';g.beginPath();g.ellipse(X+14,Y+24,r*.98,r*.98,0,0,7);g.fill();g.restore();
 let q=g.createRadialGradient(X-r*.34,Y-r*.4,r*.05,X,Y,r*1.02);c.forEach(([s,v])=>q.addColorStop(s,v));g.fillStyle=q;g.beginPath();g.arc(X,Y,r,0,7);g.fill();
 g.save();g.beginPath();g.arc(X,Y,r,0,7);g.clip();
 q=g.createRadialGradient(X+r*.35,Y+r*.62,0,X+r*.35,Y+r*.62,r*.75);q.addColorStop(0,'rgba(255,226,170,.42)');q.addColorStop(1,'rgba(255,226,170,0)');g.fillStyle=q;g.fillRect(X-r,Y-r,2*r,2*r);
 q=g.createRadialGradient(X,Y,r*.86,X,Y,r);q.addColorStop(0,'rgba(255,255,255,0)');q.addColorStop(.8,'rgba(255,240,210,.22)');q.addColorStop(1,'rgba(255,240,210,.05)');g.fillStyle=q;g.fillRect(X-r,Y-r,2*r,2*r);
 g.filter='blur(5px)';g.fillStyle='rgba(255,255,255,.72)';g.beginPath();g.ellipse(X-r*.46,Y-r*.6,r*.27,r*.12,-.65,0,7);g.fill();g.filter='blur(2px)';g.fillStyle='rgba(255,255,255,.9)';g.beginPath();g.ellipse(X-r*.52,Y-r*.6,r*.1,r*.045,-.65,0,7);g.fill();g.restore();
 // coiffe
 const m=g.createLinearGradient(X-17,0,X+17,0);[['#7a4d0e',0],['#f3d998',.3],['#b5802a',.55],['#ffe9b4',.72],['#7a4d0e',1]].forEach(([v,s])=>m.addColorStop(s,v));g.fillStyle=m;g.beginPath();g.roundRect(X-17,Y-r-15,34,20,3);g.fill();g.strokeStyle='rgba(90,55,8,.45)';g.lineWidth=1;for(let i=-12;i<=12;i+=4){g.beginPath();g.moveTo(X+i,Y-r-13);g.lineTo(X+i,Y-r+4);g.stroke()}
 g.strokeStyle='#b5802a';g.lineWidth=2.6;g.beginPath();g.arc(X,Y-r-21,7,0,7);g.stroke()}
