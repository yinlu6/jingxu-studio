#version 330
in vec4 shade;
in vec2 motion;
in float kind;
in float stage;
out vec4 color;
void main(){
    vec2 r=gl_PointCoord-.5;
    vec2 q=vec2(dot(r,motion), dot(r,vec2(-motion.y,motion.x)));
    if(kind>1.5){
        float m=max(abs(q.x*.82+.5*q.y),max(abs(q.y-.25*q.x),abs(q.x+q.y*.1)));
        color=vec4(shade.rgb*(q.x+.2*q.y>.08?1.65:.68),shade.w*(1.-smoothstep(.24,.34,m)));
    }else{
        float m=length(q*vec2(1.,kind>.5?2.7:1.2));
        float opacity=exp(-m*m*25.)+.14*exp(-m*m*6.);
        color=vec4(shade.rgb,clamp(opacity*shade.w,0.,1.));
    }
}
