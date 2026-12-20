/* GLES2 off-screen draw and pixel check. Use EGL_PLATFORM=surfaceless. */
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "%s failed, EGL %#x, GL %#x\n", #x, eglGetError(), glGetError()); return 1; } } while (0)

static GLuint compile(GLenum type, const char *src)
{
    GLuint s=glCreateShader(type);
    GLint ok=0;
    glShaderSource(s,1,&src,NULL);
    glCompileShader(s);
    glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
    if (!ok) {
        char msg[1024];
        glGetShaderInfoLog(s,sizeof msg,NULL,msg);
        fprintf(stderr,"Shader: %s\n",msg);
        exit(1);
    }
    return s;
}
int main(int argc, char **argv)
{
    const EGLint attr[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
    const EGLint size[]={EGL_WIDTH,64,EGL_HEIGHT,64,EGL_NONE};
    const EGLint ver[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    const GLfloat xy[]={-1,-1, 1,-1, -1,1};
    EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint n;
    EGLConfig cfg;
    CHECK(d!=EGL_NO_DISPLAY && eglInitialize(d,NULL,NULL));
    CHECK(eglChooseConfig(d,attr,&cfg,1,&n) && n==1);
    CHECK(eglBindAPI(EGL_OPENGL_ES_API));
    EGLContext ctx=eglCreateContext(d,cfg,EGL_NO_CONTEXT,ver);
    EGLSurface s=eglCreatePbufferSurface(d,cfg,size);
    CHECK(s!=EGL_NO_SURFACE && ctx!=EGL_NO_CONTEXT && eglMakeCurrent(d,s,s,ctx));
    const char *renderer=(const char *)glGetString(GL_RENDERER);
    CHECK(renderer!=NULL);
    printf("EGL=%s\nGL_RENDERER=%s\nGL_VERSION=%s\n",eglQueryString(d,EGL_VENDOR),renderer,glGetString(GL_VERSION));
    fflush(stdout);
    GLuint p=glCreateProgram();
    glAttachShader(p,compile(GL_VERTEX_SHADER,"attribute vec2 pos; void main(){gl_Position=vec4(pos,0.,1.);}"));
    glAttachShader(p,compile(GL_FRAGMENT_SHADER,"precision mediump float; uniform vec3 color; void main(){gl_FragColor=vec4(color,1.);}"));
    glBindAttribLocation(p,0,"pos");
    glLinkProgram(p);
    GLint linked=0;
    glGetProgramiv(p,GL_LINK_STATUS,&linked);
    CHECK(linked);
    glUseProgram(p);
    glViewport(0,0,64,64);
    glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,xy);
    glEnableVertexAttribArray(0);
    GLint color=glGetUniformLocation(p,"color");
    CHECK(color>=0);
    glClearColor(0,0,1,1);
    int frames=argc>1 ? atoi(argv[1]) : 120;
    CHECK(frames>0);
    for (int i=0;i<frames;++i) {
        uint8_t in[4]={0},out[4]={0};
        glClear(GL_COLOR_BUFFER_BIT);
        glUniform3f(color,(i&1)==0,i&1,0);
        glDrawArrays(GL_TRIANGLES,0,3);
        glReadPixels(8,8,1,1,GL_RGBA,GL_UNSIGNED_BYTE,in);
        glReadPixels(55,55,1,1,GL_RGBA,GL_UNSIGNED_BYTE,out);
        CHECK(glGetError()==GL_NO_ERROR);
        CHECK(in[i&1]>250 && in[1-(i&1)]<5 && in[2]<5 && out[2]>250 && out[0]<5 && out[1]<5);
    }
    printf("pixel_checks=PASS frames=%d\n",frames);
    int software=strstr(renderer,"llvmpipe") || strstr(renderer,"softpipe") || strstr(renderer,"lavapipe");
    eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    eglDestroySurface(d,s); eglDestroyContext(d,ctx); eglTerminate(d);
    return software ? 2 : 0;
}
