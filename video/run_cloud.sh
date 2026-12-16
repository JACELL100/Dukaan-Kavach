#!/usr/bin/env bash
# Runs inside the Codespace: starts API + web (dev-auth on, real Supabase), records the walkthrough, builds the MP4.
set -e
pkill -f "uvicorn app.main" || true
. ~/vv2/bin/activate
R=/workspaces/Dukaan-Kavach
cd $R/apps/api
export DEV_AUTH=1 CORS_ORIGINS=http://localhost:3000
PYTHONPATH=$R/apps/api python $R/video/prep.py
pgrep -f "uvicorn app.main" >/dev/null || (nohup uvicorn app.main:app --port 8000 > ~/api.log 2>&1 &)
cd $R/apps/web
if [ ! -d .next ]; then NEXT_PUBLIC_DEV_AUTH=1 NEXT_PUBLIC_API_URL=http://localhost:8000 npm run build > ~/webbuild.log 2>&1; fi
pgrep -f "next start" >/dev/null || (nohup npx next start -p 3000 > ~/web.log 2>&1 &)
for i in $(seq 1 40); do curl -s localhost:8000/health >/dev/null && curl -s -o /dev/null localhost:3000 && break; sleep 3; done
cd $R/video && rm -rf out/video out/screen.webm && python make_audio.py && python record.py && python build.py
