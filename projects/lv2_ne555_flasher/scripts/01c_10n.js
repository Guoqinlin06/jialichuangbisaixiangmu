const r = await eda.lib_Device.search('10nF/0603 50V');
const r2 = await eda.lib_Device.search('10NF 0603');
function fmt(x){return (x||[]).slice(0,5).map(v=>({name:v.name,c:v.supplierId,fp:v.footprintName}));}
return {a:fmt(r),b:fmt(r2)};
