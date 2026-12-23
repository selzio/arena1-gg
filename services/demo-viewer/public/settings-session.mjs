// Both explicit Apply and closing the panel commit the same draft exactly once.
export function createSettingsSession({begin, commit, show}) {
  let opened=false;
  return {
    open() {if(opened) return;begin();opened=true;show(true);},
    dismiss() {opened=false;show(false);},
    close() {
      if(!opened) return true;
      if(commit() === false) return false;
      opened=false;show(false);return true;
    }
  };
}
