#version 450
// SPDX-License-Identifier: GPL-2.0-or-later
layout(push_constant) uniform P { vec4 c; } p;
layout(location = 0) out vec4 o;
void main()
{
   ivec2 s = ivec2(gl_FragCoord.xy) / 8;
   if ((s.x + s.y) % 3 != 0) discard;
   o = p.c;
}
