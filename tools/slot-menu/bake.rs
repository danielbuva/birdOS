// SPDX-License-Identifier: GPL-3.0-or-later
//! Prepares every picture the birdOS version of slot's menu needs, with slot's own code, so the
//! menu itself holds no decoder, font or label code.  Output is premultiplied BGRA.
//! usage: bake CARD_ROOT OUT_DIR   writes ui.pack carts.pack slot-pack.h names.txt
use slot_store::{Core, Platform};
use slot_ui::*;
use std::io::Write;

fn h64(p: &[u8]) -> u64 { p.iter().fold(0xcbf29ce484222325, |h, b| (h ^ *b as u64).wrapping_mul(0x100000001b3)) }
/// Straight RGBA to premultiplied BGRA.
fn premul(p: &[u8]) -> Vec<u8> {
    p.chunks_exact(4).flat_map(|c| { let m = |v: u8| ((v as u32 * c[3] as u32 + 127) / 255) as u8; [m(c[2]), m(c[1]), m(c[0]), c[3]] }).collect()
}
/// Back-to-front layers of one size become one premultiplied picture.
fn flatten(layers: &[&[u8]]) -> Vec<u8> {
    let n = layers[0].len();
    let mut o = vec![0f32; n];
    for l in layers { assert_eq!(l.len(), n); for i in (0..n).step_by(4) {
        let a = l[i + 3] as f32 / 255.0;
        for (k, s) in [2, 1, 0].into_iter().enumerate() { o[i + k] = l[i + s] as f32 * a + o[i + k] * (1.0 - a); }
        o[i + 3] = 255.0 * a + o[i + 3] * (1.0 - a);
    } }
    o.into_iter().map(|v| (v + 0.5) as u8).collect()
}
struct Pack { names: Vec<String>, dir: Vec<u8>, data: Vec<u8>, map: String }
impl Pack {
    fn put(&mut self, name: String, w: u32, h: u32, fmt: u32, x: i32, adv: i32, px: Vec<u8>) {
        while self.data.len() % 16 != 0 { self.data.push(0); }
        for v in [self.data.len() as u32, w | h << 16, fmt, (x as i16 as u16 as u32) | (adv as u32) << 16] { self.dir.extend(v.to_le_bytes()); }
        self.names.push(name); self.data.extend(px);
    }
    fn img(&mut self, name: &str, w: u32, h: u32, p: &[u8]) {
        self.map += &format!("{:016x} {name}\n", h64(p));
        let opaque = p.chunks_exact(4).all(|c| c[3] == 255);
        self.put(name.into(), w, h, if opaque { 1 } else { 0 }, 0, 0, premul(p));
    }
    /// One ink: only the coverage is kept and the ink is chosen when drawing.
    fn ink(&mut self, name: &str, w: u32, h: u32, variants: &[&[u8]]) {
        for p in variants { self.map += &format!("{:016x} {name}\n", h64(p)); }
        self.put(name.into(), w, h, 2, 0, 0, variants[0].chunks_exact(4).map(|c| c[3]).collect());
    }
    fn font(&mut self, name: &str, px: f32, h: u32, chars: &str) {
        let f = text::label_font().unwrap();
        let vm = f.horizontal_line_metrics(px).unwrap();
        let base = (h as f32 - vm.new_line_size) / 2.0 + vm.ascent;
        for ch in chars.chars() {
            let (m, cov) = f.rasterize(ch, px);
            let top = (base - (m.height as f32 + m.ymin as f32)).round() as usize;
            let (w, h) = (m.width.max(1), h as usize);
            let mut out = vec![0u8; w * h];
            for y in 0..m.height { for x in 0..m.width { if y + top < h { out[(y + top) * w + x] = cov[y * m.width + x]; } } }
            self.put(format!("{name}_{:02X}", ch as u32), w as u32, h as u32, 2, m.xmin, (m.advance_width * 256.0).round() as i32, out);
        }
    }
}
fn ident(s: &str) -> String { s.chars().map(|c| if c.is_ascii_alphanumeric() { c.to_ascii_uppercase() } else { '_' }).collect() }
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let (root, out) = (std::path::Path::new(&a[1]), std::path::Path::new(&a[2]));
    std::fs::create_dir_all(out).unwrap();
    let mut p = Pack { names: vec![], dir: vec![], data: vec![], map: String::new() };
    p.img("GROUND", OUT_W, OUT_H, default_background().unwrap());
    let (back, front) = (slot_back(), slot_front());
    p.map += &format!("{:016x} SLOT_BACK\n{:016x} SLOT_FRONT\n", h64(back), h64(front));
    p.img("SLOT_BACK", SLOT_W, SLOT_H, back); p.img("SLOT_FRONT", SLOT_W, SLOT_H, front);
    let empty: Vec<u8> = flatten(&[back, front]).chunks_exact(4).flat_map(|c| [c[2], c[1], c[0], c[3]]).collect();
    assert!(empty.chunks_exact(4).all(|c| c[3] == 255)); p.img("SLOT_EMPTY", SLOT_W, SLOT_H, &empty);
    for (n, colour) in [("GB", false), ("GBC", true)] { let b = default_game_bezel_face(colour, BezelArt::Default, OUT_W, OUT_H).unwrap(); p.img(&format!("BEZEL_{n}"), OUT_W, OUT_H, &b); }
    p.img("PLUGGED", SLOT_W, SLOT_H, slot_plugged());
    let f = icon_face(Icon::Charging, BOLT_PX, footer_ink(false)); p.ink("BOLT", f.w, f.h, &[&f.rgba]);
    let f = heart_face(HEART_SCALE, HEART_INK); p.img("HEART", f.w, f.h, &f.rgba);
    let f = icon_face(Icon::Alert, ALERT_PX, [0xf0, 0xb4, 0x3c]); p.img("ALERT", f.w, f.h, &f.rgba);
    for (n, f) in [("SHADOW_GBA", cart_shadow()), ("SHADOW_GB", gb_cart_shadow(GbShell::Notched)), ("SHADOW_GBC", gb_cart_shadow(GbShell::Rounded))] { p.ink(n, f.w, f.h, &[&f.rgba]); }
    let f = chip_shadow_face(); p.img("CHIP_SHADOW", f.w, f.h, &f.rgba);
    for (n, c) in [("MGBA", Core::Mgba), ("GPSP", Core::Gpsp)] {
        let f = socket_face(c); p.img(&format!("SOCKET_{n}"), f.w, f.h, &f.rgba);
        let f = chip_face(Some(c)); p.img(&format!("CHIP_{n}"), f.w, f.h, &f.rgba);
    }
    let f = chip_face(None); p.img("CHIP_BLANK", f.w, f.h, &f.rgba);
    for (n, c) in [("MGBA", Core::Mgba), ("GAMBATTE", Core::Gambatte)] {
        let f = gb_socket_face(c); p.img(&format!("GB_SOCKET_{n}"), f.w, f.h, &f.rgba);
        let f = gb_chip_face(Some(c)); p.img(&format!("GB_CHIP_{n}"), f.w, f.h, &f.rgba);
    }
    let f = gb_chip_face(None); p.img("GB_CHIP_BLANK", f.w, f.h, &f.rgba);
    for (i, f) in core_button_legends(footer_ink(false)).iter().enumerate() { p.img(&format!("CORE_LEGEND_{i}"), f.w, f.h, &f.rgba); }
    for (i, f) in quick_legend_faces(footer_ink(false)).iter().enumerate() { p.img(&format!("LEGEND_{i}"), f.w, f.h, &f.rgba); }
    let f = quick_pointer_face(); p.ink("POINTER", f.w, f.h, &[&f.rgba]);
    for (i, t) in ["Supports single button and MENU+button.", "Supports single button and two button chords."].iter().enumerate() { let f = quick_description_face(&[t]); p.ink(&format!("DESC_{i}"), f.w, f.h, &[&f.rgba]); }
    let mut rows: Vec<QuickRow> = vec![]; for page in [&QuickRow::MAIN[..], &QuickRow::GENERAL, &QuickRow::CONTROL_PAGES, &QuickRow::CONTROLS, &QuickRow::SHORTCUTS] { rows.extend(page); }
    for r in &rows { let (d, l) = (quick_label_face(*r, false), quick_label_face(*r, true)); p.ink(&format!("L_{}", ident(&format!("{r:?}"))), d.w, d.h, &[&d.rgba, &l.rgba]); }
    let mut vals: Vec<String> = ["Dark", "Light", "SLOT", "None", "Off", "Low", "Medium", "High", "All", "Collections", "Show", "Hide", "On"].map(|s| s.to_uppercase()).to_vec();
    let (keys, sc) = (slot_store::Controls::default(), slot_store::ShortcutKeys::default());
    let mut bound = String::new();
    for r in &rows {
        let b = if let Some(g) = r.game_button() { keys.game(g) } else if let Some(s) = r.shortcut() { sc.get(s) } else { continue };
        let t = slot_store::Binding::text(b); bound += &format!(" ROW({}, {}) \\\n", ident(&format!("{r:?}")), ident(&t)); vals.push(t);
    }
    let mut seen = std::collections::BTreeSet::new();
    for v in vals { if seen.insert(ident(&v)) { let (d, l) = (quick_value_face(&v, false), quick_value_face(&v, true)); p.ink(&format!("V_{}", ident(&v)), d.w, d.h, &[&d.rgba, &l.rgba]); } }
    for t in ["Recents", "Favorites", Platform::Gba.name(), Platform::Gb.name(), Platform::Gbc.name()] { let f = title_line_face(t); p.ink(&format!("T_{}", ident(t)), f.w, f.h, &[&f.rgba]); }
    for c in ('A'..='Z').chain(['#']) { let f = title_line_face(&c.to_string()); p.ink(&format!("T_CH{:02X}", c as u32), f.w, f.h, &[&f.rgba]); }
    let f = menu_face("Powering Down"); p.ink("POWERING_DOWN", f.w, f.h, &[&f.rgba]);
    let f = menu_face("Restarting"); p.ink("RESTARTING", f.w, f.h, &[&f.rgba]);
    p.font("G16", 16.0, HINT_H, "0123456789:%"); p.font("G30", 30.0, 40, " 0123456789:ABCDEFGJLMNOPRSTUVY");
    let f = sticker_face(&StickerFields { battery: Some(100), serial: "BIRDOS", version: "1.16.1", baseos: None, model: "", maker: Maker::Anbernic }); p.img("STICKER", f.w, f.h, &f.rgba);
    let mut o = std::fs::File::create(out.join("ui.pack")).unwrap();
    o.write_all(b"SLU1").unwrap(); o.write_all(&(p.names.len() as u32).to_le_bytes()).unwrap(); o.write_all(&[0; 8]).unwrap(); o.write_all(&p.dir).unwrap(); o.write_all(&p.data).unwrap();
    let mut hd = String::from("/* Generated by tools/slot-menu/bake.rs: the order of the pictures in ui.pack. */\nenum pic {\n");
    for n in &p.names { hd += &format!("\tP_{n},\n"); }
    hd += &format!("\tP_COUNT\n}};\n#define SLOT_BOUND(ROW) \\\n{}\n", bound.trim_end().trim_end_matches('\\'));
    std::fs::write(out.join("slot-pack.h"), hd).unwrap();

    let mut carts = slot_store::scan(root).unwrap();
    carts.sort_by_key(|c| match c.platform { Platform::Gba => 0, Platform::Gbc => 1, _ => 2 });
    let head = 4096 * ((16 + carts.len() * 128 + 4095) / 4096);
    let (mut rec, mut data) = (vec![], vec![]);
    for c in &carts {
        slot_store::header_index::verify(&c.rom);
        let (shell, clear) = (gb_shell_of(c), is_clear(c));
        let face = cart_face_with(c, slot::label_cache::label_art(root, c));
        let (inside, board) = (cart_interior(c), board_face(c));
        let k = match shell { None => 0u8, Some(GbShell::Notched) => 1, Some(GbShell::Rounded) => 2 };
        let name = ident(&c.stem);
        p.map += &format!("{:016x} FACE_{name}\n{:016x} -BEHIND\n{:016x} GUTS_{name}\n{:016x} -INSIDE\n", h64(&face.rgba), h64(&cart_backing(shell).rgba), h64(&board.rgba), h64(&inside.rgba));
        p.map += &format!("{:016x} LID_{name}\n", h64(&padded(&face, TURN_PAD).rgba));
        let mut put = |v: Vec<u8>| { while data.len() % 4096 != 0 { data.push(0); } let at = head + data.len(); data.extend(v); at as u32 };
        let (own, lid) = if clear { let b = cart_backing(shell); (put(flatten(&[&inside.rgba, &b.rgba, &face.rgba])), put(premul(&face.rgba))) } else { let at = put(premul(&face.rgba)); (at, at) };
        let guts = put(flatten(&[&inside.rgba, &board.rgba]));
        let col = label_colour(&label_text(c));
        let mut r = vec![match c.platform { Platform::Gba => 0, Platform::Gbc => 1, _ => 2u8 }, k, clear as u8, (k != 0) as u8, slot_store::initial(&c.stem) as u8, col[2], col[1], col[0]];
        for v in [own, lid, guts] { r.extend(v.to_le_bytes()); }
        r.extend(c.stem.bytes().take(107)); r.resize(128, 0); rec.extend(r);
        assert_eq!((face.w, face.h), if k == 0 { (360, 212) } else { (312, 337) }); assert_eq!((board.w, board.h), (face.w, face.h));
    }
    let mut o = std::fs::File::create(out.join("carts.pack")).unwrap();
    let mut h = b"SLC1".to_vec(); h.extend((carts.len() as u32).to_le_bytes()); h.resize(16, 0); h.extend(rec); h.resize(head, 0);
    o.write_all(&h).unwrap(); o.write_all(&data).unwrap();
    std::fs::write(out.join("names.txt"), p.map).unwrap();
}
