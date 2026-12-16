import { defineConfig, devices } from '@playwright/test';
const python=process.env.CODEPULSE_PYTHON||(process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
const production=process.env.CODEPULSE_E2E_PRODUCTION==='1';
const runtime=process.env.CODEPULSE_E2E_RUNTIME==='1';
const existing=process.env.CODEPULSE_E2E_EXISTING==='1';
const authState=process.env.CODEPULSE_AUTH_STORAGE_STATE;
const testDatabase=`sqlite:///./.codepulse/e2e-${runtime?'runtime':'platform'}-${process.pid}.db`;
const apiPort=8010;
export default defineConfig({
 testDir:'./tests/e2e',testMatch:runtime?'**/runtime.spec.ts':['**/platform.spec.ts','**/focused-workspace.spec.ts','**/redesign-final.spec.ts'],timeout:runtime?300000:90000,expect:{timeout:15000},fullyParallel:false,workers:1,
 reporter:[['list'],['html',{open:'never'}]],use:{baseURL:existing?'http://127.0.0.1:3000':'http://127.0.0.1:3010',storageState:authState || undefined,trace:'retain-on-failure',screenshot:'only-on-failure'},
 projects:[{name:'chromium',use:{...devices['Desktop Chrome'],viewport:{width:1440,height:1000}}}],
 webServer:existing?[]:[
  {command:`"${python}" -m uvicorn codepulse.api:app --host 127.0.0.1 --port ${apiPort}`,url:`http://127.0.0.1:${apiPort}/api/health`,reuseExistingServer:false,timeout:60000,
   env:{CODEPULSE_ENV:'development',CODEPULSE_DATABASE_URL:testDatabase,CODEPULSE_ALLOWED_ORIGINS:'http://127.0.0.1:3010',
        CODEPULSE_OLLAMA_MODEL:runtime?(process.env.CODEPULSE_OLLAMA_MODEL||'qwen2.5-coder:1.5b-instruct-q4_K_M'):'',
        CODEPULSE_REDIS_URL:runtime?'redis://127.0.0.1:6379/14':'',CODEPULSE_EMBEDDING_MODEL:runtime?(process.env.CODEPULSE_EMBEDDING_MODEL||''):'',
        CODEPULSE_DOCKER_BACKEND:runtime?'wsl':'native',CODEPULSE_SANDBOX_VALIDATED:runtime?'1':'0',CODEPULSE_RUNNER_IMAGE:runtime?(process.env.CODEPULSE_RUNNER_IMAGE||''):''}},
  {command:production?'node scripts/start-e2e-frontend.mjs':'npm run dev -- --port 3010',url:'http://127.0.0.1:3010',reuseExistingServer:false,timeout:180000,env:{CODEPULSE_API_URL:`http://127.0.0.1:${apiPort}`,NEXT_PUBLIC_GA_MEASUREMENT_ID:process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID||'',NEXT_PUBLIC_CLARITY_PROJECT_ID:process.env.NEXT_PUBLIC_CLARITY_PROJECT_ID||'',NEXT_TELEMETRY_DISABLED:'1',NODE_OPTIONS:process.env.NODE_OPTIONS||'--max-old-space-size=1536'}}
 ]
});
