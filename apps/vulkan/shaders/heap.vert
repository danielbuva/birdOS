#version 450
layout(push_constant) uniform P { uint first; uint cols; } pc;
layout(location=0) flat out uint cell;
void main(){
 vec2 q=vec2(gl_VertexIndex&1,(gl_VertexIndex>>1)&1);
 uint x=uint(gl_InstanceIndex)%pc.cols, y=uint(gl_InstanceIndex)/pc.cols;
 gl_Position=vec4((vec2(x,y)+q)/float(pc.cols)*2.0-1.0,0,1);
 cell=pc.first+uint(gl_InstanceIndex);
}
