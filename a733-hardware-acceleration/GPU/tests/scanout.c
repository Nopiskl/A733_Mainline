/* Read a single linear ABGR2101010 test framebuffer. Never change KMS state. */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <drm.h>
#include <drm_mode.h>
#define TRY(e) do { if ((e)<0) { perror(#e); return 1; } } while(0)
int main(int argc, char **argv) {
    if (argc!=2) return 2;
    int fd=open("/dev/dri/by-path/platform-display-engine-card", O_RDWR|O_CLOEXEC);
    TRY(fd);
    struct drm_mode_fb_cmd2 fb = {.fb_id=strtoul(argv[1],NULL,10)};
    TRY(ioctl(fd,DRM_IOCTL_MODE_GETFB2,&fb));
    if(fb.width!=1920 || fb.height!=1080 || fb.pixel_format!=0x30334241 ||
       fb.modifier[0]!=0 || fb.offsets[0]!=0 || fb.pitches[0]!=fb.width*4 || !fb.handles[0]) return 3;
    struct drm_mode_map_dumb m = {.handle=fb.handles[0]};
    TRY(ioctl(fd,DRM_IOCTL_MODE_MAP_DUMB,&m));
    size_t len=(size_t)fb.pitches[0]*fb.height;
    const uint32_t *p=mmap(NULL,len,PROT_READ,MAP_SHARED,fd,m.offset);
    if(p==MAP_FAILED) { perror("mmap"); return 4; }
    /* Write sRGB channels as RGB8 for a portable screenshot. */
    unsigned char *pixels=malloc(fb.width*fb.height*3);
    if (!pixels) return 5;
    for(size_t i=0;i<fb.width*fb.height;i++) {
        uint32_t v=p[i];
        pixels[3*i]=(v>>2)&255; pixels[3*i+1]=(v>>12)&255; pixels[3*i+2]=(v>>22)&255;
    }
    munmap((void*)p,len);
    close(fd);
    return fwrite(pixels,3,fb.width*fb.height,stdout)!=fb.width*fb.height;
}
