// The D-pad and the face buttons of a handheld drawn in the page. A finger on them, or between them, is playing:
// the page never scrolls or zooms from there. A button answers as it goes down, and a finger can slide from one
// direction of the D-pad to the next.
//   cluster: .dpad or .faces. press(name, down): tells the screen. repeats(name): does it again while held?
function birdPad(cluster, press, repeats) {
  "use strict";
  const slides = cluster.classList.contains("dpad"), fingers = new Map();
  // Safari scrolls in spite of touch-action unless the touch itself is refused.
  ["touchstart", "touchmove"].forEach(n => cluster.addEventListener(n, e => e.preventDefault(), { passive: false }));
  // The direction a finger points from the middle of the D-pad. Right in the middle points nowhere.
  function toward(e) {
    const r = cluster.getBoundingClientRect(), x = e.clientX - r.left - r.width / 2, y = e.clientY - r.top - r.height / 2;
    if (Math.max(Math.abs(x), Math.abs(y)) < r.width * .12) return null;
    return cluster.querySelector('[data-key="' + (Math.abs(x) > Math.abs(y) ? x < 0 ? "left" : "right" : y < 0 ? "up" : "down") + '"]');
  }
  function down(f, b) {
    f.b = b;
    f.since = performance.now();
    b.classList.add("down");
    press(b.dataset.key, true);
    if (!repeats(b.dataset.key)) return;
    const again = () => { press(b.dataset.key, true); f.timer = setTimeout(again, 110); };
    f.timer = setTimeout(again, 380);
  }
  function up(f) {
    clearTimeout(f.timer);
    if (f.b) { f.b.classList.remove("down"); press(f.b.dataset.key, false); f.b = null; }
  }
  cluster.addEventListener("pointerdown", e => {
    const b = e.target.closest("[data-key]") || slides && toward(e);
    if (e.button || !b && !slides) return;
    // A tap that is still being held for the screen ends now.
    fingers.forEach((f, id) => { if (f.over) { up(f); fingers.delete(id); } });
    const f = { b: null, timer: 0, since: 0, over: false };
    fingers.set(e.pointerId, f);
    try { cluster.setPointerCapture(e.pointerId); } catch (x) { /* it left already */ }
    if (b) down(f, b);
  });
  if (slides) cluster.addEventListener("pointermove", e => {
    const f = fingers.get(e.pointerId), b = f && !f.over && toward(e);
    if (!b || b === f.b) return;
    up(f);
    down(f, b);
  });
  function end(e) {
    const f = fingers.get(e.pointerId);
    if (!f || f.over) return;
    f.over = true;
    clearTimeout(f.timer);
    // Shorter than a look can see: it is held a moment more.
    const left = 60 - (performance.now() - f.since), done = () => { up(f); if (fingers.get(e.pointerId) === f) fingers.delete(e.pointerId); };
    if (left > 0) f.timer = setTimeout(done, left); else done();
  }
  ["pointerup", "pointercancel", "lostpointercapture"].forEach(n => cluster.addEventListener(n, end));
}
