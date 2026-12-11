// Copied into birdOS as the source of themes/cart-original/art (GPL-3.0-or-later).
// birdOS build-time exporter: dumps slot's CPU-rendered cart faces so birdOS can
// pre-composite them. GPL-3.0-or-later like the code it calls.
use slot_store::{Cart, Platform};
use slot_ui::*;
use std::io::Write;
use std::path::{Path, PathBuf};

fn save(path: &Path, rgba: &[u8], w: u32, h: u32) {
    let f = std::fs::File::create(path).unwrap();
    let mut e = png::Encoder::new(std::io::BufWriter::new(f), w, h);
    e.set_color(png::ColorType::Rgba);
    e.set_depth(png::BitDepth::Eight);
    e.write_header().unwrap().write_image_data(rgba).unwrap();
}

fn cart(platform: Platform, stem: &str, label: Option<PathBuf>) -> Cart {
    Cart { platform, stem: stem.into(), rom: format!("Games/{stem}.bin").into(), label,
           code: String::new(), shell: None, title: String::new(), tags: Vec::new() }
}

fn platform_of(kind: RetroShell) -> Platform {
    match kind {
        RetroShell::Nes(_) => Platform::Nes, RetroShell::Snes(_) => Platform::Snes,
        RetroShell::Sega(SegaShell::Gg) => Platform::Gg,
        RetroShell::Sega(SegaShell::Sms | SegaShell::SegaCard) => Platform::Sms,
        RetroShell::Sega(SegaShell::MegaDrive | SegaShell::Genesis) => Platform::Md,
        RetroShell::Ps1(_) => Platform::Ps1, RetroShell::Hucard => Platform::Tg16,
        RetroShell::Ws(_) => Platform::Ws, RetroShell::Lynx => Platform::Lynx,
        RetroShell::Ngp => Platform::Ngp, RetroShell::S32x => Platform::S32x,
        RetroShell::A2600 => Platform::A2600, RetroShell::A7800 => Platform::A7800,
        RetroShell::Vb => Platform::Vb, RetroShell::NeoGeo => Platform::NeoGeo,
        RetroShell::Cps1 => Platform::Cps1, RetroShell::Cps2 => Platform::Cps2,
        RetroShell::Fds => Platform::Fds, RetroShell::Pico8 => Platform::Pico8,
        RetroShell::Sgx => Platform::Sgx,
    }
}

fn main() {
    let out = PathBuf::from(std::env::args().nth(1).expect("out dir"));
    std::fs::create_dir_all(&out).unwrap();
    let magenta = out.join("_magenta.png");
    let mut meta = String::from("{\n");
    let mut first = true;
    let mut emit = |name: &str, w: u32, h: u32, lab: (f32, f32, f32, f32), meta: &mut String| {
        if !first { meta.push_str(",\n"); }
        first = false;
        meta.push_str(&format!(
            "  \"{name}\": {{\"w\": {w}, \"h\": {h}, \"label\": [{:.5}, {:.5}, {:.5}, {:.5}]}}",
            lab.0, lab.1, lab.2, lab.3));
    };
    for kind in RetroShell::ALL {
        let name = kind.name();
        let p = platform_of(kind);
        let blank = retro_cart_face(&cart(p, "", None), kind);
        let (lx, ly, lw, lh) = retro_label_rect(kind);
        let (w, h) = (blank.w, blank.h);
        let (pw, ph) = (((lw * w as f32).round() as u32).max(1), ((lh * h as f32).round() as u32).max(1));
        let mut m = Vec::with_capacity((pw * ph * 4) as usize);
        for _ in 0..pw * ph { m.extend_from_slice(&[255, 0, 255, 255]); }
        save(&magenta, &m, pw, ph);
        let art = retro_cart_face(&cart(p, "Magenta", Some(magenta.clone())), kind);
        let titled = retro_cart_face(&cart(p, "Super Mario Bros. (USA)", None), kind);
        let shadow = retro_cart_shadow(kind);
        save(&out.join(format!("{name}.blank.png")), &blank.rgba, w, h);
        save(&out.join(format!("{name}.art.png")), &art.rgba, art.w, art.h);
        save(&out.join(format!("{name}.titled.png")), &titled.rgba, titled.w, titled.h);
        save(&out.join(format!("{name}.shadow.png")), &shadow.rgba, shadow.w, shadow.h);
        emit(name, w, h, (lx, ly, lw, lh), &mut meta);
    }
    for (name, p) in [("gba", Platform::Gba), ("gb", Platform::Gb), ("gbc", Platform::Gbc)] {
        let c = cart(p, "", None);
        let (lw, lh) = label_size(&c);
        let mut m = Vec::new();
        for _ in 0..lw * lh { m.extend_from_slice(&[255, 0, 255, 255]); }
        let art = cart_face_with(&c, Some(m));
        let mut paper = Vec::new();
        for _ in 0..lw * lh { paper.extend_from_slice(&[0xf4, 0xf0, 0xe6, 255]); }
        let blank = cart_face_with(&c, Some(paper));
        let titled = cart_face_with(&cart(p, "Super Mario Bros. (USA)", None), None);
        let shadow = match shelf_shape(&c).0 { Some(s) => gb_cart_shadow(s), None => cart_shadow() };
        save(&out.join(format!("{name}.blank.png")), &blank.rgba, blank.w, blank.h);
        save(&out.join(format!("{name}.art.png")), &art.rgba, art.w, art.h);
        save(&out.join(format!("{name}.titled.png")), &titled.rgba, titled.w, titled.h);
        save(&out.join(format!("{name}.shadow.png")), &shadow.rgba, shadow.w, shadow.h);
        emit(name, blank.w, blank.h, (0.0, 0.0, lw as f32, lh as f32), &mut meta);
    }
    meta.push_str("\n}\n");
    // Label font atlas: fontdue rasterisation of slot's label font, exactly as
    // slot_ui::text draws it. Format (little-endian): for px in 8..=64:
    // u16 px, f32 ascent, f32 new_line_size, then for ch 32..=126:
    // f32 advance, i16 xmin, i16 ymin, u16 w, u16 h, w*h coverage bytes.
    let font = slot_ui::text::label_font().expect("label font");
    let mut atlas: Vec<u8> = Vec::new();
    for px in 8u16..=64 {
        let vm = font.horizontal_line_metrics(px as f32).unwrap();
        atlas.extend_from_slice(&px.to_le_bytes());
        atlas.extend_from_slice(&vm.ascent.to_le_bytes());
        atlas.extend_from_slice(&vm.new_line_size.to_le_bytes());
        for code in 32u8..=126 {
            let (m, cov) = font.rasterize(code as char, px as f32);
            atlas.extend_from_slice(&m.advance_width.to_le_bytes());
            atlas.extend_from_slice(&(m.xmin as i16).to_le_bytes());
            atlas.extend_from_slice(&(m.ymin as i16).to_le_bytes());
            atlas.extend_from_slice(&(m.width as u16).to_le_bytes());
            atlas.extend_from_slice(&(m.height as u16).to_le_bytes());
            atlas.extend_from_slice(&cov);
        }
    }
    std::fs::write(out.join("label-font.atlas"), &atlas).unwrap();
    std::fs::File::create(out.join("faces.json")).unwrap().write_all(meta.as_bytes()).unwrap();
    let _ = std::fs::remove_file(magenta);
}
