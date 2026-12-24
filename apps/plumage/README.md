# Plumage

Draws a converted ES-DE or Batocera theme as the menu. How themes are converted, what they
lose, their speed and their licenses: [ES_THEMES](../../docs/ES_THEMES.md).

State: in the source, **on no unit**, in no build. It is a [look](../../docs/FRONTENDS.md#adding-a-look).
`sh build.sh OUT PACK CREDITS` makes the theme's folder; `OUT/card` goes over BIRD-DATA.
A theme converted by the person needs no package of its own: [both files go on the card](../../docs/ES_THEMES.md).

| | |
| --- | --- |
| Left, Right, Up, Down | Along a row, about a grid; Left and Right move a page in a list |
| Everything else | As in the plain menu |

Our clock code is copied from xmbird until looks share it.
