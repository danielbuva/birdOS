#version 450
#extension GL_EXT_nonuniform_qualifier : require
#extension GL_EXT_samplerless_texture_functions : require
layout(set=0,binding=0) uniform sampler samp[2];
layout(set=0,binding=1) uniform texture2D plain;
layout(set=0,binding=2) readonly buffer B { uint index[]; };
layout(set=1,binding=0) uniform texture2D tex[];
layout(set=2,binding=0) uniform utexture1D tmem[];
layout(location=0) flat in uint cell; layout(location=0) out vec4 o;
void main(){
 uint i=index[cell];
 vec4 a=texture(sampler2D(tex[nonuniformEXT(i)],samp[cell&1u]),vec2(0.5));
 uint b=texelFetch(tmem[nonuniformEXT(8191u-i)],1,0).r;
 float w=float(textureSize(tex[nonuniformEXT(i)],0).x)/255.0;
 vec4 p=texelFetch(plain,ivec2(0),0);
 o=vec4(a.r,float(b)/255.0,w+p.b,1);
}
