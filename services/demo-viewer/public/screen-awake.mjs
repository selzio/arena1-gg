// A canvas is not a video element: request a screen lock while actually playing.
export function createScreenAwake({doc = document, host = navigator} = {}) {
  let playing=false, lease=null, pending=null;
  const wanted=()=>playing && doc.visibilityState!=='hidden';
  const release=()=>{const current=lease;lease=null;try{Promise.resolve(current?.release()).catch(()=>{});}catch{}};
  const request=()=>{
    if(!wanted() || lease || pending || !host.wakeLock?.request) return pending;
    try {
      pending=Promise.resolve(host.wakeLock.request('screen')).then(lock=>{
        if(!wanted()) {Promise.resolve(lock.release()).catch(()=>{});return;}
        lease=lock;lock.addEventListener?.('release',()=>{if(lease===lock)lease=null;});
      }).catch(()=>{}).finally(()=>{pending=null;});
    } catch {pending=null;}
    return pending;
  };
  doc.addEventListener?.('visibilitychange',()=>{if(wanted())request();else release();});
  return {
    update(value) {const changed=playing!==Boolean(value);playing=Boolean(value);if(!wanted())release();else if(changed)request();},
    retry:request,
    release(){playing=false;release();}
  };
}
