// The looks as programs that run here: the real menu, built by tools/look-web and put beside the page by publish.py.
// Which ones there are is read at the start (made). A look, and the code that runs it, is fetched when somebody picks it.
window.birdLooks = (function () {
  "use strict";
  const HERE = "looks-live/";
  let made = { source: "", looks: {} };
  const has = look => Object.hasOwn(made.looks, look);
  return {
    has,
    // Never fails: without the list every look is a clip.
    made: () => fetch(HERE + "looks.json").then(r => { if (!r.ok) throw new Error(); return r.json(); }).then(m => { made = m; }).catch(() => {}),
    looks: () => Object.keys(made.looks),
    load: (look, canvas, options) => import("./" + HERE + "look.mjs").then(m => m.load(look, canvas, options)),
    licenses: look => made.looks[look].map(file => ({ file, url: HERE + "licenses/" + look + "/" + file })),
    // The exact sources the running file was built from.
    source: path => "https://github.com/danielbuva/birdOS/tree/" + made.source + "/" + path
  };
})();
