/* Encode the unmodified RGB8 scanout as PNG. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <arpa/inet.h>
#include <zlib.h>
#define W 1920
#define H 1080
static unsigned char lines[H][1+3*W];
static void chunk(const char type[4], const unsigned char *data, uint32_t len) {
    uint32_t size=htonl(len);
    uint32_t crc=crc32(0,(const Bytef *)type,4);
    if (len) crc=crc32(crc,data,len);
    crc=htonl(crc);
    fwrite(&size,1,4,stdout); fwrite(type,1,4,stdout);
    if (len) fwrite(data,1,len,stdout);
    fwrite(&crc,1,4,stdout);
}
int main(void) {
    for(unsigned y=0;y<H;y++)
        if(fread(lines[y]+1,1,3*W,stdin)!=3*W) return 1;
    const unsigned char hdr[13]={0,0,W>>8,W&255,0,0,H>>8,H&255,8,2,0,0,0};
    uLongf len=compressBound(sizeof lines);
    unsigned char *data=malloc(len);
    if(!data || compress2(data,&len,(const Bytef *)lines,sizeof lines,5)!=Z_OK) return 2;
    fwrite("\x89PNG\r\n\032\n",1,8,stdout);
    chunk("IHDR",hdr,sizeof hdr); chunk("IDAT",data,len); chunk("IEND",NULL,0);
    free(data);
    return fflush(stdout)!=0;
}
