#version 450
layout(location=0) in vec2 p; layout(location=1) in vec4 c;
layout(set=0,binding=0) uniform U { vec4 scale; };
layout(location=0) out vec4 o;
void main(){ gl_Position=vec4(p*scale.xy,0,1); o=c*scale.z; }
