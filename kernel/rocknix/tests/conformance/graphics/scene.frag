#version 450
layout(push_constant) uniform Scene { vec4 ink; vec2 uv; float z; int sampled; } scene;
layout(set=0,binding=0) uniform sampler2D tile;
layout(location=0) out vec4 color;
void main() {
    if (scene.sampled == 2)
        color = texture(tile, vec2(1.0) - gl_FragCoord.xy / 8.0);
    else
        color = scene.sampled == 1 ? texture(tile, scene.uv) : scene.ink;
}
