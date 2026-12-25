#version 450
// A turning cube without any buffer: six sides of two triangles.
layout(push_constant) uniform Turn { float angle; } turn;
layout(location = 0) out vec3 color;
layout(location = 1) out vec2 at;
const vec2 corner[6] = { {-1, -1}, {-1, 1}, {1, 1}, {-1, -1}, {1, 1}, {1, -1} };
const vec3 side[3] = { {0.96, 0.55, 0.16}, {0.27, 0.62, 0.78}, {0.93, 0.87, 0.74} };
void main()
{
    int face = gl_VertexIndex / 6, axis = face % 3;
    float sign = face < 3 ? 1 : -1;
    vec2 c = corner[gl_VertexIndex % 6];
    vec3 p = vec3(-c.x * sign, c.y, sign);
    p = axis == 0 ? p : axis == 1 ? p.zxy : p.yzx;
    float a = turn.angle, b = turn.angle * 0.6 + 0.5;
    p = vec3(p.x * cos(a) + p.z * sin(a), p.y, p.z * cos(a) - p.x * sin(a));
    p = vec3(p.x, p.y * cos(b) - p.z * sin(b), p.y * sin(b) + p.z * cos(b));
    float far = 5.5 - p.z;
    gl_Position = vec4(p.xy * 2.4, 0.5 * far, far);
    color = side[axis] * (sign > 0 ? 1 : 0.7);
    at = c;
}
