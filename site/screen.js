// The handheld's screen on the page. It shows one of three things and takes the same buttons for all of them:
//   the menu     menu.js draws it as the launcher does
//   a live look  the look's own program (live.js). It stands still while the screen is out of sight
//   a clip       a recording of the look, when it can't run here. A pauses it
// While a look is on its way ("wait") its picture shows.
var birdScreen = (function () {
  "use strict";
  const STILL = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // box: where the picture goes. menu: from birdMenu.make. look(id): { picture, clip }. onMode(mode, id) is told what shows.
  // onOpen(name): somebody opened something in a live look. name is "" for all but games and films.
  function make(box, menu, look, onMode, onOpen) {
    let turn = 0, id = "", mode = "menu", live = null, video = null, seen = true, stopped = STILL;
    const held = new Set();

    function clear() {
      if (live) { try { live.destroy(); } catch (e) { /* it is gone either way */ } }
      if (video) { video.pause(); video.removeAttribute("src"); video.load(); }
      live = video = null;
      held.clear();
    }
    function set(next, ...nodes) { mode = next; box.replaceChildren(...nodes); onMode(mode, id); }
    function clip(l, still) {
      video = document.createElement("video");
      Object.assign(video, { muted: true, loop: true, playsInline: true, poster: l.picture, src: l.clip });
      video.setAttribute("aria-hidden", "true");
      set("clip", still, video);
      stopped = STILL;
      if (!stopped && seen) play();
    }
    const play = () => { const p = video.play(); if (p) p.catch(() => {}); };

    function show(to) {
      const mine = ++turn;
      clear();
      id = to || "";
      const l = id && look(id);
      // A card's list can have a look this page knows nothing of. The original shows then.
      if (!l || !l.picture) { id = ""; set("menu", menu.canvas); menu.draw(); return; }
      const still = new Image();
      still.src = l.picture; still.alt = "";
      const can = window.birdLooks;
      if (!can || !can.has(id)) { clip(l, still); return; }
      const canvas = document.createElement("canvas");
      canvas.width = 720; canvas.height = 480;
      set("wait", still);
      const fail = () => { if (mine !== turn) return; clear(); clip(l, still); };
      can.load(id, canvas, { onfail: fail, onopen: ({ name }) => { if (mine === turn) onOpen(name); } }).then(run => {
        if (mine !== turn) { run.destroy(); return; }
        live = run;
        if (!seen) run.pause(true);
        set("live", canvas);
      }).catch(fail);
    }
    new IntersectionObserver(all => {
      seen = all[all.length - 1].isIntersecting;
      if (live) { if (!seen) letGo(); live.pause(!seen); }
      if (video && !stopped) { if (seen) play(); else video.pause(); }
    }).observe(box);
    // A key let go in another window is never heard of.
    const letGo = () => { held.forEach(name => live && live.button(name, false)); held.clear(); };
    window.addEventListener("blur", letGo);

    // Returns false when the button did nothing.
    function press(name, down) {
      if (mode === "live") { if (down) held.add(name); else held.delete(name); live.button(name, down); return true; }
      if (!down) return true;
      if (mode === "clip" && name === "a") { stopped = !video.paused; if (stopped) video.pause(); else play(); return true; }
      return mode === "menu" && menu.press(name);
    }
    // x and y are places in the 720 by 480 picture.
    function tap(x, y) {
      if (mode === "menu") return menu.tap(x, y);
      press("a", true);
      if (mode === "live") setTimeout(() => press("a", false), 60);
      return true;
    }
    return { show, press, tap, mode: () => mode, look: () => id };
  }
  return { make };
})();
