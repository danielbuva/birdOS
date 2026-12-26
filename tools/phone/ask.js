"use strict";
const $ = (id) => document.getElementById(id), form = $("form");
const make = (tag, props, ...children) => { const node = Object.assign(document.createElement(tag), props); node.append(...children); return node; };
const button = (text) => make("button", { textContent: text });
let hand;

function askCode(why) {
  $("say").textContent = why;
  const field = make("input", { autocomplete: "off", autocapitalize: "characters", spellcheck: false, maxLength: 9, placeholder: "XXXX-XXXX" });
  form.replaceChildren(make("label", {}, "Type the code from the handheld", field), button("Open"));
  form.onsubmit = (event) => { event.preventDefault(); enter(field.value); };
  field.focus();
}

async function enter(code) {
  try { hand = await Handheld.meet(code.toUpperCase().replace(/[^0-9A-Z]/g, "")); }
  catch (error) { askCode(error instanceof Refused ? "That's not the code on the handheld." : "The handheld doesn't answer. Is this still open on it?"); return; }
  const fields = [], rows = [];
  let again = false, sent = 0;
  $("say").textContent = "";
  for (const line of hand.about.split("\n")) {
    const [kind, a, b, c] = line.split("\t");
    if (kind === "title") $("title").textContent = a;
    if (kind === "error") $("say").textContent = a;
    if (kind === "again") again = true;
    if (kind === "note") rows.push(make("p", { textContent: a }));
    if (kind === "link" && /^https?:\/\//.test(a)) rows.push(make("a", { href: a, target: "_blank", rel: "noreferrer", textContent: b || a }));
    let field;
    if (kind === "text") field = make("input", { value: c || "", autocapitalize: "none", autocomplete: "off", spellcheck: false });
    if (kind === "secret") field = make("input", { type: "password", autocomplete: "off" });
    if (kind === "choice") { field = make("select", {}); field.append(...(c === undefined ? b : c).split("|").map((o) => new Option(o, o))); }
    if (field) { fields.push([a, field]); rows.push(make("label", {}, kind === "choice" && c === undefined ? a : b, field)); }
  }
  form.replaceChildren(...rows, button("Send to the handheld"));
  form.onsubmit = async (event) => {
    event.preventDefault();
    const answer = fields.map(([name, field]) => `${name}\t${field.value.replace(/[\t\r\n]/g, " ").trim()}\n`).join("");
    try { await hand.ask("/api/answer", hand.hide(answer)); }
    catch { $("say").textContent = "The handheld doesn't answer. Is this still open on it?"; return; }
    $("say").textContent = "";
    if (!again) { form.replaceChildren(make("p", { textContent: "Done. Go on with the handheld." })); return; }
    for (const [, field] of fields) field.value = "";
    if (!sent++) form.prepend(make("p", { id: "sent" }));
    $("sent").textContent = sent === 1 ? "Sent. You can write another." : `${sent} sent. You can write another.`;
    fields[0][1].focus();
  };
}
if (location.hash.length > 1) enter(location.hash.slice(1));
else askCode("");
