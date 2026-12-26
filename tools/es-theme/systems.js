// SPDX-License-Identifier: GPL-2.0-or-later
// What a theme calls the things birdOS has. A place takes the first name the theme knows.

// The nine roots and the two lists that can stand on Home (launcher/menu.tsv): the theme's names
// that mean the same, so that even a tile with that name painted on it is right, and then
// those whose artwork suits.
export const ROOTS = [
  ['play', 'Play', ['auto-allgames', 'allgames', 'all'], ['emulators', 'consoles', 'arcade']],
  ['listen', 'Listen', ['music', 'mp3', 'soundtracks'], ['jukebox', 'spotify']],
  ['read', 'Read', ['books', 'ebooks', 'comics'], ['manuals', 'imageviewer', 'zmachine']],
  ['watch', 'Watch', ['movies', 'tv', 'videos'], ['kodi', 'mplayer', 'laserdisc', 'daphne']],
  ['create', 'Create', [], ['tic80', 'pico8', 'lowresnx', 'solarus', 'moto']],
  ['tools', 'Tools', ['tools', 'utilities'], ['desktop', 'ports']],
  ['recent', 'Recent', ['auto-lastplayed', 'recent', 'lastplayed'], ['now-playing']],
  ['manage', 'Manage', ['settings', 'setup', 'options'], ['retropie', 'odcommander', 'emulators', 'android', 'pc']],
  ['quit', 'Quit', ['quit', 'poweroff', 'shutdown'], []],
  ['favorites', 'Favorites', ['auto-favorites', 'favorites'], []],
  ['collections', 'Collections', ['custom-collections', 'collections'], []],
];
// What themes write for them. On our Home our own word stands there.
export const STAND_IN_NAME = /^(all games|games|collections?|z-?machine|infocom|kodi|music|jukebox|tools|utilities|last played|recent(ly played)?|now playing|favou?rites|settings|setup|options|emulators|consoles|arcade|desktop|books|movies|tv|android|pc|tic-?80|pico-?8|unknown( system)?|_?plumage)$/i;

