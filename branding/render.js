const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1024,height:1024}});
for(const [f,o] of [['logo','logo_1x1.png'],['logo_square','logo_avatar_1x1.png'],['logo_dark','logo_dark_1x1.png']]){
await p.setContent('<body style="margin:0">'+fs.readFileSync(f+'.svg','utf8')+'</body>');
await p.screenshot({path:o,omitBackground:true});}await b.close()})()
