#version 450
layout(location = 0) in vec3 color;
layout(location = 1) in vec2 at;
layout(location = 0) out vec4 picture;
void main()
{
    vec2 edge = smoothstep(vec2(0.86), vec2(0.90), abs(at));
    picture = vec4(color * (1 - 0.5 * max(edge.x, edge.y)), 1);
}
