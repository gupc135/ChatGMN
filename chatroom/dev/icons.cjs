/* Rebuild the Windows icon from the vector source. Only needed when logo.svg changes. */
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require("playwright-core");
const web = path.join(__dirname, "../web");
const svg = fs.readFileSync(path.join(web,"logo.svg"),"utf8");
const sizes = [16,20,24,28,32,36,40,44,48,56,64,72,80,96,128,256];

(async()=>{
  const browser = await chromium.launch({channel:"msedge",headless:true});
  try {
    const page = await browser.newPage();
    const pngs = await page.evaluate(async ({svg,sizes})=>{
      const out=[];
      for (const size of sizes){
        const src=svg.replace('width="48" height="48"', 'width="'+size+'" height="'+size+'"');
        const img=new Image();
        img.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(src);
        await img.decode();
        const canvas=document.createElement("canvas");
        canvas.width=canvas.height=size;
        canvas.getContext("2d").drawImage(img,0,0);
        out.push(canvas.toDataURL().split(",")[1]);
      }
      return out;
    },{svg,sizes});
    const data=pngs.map(p=>Buffer.from(p,"base64"));
    const directory=Buffer.alloc(6+16*sizes.length);
    directory.writeUInt16LE(1,2);
    directory.writeUInt16LE(sizes.length,4);
    let offset=directory.length;
    sizes.forEach((n,i)=>{
      const pos=6+i*16;
      directory[pos]=directory[pos+1]=n%256;
      directory.writeUInt16LE(1,pos+4);
      directory.writeUInt16LE(32,pos+6);
      directory.writeUInt32LE(data[i].length,pos+8);
      directory.writeUInt32LE(offset,pos+12);
      offset+=data[i].length;
    });
    fs.writeFileSync(path.join(web,"heyi.ico"),Buffer.concat([directory,...data]));
    console.log("heyi.ico",sizes,offset,"bytes");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
