#include "uberdemotools.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cerrno>
#include <climits>
#include <cstdint>
static bool number(const char* text, int& out) {
 char* end; errno=0; long n=strtol(text,&end,10);
 if(errno || end==text || *end || n<0 || n>INT_MAX) return false;
 out=(int)n; return true;
}

// Decode actual snapshot times for frame-preservation verification; no player data.
static int frames(const char* file) {
 FILE* f=fopen(file,"rb"); if(!f) return 6;
 if(udtInitLibrary()!=udtErrorCode::None) {fclose(f);return 3;}
 udtCuContext* ctx=udtCuCreateContext();
 if(!ctx || udtCuStartParsing(ctx,udtProtocol::Dm91)!=udtErrorCode::None) {fclose(f);return 4;}
 unsigned char buffer[1024*1024]; int state=-1, rc=7;
 for(;;) {
   int32_t header[2]; if(fread(header,sizeof(header),1,f)!=1) break;
   if(header[0]==-1 && header[1]==-1) {rc=(fgetc(f)==EOF && state>=0)?0:7;break;}
   if(header[1]<=0 || (uint32_t)header[1]>sizeof(buffer) || fread(buffer,header[1],1,f)!=1) break;
   udtCuMessageInput input={}; input.Buffer=buffer;input.MessageSequence=header[0];input.BufferByteCount=header[1];
   udtCuMessageOutput output={};u32 more=0;
   if(udtCuParseMessage(ctx,&output,&more,&input)!=udtErrorCode::None || !more) break;
   if(output.IsGameState && output.GameStateOrSnapshot.GameState) ++state;
   else if(output.GameStateOrSnapshot.Snapshot) {
      if(state<0) break;
      printf("%d %d %ld\n",state,output.GameStateOrSnapshot.Snapshot->ServerTimeMs,ftell(f));
   }
 }
 udtCuDestroyContext(ctx);udtShutDownLibrary();fclose(f);return rc;
}

int main(int argc,char**argv) {
 if(argc==3 && !strcmp(argv[1],"--frames")) return frames(argv[2]);
 if(argc!=6) {fprintf(stderr,"usage: cut-ms input output gamestate-index start-ms end-ms\n");return 2;}
 int gi,start,end;
 if(!number(argv[3],gi)||!number(argv[4],start)||!number(argv[5],end)||end<=start) return 2;
 if(udtInitLibrary()!=udtErrorCode::None) return 3;
 udtParseArg arg={}; udtCut cut={}; udtCutByTimeArg cuts={};
 cut.FilePath=argv[2]; cut.GameStateIndex=gi; cut.StartTimeMs=start; cut.EndTimeMs=end;
 cuts.Cuts=&cut; cuts.CutCount=1;
 udtParserContext* ctx=udtCreateContext();
 if(!ctx) {udtShutDownLibrary();return 4;}
 const int result=udtCutDemoFileByTime(ctx,&arg,&cuts,argv[1]);
 udtDestroyContext(ctx); udtShutDownLibrary();
 if(result!=udtErrorCode::None) {fprintf(stderr,"UDT cutter error %d\n",result); return 5;}
 return 0;
}
