// Included by hasp_http.cpp after authentication helpers and before httpSetup.
#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)
#include "poster_sd.h"
#include <mbedtls/sha256.h>
static File sdUpload;
static String sdUploadPath;
static int sdUploadError = 0;
static bool sdPathValid(const String& path) {
    if(path.length()>190 || path.indexOf("..")>=0 || path.indexOf('\\')>=0) return false;
    int last = path.lastIndexOf('/'); String folder=path.substring(0,last);
    if(folder!="/poster" && folder!="/poster/movies" && folder!="/poster/tv" && folder!="/poster/music" && folder!="/poster/screensaver") return false;
    String name=path.substring(last+1); if(!name.length()) return false;
    for(unsigned i=0;i<name.length();i++) { char c=name[i]; if(!(c>='a'&&c<='z') && !(c>='0'&&c<='9') && c!='-' && c!='.' && c!='_') return false; }
    return name.endsWith(".png") || name.endsWith(".json") || name.endsWith(".tmp");
}
static String sdHash(File& file) {
    mbedtls_sha256_context context; mbedtls_sha256_init(&context); mbedtls_sha256_starts_ret(&context,0);
    uint8_t buffer[2048]; while(file.available()) { int n=file.read(buffer,sizeof(buffer)); if(n<=0) { mbedtls_sha256_free(&context); return ""; } mbedtls_sha256_update_ret(&context,buffer,n); }
    uint8_t hash[32]; mbedtls_sha256_finish_ret(&context,hash); mbedtls_sha256_free(&context);
    char hex[65]; for(int i=0;i<32;i++) sprintf(hex+2*i,"%02x",hash[i]); hex[64]=0; return String(hex);
}
static bool sdAvailable() {
    if(!http_is_authenticated()) return false;
    if(!posterSdMount()) { webServer.send(503,"application/json","{\"error\":\"SD missing or unmountable\"}"); return false; }
    return true;
}
static void sdRegisterHttp() {
    webServer.on("/sd/status",HTTP_GET,[](){
        if(!http_is_authenticated()) return;
        bool ready=posterSdMount();
        String body="{\"revision\":\"sd-v1\",\"render_ack\":1,\"mounted\":"+String(ready?"true":"false")+",\"total\":"+String((unsigned long long)(ready?SD.totalBytes():0))+",\"used\":"+String((unsigned long long)(ready?SD.usedBytes():0))+"}";
        webServer.send(200,"application/json",body);
    });
    webServer.on("/sd/list",HTTP_GET,[](){
        if(!sdAvailable()) return;
        String body="["; bool first=true;
        const char* dirs[]={"/poster","/poster/movies","/poster/tv","/poster/music","/poster/screensaver"};
        for(auto dir:dirs) {
            File d=SD.open(dir); if(!d) continue;
            for(File f=d.openNextFile();f;f=d.openNextFile()) {
                if(!f.isDirectory()) {
                    String path=String(dir)+"/"+f.name(); if(String(f.name()).startsWith("/")) path=f.name();
                    if(sdPathValid(path)) { if(!first) body+=","; first=false; body+="{\"path\":\""+path+"\",\"size\":"+String(f.size())+"}"; }
                }
                f.close();
            }
            d.close();
        }
        body+="]"; webServer.send(200,"application/json",body);
    });
    webServer.on("/sd/file",HTTP_GET,[](){
        if(!sdAvailable()) return; String path=webServer.arg("path");
        if(!sdPathValid(path)) { webServer.send(400,"text/plain","Invalid SD path"); return; }
        File f=SD.open(path,FILE_READ); if(!f) { webServer.send(404,"text/plain","Not found"); return; }
        webServer.streamFile(f,path.endsWith(".png")?"image/png":"application/json"); f.close();
    });
    webServer.on("/sd/file",HTTP_DELETE,[](){
        if(!sdAvailable()) return; String path=webServer.arg("path");
        if(!sdPathValid(path)) { webServer.send(400,"text/plain","Invalid SD path"); return; }
        if(!SD.exists(path)) { webServer.send(200,"text/plain","OK"); return; }
        webServer.send(SD.remove(path)?200:507,"text/plain","Deleted");
    });
    webServer.on("/sd/file",HTTP_POST,[](){
        if(!http_is_authenticated()) return;
        webServer.send(sdUploadError?sdUploadError:200,"text/plain",sdUploadError?"SD upload failed":"Upload OK");
    },[](){
        HTTPUpload& u=webServer.upload();
        if(u.status==UPLOAD_FILE_START) {
            sdUpload.close(); sdUploadError=0; sdUploadPath=u.filename;
            if(!http_is_authenticated()) { sdUploadError=401; return; }
            if(!posterSdMount()) { sdUploadError=503; return; }
            if(!sdPathValid(sdUploadPath) || !sdUploadPath.endsWith(".tmp")) { sdUploadError=400; return; }
            sdUpload=SD.open(sdUploadPath,FILE_WRITE); if(!sdUpload) sdUploadError=507;
        } else if(u.status==UPLOAD_FILE_WRITE && !sdUploadError) {
            uint64_t limit=SD.totalBytes()*8/10;
            if(u.totalSize+u.currentSize>2*1024*1024 || SD.usedBytes()+u.currentSize>limit || sdUpload.write(u.buf,u.currentSize)!=u.currentSize) sdUploadError=507;
        } else if(u.status==UPLOAD_FILE_END || u.status==UPLOAD_FILE_ABORTED) {
            if(u.status==UPLOAD_FILE_ABORTED) sdUploadError=400;
            sdUpload.flush(); sdUpload.close(); if(sdUploadError && sdPathValid(sdUploadPath)) SD.remove(sdUploadPath);
        }
    });
    webServer.on("/sd/commit",HTTP_POST,[](){
        if(!sdAvailable()) return;
        String from=webServer.arg("from"), to=webServer.arg("to"), expected=webServer.arg("sha256");
        if(!sdPathValid(from) || !sdPathValid(to) || !from.endsWith(".tmp") || to.endsWith(".tmp") || expected.length()!=64) { webServer.send(400,"text/plain","Invalid commit"); return; }
        File f=SD.open(from,FILE_READ); if(!f) { webServer.send(404,"text/plain","Missing upload"); return; }
        bool valid=sdHash(f)==expected; f.close();
        if(!valid) { SD.remove(from); webServer.send(422,"text/plain","Digest mismatch"); return; }
        // New artwork names are immutable. Journal index replacement because FAT
        // cannot guarantee a power-loss-safe overwrite of an existing filename.
        String previous = to + ".previous.json";
        bool replacing = SD.exists(to);
        if(replacing) {
            if(!to.endsWith(".json")) { SD.remove(from); webServer.send(409,"text/plain","Immutable artwork exists"); return; }
            if(SD.exists(previous) && !SD.remove(previous)) { webServer.send(507,"text/plain","Journal cleanup failed"); return; }
            if(!SD.rename(to,previous)) { webServer.send(507,"text/plain","Journal rename failed"); return; }
        }
        if(!SD.rename(from,to)) {
            if(replacing) SD.rename(previous,to);
            webServer.send(507,"text/plain","Rename failed"); return;
        }
        webServer.send(200,"text/plain","Committed");
    });
}
#endif
