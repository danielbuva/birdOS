#version 450
layout(binding = 0) uniform sampler2D page;
layout(location = 0) in vec2 at;
layout(location = 0) out vec4 color;
void main()
{
    color = vec4(texture(page, at).rgb, 1);
}
