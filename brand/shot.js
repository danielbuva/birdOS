const {chromium}=require('playwright');const fs=require('fs'),path=require('path');
(async()=>{const b=await chromium.launch();const p=await b.newPage();
for(const f of process.argv.slice(2)){const s=fs.readFileSync(f,'utf8');const m=s.match(/width="(\d+)" height="(\d+)"/);
await p.setViewportSize({width:+m[1],height:+m[2]});
await p.setContent('<style>html,body{margin:0}svg{display:block}</style>'+s);await p.evaluate(()=>document.fonts.ready);
await p.screenshot({path:f.replace(/\.svg$/,'.png'),omitBackground:true});}
await b.close()})();
