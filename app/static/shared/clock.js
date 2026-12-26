// The time in ms as the server's clock says it, by this page's own, which never jumps.
export const epochNow=()=>performance.timeOrigin+performance.now();
