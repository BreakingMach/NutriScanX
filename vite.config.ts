import { defineConfig, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
const localProxy:ProxyOptions={
  target:"http://127.0.0.1:8176",
  configure(proxy){
    proxy.on("proxyReq",req=>{
      for(const name of req.getHeaderNames()){
        if(/^(forwarded$|x-forwarded-|x-real-ip$|x-nutrilens-)/i.test(name)) req.removeHeader(name)
      }
    })
  }
}
const proxy={"^/api/":localProxy}
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {host:"127.0.0.1",proxy,fs:{strict:true,deny:[
    "**/backend/**","**/.env*","**/*.env*","**/.git/**","**/private/**","**/secrets/**",
    "**/*.{pem,key,p12,pfx,jks,db,sqlite*,secrets,crt}","**/*credentials*.json","**/*service*account*.json"
  ]}},
  preview: {host:"127.0.0.1",proxy},
});
