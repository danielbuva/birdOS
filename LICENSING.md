# What the license covers

Copyright (c) 2026 Daniel Valdecantos

birdOS's own code is free software. You can redistribute it and modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation, either version 2 of the License, or (at your option) any
later version. It is distributed in the hope that it will be useful, but
WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
FITNESS FOR A PARTICULAR PURPOSE. See [LICENSE](LICENSE) for version 2 and
[LICENSES/GPL-3.0.txt](LICENSES/GPL-3.0.txt) for version 3.

"birdOS's own code" means the files in this repository that birdOS wrote and
that carry no other license notice. It is `GPL-2.0-or-later`.

## What keeps another license

- A file with its own license notice keeps it. Some are
  `GPL-3.0-or-later` (parts built into RetroArch and related code), some
  `GPL-2.0-only`, BSD or MIT.
- A patch to another project is under that project's license, not this one.
  So is code copied or derived from another project, for its copied parts.
- The 12 by 12 characters in `launcher/menu-text/glyphs.txt`, and the names in
  `tools/system/language-names.generated.h`, were cut from
  Fusion Pixel, a font by TakWolf and others, under the
  [SIL Open Font License 1.1](LICENSES/OFL-1.1.txt). A language file built from
  them carries that license for those characters.
- The quail and every picture in `brand/svg/`, the menu background and the
  release page's logo are our own drawings, under this project's license. The
  tagline in the banners has its letters drawn from Inter (SIL Open Font
  License 1.1).
- The cartridge art in `themes/cart-original/art/` is described in its
  [NOTICE](themes/cart-original/art/NOTICE.md).
- Other people's art in the menu looks keeps its license, named in the look's
  `apps/<id>/CREDITS*` file: Shrike (CC BY-SA 4.0 pictures, built into the
  program, which is then GPL version 3), Goshawk (CC BY-SA 4.0 pictures made
  from CC BY and CC BY-SA models, a separate file), Phoebe (CC BY 4.0
  paintings, fetched at build, separate files), Waxbill (CC0 icons) and Lifelist (public
  domain plates). The fonts the looks draw their letters from are under the
  SIL Open Font License, its text in each package.
- Third-party files kept here, such as the headers and libraries in
  `kernel/rocknix/kiosk/bird-kiosk-sysroot-v1.tar.gz`, and everything the
  build scripts fetch or build, keep their own licenses.

## Earlier versions

birdOS's own code was published under the [MIT License](LICENSES/MIT.txt)
before the commit that added this file. Those versions stay available under
MIT. The GPL applies from that commit on.
