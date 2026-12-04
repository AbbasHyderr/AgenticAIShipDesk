const PREF = "desk.live";

/** Does the person want the live model? Default yes (used only when the API has a key). */
export function wantsLive(): boolean {
  try {
    return localStorage.getItem(PREF) !== "0";
  } catch {
    return true;
  }
}

/** Remember the choice and publish the effective value the run buttons read. */
export function setLiveMode(want: boolean, ready: boolean) {
  try {
    localStorage.setItem(PREF, want ? "1" : "0");
    sessionStorage.setItem("preferLive", want && ready ? "1" : "0");
  } catch {
    /* ignore */
  }
  window.dispatchEvent(new Event("desk-mode"));
}

export function syncLiveMode(ready: boolean) {
  try {
    sessionStorage.setItem("preferLive", wantsLive() && ready ? "1" : "0");
  } catch {
    /* ignore */
  }
}