// A system's name in our menu, and in themes.
const table = `ATARI 2600=atari2600|ATARI 5200=atari5200|ATARI 7800=atari7800|AMIGA=amiga amiga500|ATOMISWAVE=atomiswave|
COMMODORE 64=c64|COLECOVISION=colecovision coleco|AMSTRAD CPC=amstradcpc|ARDUBOY=arduboy|ATARI 800=atari800|CAPCOM CPS I=cps1 cps|
CAPCOM CPS II=cps2 cps|CAPCOM CPS III=cps3 cps|DOS=dos pc|DREAMCAST=dreamcast|FINALBURN NEO=fbneo fbn fba|NES FAMICOM=nes famicom|
GAME BOY=gb|GAME BOY ADVANCE=gba|GAME BOY COLOR=gbc|GAME GEAR=gamegear|GAME AND WATCH=gameandwatch|HBMAME=hbmame mame|
INTELLIVISION=intellivision|ATARI LYNX=atarilynx lynx|ATARI ST=atarist|RPG MAKER=easyrpg|SCUMMVM=scummvm|CAVE STORY=cavestory ports|
CHANNEL F=channelf|CHIP-8=chip-8 chip8|DOOM=doom prboom|MAME=mame|MEGA DRIVE=megadrive genesis|SEGA 32X=sega32x|MASTER SYSTEM=mastersystem|
MEGA DUCK=megaduck|MSX=msx msx1|NINTENDO 64=n64|NAOMI=naomi|NINTENDO DS=nds|NEO GEO CD=neogeocd|NEO GEO=neogeo|NEO GEO POCKET=ngp ngpc|
ODYSSEY 2=odyssey2 o2em videopac|OPENBOR=openbor|PC ENGINE=pcengine tg16|PC ENGINE CD=pcenginecd tg-cd|PICO-8=pico8 pico|
POKEMON MINI=pokemini|PLAYSTATION=psx|PSP=psp|PORTS=ports|QUAKE=quake tyrquake|SEGA SATURN=saturn|SEGA CD=segacd megacd|SEGA PICO=segapico pico|
SG-1000=sg-1000 sg1000|SHARP X68000=x68000|SUPER GAME BOY=sgb gb|SNES=snes sfc|SUPERGRAFX=supergrafx|WATARA SUPERVISION=supervision|TIC-80=tic80|
UZEBOX=uzebox|VIRTUAL BOY=virtualboy|VECTREX=vectrex|VIRCON32=vircon32|WASM-4=wasm4|WONDERSWAN=wonderswan wswan|ZX SPECTRUM=zxspectrum|ZX81=zx81|
PC-88=pc88|PC-98=pc98|SHARP X1=x1|SAM COUPE=samcoupe|VIC-20=vic20|PLUS 4=plus4|C128=c128|COMMODORE PET=pet|WOLFENSTEIN 3D=wolf3d|OUT RUN=outrun|ONSCRIPTER=onscripter|3DO=3do|JAVA PHONE=j2me`;
const PROPER = { 'DOS': 1, 'HBMAME': 1, 'RPG MAKER': 'RPG Maker', 'MAME': 1, 'MSX': 1, 'PSP': 1, 'SNES': 1, 'NAOMI': 1,
  'SCUMMVM': 'ScummVM', 'NINTENDO DS': 'Nintendo DS', 'NEO GEO CD': 'Neo Geo CD', 'PC ENGINE': 'PC Engine', 'PC ENGINE CD': 'PC Engine CD',
  'SEGA CD': 'Sega CD', 'SG-1000': 1, 'SHARP X68000': 'Sharp X68000', 'ZX SPECTRUM': 'ZX Spectrum', 'ZX81': 1, 'WASM-4': 1, 'TIC-80': 1, 'PICO-8': 1,
  'ATARI ST': 'Atari ST', 'AMSTRAD CPC': 'Amstrad CPC', 'CAPCOM CPS I': 'Capcom CPS I', 'CAPCOM CPS II': 'Capcom CPS II',
  'CAPCOM CPS III': 'Capcom CPS III', 'OPENBOR': 'OpenBOR', 'FINALBURN NEO': 'FinalBurn Neo', 'SUPERGRAFX': 'SuperGrafx', 'COLECOVISION': 'ColecoVision',
  'SEGA 32X': 'Sega 32X', 'PLAYSTATION': 'PlayStation', 'WONDERSWAN': 'WonderSwan', 'CHIP-8': 1, 'NES FAMICOM': 'NES Famicom',
  'PC-88': 1, 'PC-98': 1, 'SHARP X1': 'Sharp X1', 'SAM COUPE': 'SAM Coupe', 'VIC-20': 1, 'C128': 1, '3DO': 1, 'COMMODORE PET': 'Commodore PET' };
export const SYSTEMS = table.replace(/\n/g, '').split('|').map((line) => {
  const [name, themes] = line.split('=');
  const title = typeof PROPER[name] === 'string' ? PROPER[name] : PROPER[name] ? name
    : name.toLowerCase().replace(/(^|[ -])([a-z])/g, (_, a, b) => a + b.toUpperCase()).replace(' And ', ' and ');
  return [name, title, themes.split(' ')];
});

// The first of the names for which the theme has a picture or a folder of its own.
export function pickName(theme, names) {
  if (!theme.stems) {
    theme.stems = new Set();
    for (const path of theme.files.list()) {
      const parts = path.split('/'), file = parts.at(-1);
      if (/\.(svg|png|jpg|jpeg|webp|gif)$/i.test(file)) theme.stems.add(file.replace(/\.[^.]*$/, '').toLowerCase());
      if (parts.length > 1) theme.stems.add(parts[0].toLowerCase());
    }
  }
  return names.find((n) => theme.stems.has(n)) || '';
}
