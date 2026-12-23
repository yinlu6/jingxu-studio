#version 330
in vec2 uv;
out vec4 frag;
uniform sampler2D sheet;
uniform vec4 cell;
uniform vec4 lens; // origin and view width/height in one cel
uniform vec4 action; // angle rad, streaks, impact, flash
uniform vec4 sky; // fire, haze, grain time, gain
uniform vec4 light; // x,y, flare intensity, horizontal sweep
uniform vec2 uvstep;
float hash(vec2 p) {
    vec3 q=fract(p.xyx*vec3(0.1031,0.11369,0.13787));
    q+=dot(q,q.yzx+19.19);
    return fract((q.x+q.y)*q.z);
}
float noise(vec2 p){
    vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1)),f.x),f.y);
}
float cloud(vec2 p){
    return noise(p)*.6+noise(p*2.14)*.26+noise(p*4.33)*.1+noise(p*9.29)*.04;
}
vec3 readCel(vec2 p){return texture(sheet,cell.xy+clamp(p,vec2(.0105),vec2(.9895))*cell.zw).bgr;}
void main(){
    float t=sky.z;
    vec2 p=uv-.5;
    vec2 wh=vec2(.5625,1);
    float a=action.x;
    vec2 loc=(mat2(cos(a),sin(a),-sin(a),cos(a))*(wh*p))/wh;
    vec2 samplepos=lens.xy+loc*lens.zw;
    vec3 col=readCel(samplepos);
    vec2 texel=uvstep/cell.zw;
    col+=.165*(4.*col-readCel(samplepos+vec2(texel.x,0))-readCel(samplepos-vec2(texel.x,0))-readCel(samplepos+vec2(0,texel.y))-readCel(samplepos-vec2(0,texel.y)));
    float radial=length(p);
    if(action.y>.001 || light.w>.001){
        vec3 smudge=vec3(0.);
        vec2 stepper=(p*lens.zw*action.y*.013+vec2(.019*light.w,0))*smoothstep(.15,.62,radial);
        for(int i=-3;i<=3;i++) smudge+=readCel(samplepos+float(i)*stepper);
        col=mix(col,smudge/7.,.72);
        float q=atan(p.y,p.x)*113.;
        float streak=pow(noise(vec2(q,12.*floor(t*12.))),5.)*smoothstep(.28,.65,radial);
        col+=vec3(1.,.79,.42)*streak*action.y*1.65;
    }
    float luma=dot(col,vec3(.2126,.7152,.0722));
    float flick=.14*sin(t*14.)+.1*sin(t*22.)+.1*sin(t*5.)+.09*cos(t*48.);
    vec2 q=uv*vec2(3.7,4.6)+t*vec2(.23,.17);
    float mist=cloud(q);
    vec3 hot=vec3(1,.39,.1);
    col+=sky.x*hot*((.102+flick*.11)*pow(uv.y,3.)+.055*flick+luma*(.065+flick*.16));
    col+=sky.y*mix(vec3(.56,.65,.78),vec3(.87,.71,.51),mist)*smoothstep(.35,.84,mist)*(.55+uv.y)*(.8-luma);
    col=mix(vec3(luma),col,1.06);
    col=(col-.18)*1.024+.196;
    if(light.z>0.){
      vec2 dif=(uv-light.xy)*wh;
      float f=length(dif);
      col+=vec3(1.,.64,.23)*light.z*(.7*exp(-f*18.)+.54*exp(-f*3.2)+.55*exp(-abs(dif.y)*210.-abs(dif.x)*6.));
    }
    col*=1.0-.29*smoothstep(.28,.75,radial);
    col+=action.z*vec3(1.,.73,.4)*exp(-abs(uv.x-.76+.55*uv.y)*44.);
    col+=action.w*vec3(1.,.91,.78);
    col+=.022*(hash(uv*vec2(720,1280)+32.1*fract(t*5.864))-.5);
    frag=vec4(max(col,vec3(0.))*sky.w,1.);
}
