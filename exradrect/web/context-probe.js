/* Local consistency audit; no media/location permissions or external endpoints. */
globalThis.exradrectContextSample=async function(){
  const r={ua:navigator.userAgent,platform:navigator.platform,languages:[...navigator.languages],
    cpu:navigator.hardwareConcurrency,memory:navigator.deviceMemory??null,
    timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,secureContext:isSecureContext};
  try{r.clientHints=navigator.userAgentData?await navigator.userAgentData.getHighEntropyValues(['architecture','bitness','platformVersion','fullVersionList']):null}catch(e){r.clientHintsError=String(e)}
  if(typeof screen!=='undefined')r.screen={width:screen.width,height:screen.height,scale:devicePixelRatio};
  try{const c=typeof document==='undefined'?new OffscreenCanvas(8,8):document.createElement('canvas');const gl=c.getContext('webgl');const e=gl?.getExtension('WEBGL_debug_renderer_info');r.webgl=e?{vendor:gl.getParameter(e.UNMASKED_VENDOR_WEBGL),renderer:gl.getParameter(e.UNMASKED_RENDERER_WEBGL)}:null}catch(e){r.webglError=String(e)}
  try{r.headers=await(await fetch('/headers',{cache:'no-store',signal:AbortSignal.timeout(8000)})).json()}catch(e){r.headersError=String(e)}
  return r;
};
globalThis.exradrectCollectContexts=async function(crossOrigin){
  const report={contexts:{},errors:{}};
  async function collect(name,action){try{report.contexts[name]=await action()}catch(e){report.errors[name]=String(e)}}
  function portResult(port,start){return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{port.close();reject(Error('message timeout'))},15000);
    port.onmessage=e=>{clearTimeout(timer);port.close();e.data.error?reject(Error(e.data.error)):resolve(e.data)};
    port.onmessageerror=()=>{clearTimeout(timer);port.close();reject(Error('invalid worker message'))};start();
  })}
  await collect('page',()=>exradrectContextSample());
  await collect('dedicated_worker',()=>new Promise((resolve,reject)=>{
    const worker=new Worker('/dedicated.js');const timer=setTimeout(()=>{worker.terminate();reject(Error('dedicated worker timeout'))},15000);
    worker.onmessage=e=>{clearTimeout(timer);worker.terminate();e.data.error?reject(Error(e.data.error)):resolve(e.data)};
    worker.onerror=e=>{clearTimeout(timer);worker.terminate();reject(Error(e.message))};
  }));
  await collect('shared_worker',async()=>{
    const worker=new SharedWorker('/shared.js','exradrect-context-audit');
    return await portResult(worker.port,()=>worker.port.start());
  });
  await collect('service_worker',async()=>{
    const registration=await navigator.serviceWorker.register('/service.js',{scope:'/'});
    try{
      const worker=registration.installing||registration.waiting||registration.active;
      if(!worker)throw Error('no service worker');
      if(worker.state!=='activated')await new Promise((resolve,reject)=>{
        const timer=setTimeout(()=>{worker.removeEventListener('statechange',changed);reject(Error('activation timeout'))},15000);
        function changed(){if(worker.state==='activated'){clearTimeout(timer);worker.removeEventListener('statechange',changed);resolve()}else if(worker.state==='redundant'){clearTimeout(timer);worker.removeEventListener('statechange',changed);reject(Error('service worker redundant'))}}
        worker.addEventListener('statechange',changed);changed();
      });
      const channel=new MessageChannel();return await portResult(channel.port1,()=>worker.postMessage('sample',[channel.port2]));
    }finally{await registration.unregister()}
  });
  function frameResult(origin){return new Promise((resolve,reject)=>{
    const frame=document.createElement('iframe'),token=crypto.randomUUID();
    const cleanup=()=>{clearTimeout(timer);removeEventListener('message',message);frame.remove()};
    const timer=setTimeout(()=>{cleanup();reject(Error('iframe timeout'))},15000);
    function message(e){if(e.source!==frame.contentWindow||e.origin!==origin||e.data?.token!==token)return;cleanup();e.data.error?reject(Error(e.data.error)):resolve(e.data.sample)}
    frame.allow='ch-ua-platform-version *; ch-ua-arch *; ch-ua-bitness *; ch-ua-full-version-list *; ch-device-memory *';
    addEventListener('message',message);frame.src=origin+'/frame?token='+encodeURIComponent(token);document.body.append(frame);
  })}
  await collect('same_origin_iframe',()=>frameResult(location.origin));
  await collect('cross_origin_iframe',()=>frameResult(crossOrigin));
  return report;
};
