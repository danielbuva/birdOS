#version 450
layout(push_constant) uniform Scene { vec4 ink; vec2 uv; float z; int sampled; } scene;
void main() {
    const vec2 pos[3] = vec2[3](vec2(-1,-1), vec2(3,-1), vec2(-1,3));
    gl_Position = vec4(pos[gl_VertexIndex], scene.z, 1);
}
