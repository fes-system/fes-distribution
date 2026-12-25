#include <stdio.h>
#include <stdlib.h>
#define SEC2
#include "prog.c"
int main(int c,char**v){ static struct work w; int n=atoi(v[1]); printf("static const u32 want[]={"); for(int i=0;i<n;i++) printf("%s0x%08xu",i?",":"",run(&w,0x1234567u+i*0x9E3779B9u)); printf("};\n"); return 0; }
