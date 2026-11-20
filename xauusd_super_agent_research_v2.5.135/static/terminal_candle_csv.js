/* CSV for the chart studio; text protection is defense in depth, not a spreadsheet guarantee. */
(function(root,factory){if(typeof module==='object'&&module.exports)module.exports=factory();else root.XauTerminalCandleCSV=factory()})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 function textCell(value){
  // Spreadsheet programs differ. Prefix common formula-like text and leading controls.
  let text=value;
  if(/^[\t\r\n]/.test(text)||/^[\u0000-\u0020\u007f\u00a0]*[=+\-@]/u.test(text))text="'"+text;
  return '"'+text.replace(/"/g,'""')+'"';
 }
 function serialize(rows){
  if(!Array.isArray(rows)||rows.length===0||rows.length>500)throw new Error('No valid candle series is available for export.');
  const lines=['time,open,high,low,close,volume'];
  for(const x of rows){
   if(!x||typeof x.t!=='string'||!x.t.length||x.t.length>128||/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/.test(x.t)||!['o','h','l','c','v'].every(k=>typeof x[k]==='number'&&Number.isFinite(x[k]))||Math.min(x.o,x.h,x.l,x.c)<=0||x.v<0||x.h<Math.max(x.o,x.c)||x.l>Math.min(x.o,x.c))throw new Error('A candle has invalid or unsupported values. No CSV was produced.');
   lines.push([textCell(x.t),x.o,x.h,x.l,x.c,x.v].join(','));
  }
  return lines.join('\r\n')+'\r\n';
 }
 return {serialize};
});
