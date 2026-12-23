#version 330
in vec4 seed;
uniform vec4 wind; // elapsed time, upward flow, drift, intensity
uniform vec4 cam; // tilt, dX, dY, dZ
uniform vec4 burst; // age seconds, energy, origin x y
out vec4 shade;
out vec2 motion;
out float kind;
out float stage;
float rand(float v){return fract(sin(v*13.48+72.)*3911.13);}
void main(){
    float a=wind.x, b=seed.x, d=seed.y, h=seed.z, g=seed.w;
    float theta=6.283185*b, speed=.18+1.1*h;
    vec3 pos;
    float rad,glint,angle;
    if(gl_VertexID<730){
        float z=.62+pow(d,.68)*7.8;
        float x=fract(b+a*wind.z*speed*.14+sin(theta+a*1.5)*.014)-.5;
        float y=fract(g-a*wind.y*speed*.116+sin(a*2.+78.*d)*.011)-.5;
        pos=vec3(x*z*1.33,y*z*2.42,z);
        rad=.013*(.14+pow(h,3.8));
        glint=.47+.41*sin(9.*a+349.*d);
        float hot=step(.36,wind.y);
        kind=mix(0.,1.,hot);
        angle=1.56+wind.z*.7+.4*sin(a*2.3+d*72.);
        shade=vec4(mix(vec3(.83,.79,.69),mix(vec3(.98,.29,.032),vec3(1.,.83,.43),d*d),hot),glint*wind.w*(.4+h)*smoothstep(0.,.16,.5-abs(y)));
    }else{
        float s=max(0.,burst.x), e=burst.y;
        float z=2.2+3.*d;
        pos=vec3((burst.z-.5)*.5625*z,(burst.w-.5)*z,z);
        pos+=vec3(cos(theta)*(.36+g)*4.,sin(theta)*2.65-2.9,-3.*d-.2)*s;
        pos.y+=4.9*s*s;
        rad=.029*(.13+h*h);
        kind=e>1.1?2.:1.;
        angle=theta+s*(g-.5)*12.;
        shade=vec4(kind>1.5?vec3(.19,.15,.12)+.14*g:vec3(1.,.6+.3*g,.14),min(1.,max(e,0.))*(1.-smoothstep(.23,.92,s)));
        if(burst.x<0.)shade.w=0.;
    }
    pos-=cam.yzw;
    vec2 center=mat2(cos(cam.x),sin(cam.x),-sin(cam.x),cos(cam.x))*pos.xy;
    gl_Position=vec4(center.x*3.555556,center.y*2.,pos.z-0.25,pos.z);
    gl_PointSize=clamp(1280.*rad/max(.4,pos.z)+2.5/pos.z,1.,48.);
    motion=vec2(cos(angle),sin(angle));
    stage=g;
}
