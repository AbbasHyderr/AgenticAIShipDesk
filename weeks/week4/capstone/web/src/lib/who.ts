const KEY = "desk-who";

/** The person using this browser; remembered so they type it once. */
export function getWho(): string {
  try {
    return localStorage.getItem(KEY) || "";
  } catch {
    return "";
  }
}

export function setWho(name: string) {
  try {
    localStorage.setItem(KEY, name);
  } catch {
    /* private mode: the name just won't be remembered */
  }
}
