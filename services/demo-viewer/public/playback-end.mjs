// Watch engine state transitions, not a timer: pausing/seeking is not completion.
export class PlaybackEndTracker {
  reset() { this.lastPlaying=null; this.inactivePolls=0; this.ended=false; this.armed=false; }
  constructor() { this.reset(); }
  signal(text) {
    const plain=String(text).replace(/\x1b\[[0-9;]*m/g,'').replace(/\^[0-9]/g,'').trim();
    // PlayDemo disconnects the previous file BEFORE "checking workshops".
    // Ignore that initial disconnect, but catch EOF even before the first poll.
    if(plain==='checking workshops') {this.armed=true;return null;}
    if(plain!=='disconnect' || this.ended || !this.armed) return null;
    return this.finish();
  }
  finish() {
    this.ended=true;
    const {time=0,start=0,end=0}=this.lastPlaying || {};
    const duration=Math.max(0,end-start);
    return {completed:duration>0 && time>=start && end-time<=5000,duration};
  }
  observe(state) {
    if (this.ended) return null;
    if (state.active) {
      this.lastPlaying={...state}; this.inactivePolls=0; this.armed=true; return null;
    }
    // A short loading/seek transition can be inactive for one poll.
    if (!this.lastPlaying || ++this.inactivePolls < 2) return null;
    return this.finish();
  }
}
