/* Read-only API diagnostics; microphone/camera capture requires explicit opt-in. */
globalThis.exradrectPrivacyProbe=async function(options={}){
  const result={scope:typeof document==='undefined'?'worker':'window'};
  async function digest(array){
    const hash=await crypto.subtle.digest('SHA-256',array.buffer);
    return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
  }
  async function audio(silent=false){
    const context=new OfflineAudioContext(1,8192,44100);
    if(!silent){const oscillator=context.createOscillator(),compressor=context.createDynamicsCompressor();
      oscillator.type='triangle';oscillator.frequency.value=1000;oscillator.connect(compressor);compressor.connect(context.destination);oscillator.start(0);}
    let completed;
    context.addEventListener('complete',event=>{completed=event.renderedBuffer},{once:true});
    const buffer=await context.startRendering(),first=buffer.getChannelData(0),copy=new Float32Array(first.length);
    buffer.copyFromChannel(copy,0);const firstHash=await digest(first),repeat=await digest(buffer.getChannelData(0));
    const plain=context.createBuffer(1,8,44100);plain.getChannelData(0).fill(.125);
    return {hash:firstHash,copyHash:await digest(copy),repeatHash:repeat,finite:Array.from(first).every(Number.isFinite),
      nonzero:Array.from(first).filter(v=>v!==0).length,sampleRate:buffer.sampleRate,length:buffer.length,
      eventSameBuffer:completed===buffer,userBufferUnchanged:plain.getChannelData(0).every(v=>v===.125)};
  }
  if(typeof OfflineAudioContext!=='undefined'){
    try{result.audio={first:await audio(),second:await audio(),silence:await audio(true)}}catch(error){result.audio={error:String(error)}}
  }
  if(typeof speechSynthesis!=='undefined'){
    const voices=()=>speechSynthesis.getVoices().map(v=>({name:v.name,uri:v.voiceURI,lang:v.lang,local:v.localService,default:v.default}));
    result.voices=voices();
    if(!result.voices.length)await new Promise(resolve=>{
      const changed=()=>{result.voices=voices();if(result.voices.length){clearTimeout(timer);speechSynthesis.removeEventListener('voiceschanged',changed);resolve()}};
      const timer=setTimeout(()=>{speechSynthesis.removeEventListener('voiceschanged',changed);result.voices=voices();resolve()},2000);
      speechSynthesis.addEventListener('voiceschanged',changed);changed();
    });
  }
  if(typeof FontFace!=='undefined'){
    result.fonts={};
    for(const family of ['Arial','Times New Roman','Segoe UI','Consolas','Wingdings','Ink Free','Exradrect nonexistent font']){
      try{await new FontFace('ExradrectProbe','local("'+family+'")').load();result.fonts[family]=true}
      catch{result.fonts[family]=false}
    }
  }
  if(navigator.mediaDevices){
    try{
      let stream;
      if(options.captureSynthetic){
        stream=await navigator.mediaDevices.getUserMedia({video:true,audio:true});
        try{result.capture=stream.getTracks().map(track=>({kind:track.kind,label:track.label,settings:track.getSettings(),state:track.readyState}))}
        finally{stream.getTracks().forEach(track=>track.stop())}
      }
      result.devices=(await navigator.mediaDevices.enumerateDevices()).map(device=>device.toJSON());
    }catch(error){result.mediaError=String(error)}
  }
  return result;
};
