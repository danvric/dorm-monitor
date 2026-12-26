'use strict';

const http = require('node:http');
const crypto = require('node:crypto');
const tcb = require('@cloudbase/node-sdk');

const app = tcb.init({ env: tcb.SYMBOL_CURRENT_ENV });
const db = app.rdb();
const PORT = 9000;
const TABLE = 'dm_status';
const ALLOWED = new Set(['quiet', 'speech', 'loud', 'noise', 'unavailable']);

function equalSecret(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || !a || !b) return false;
  const x = Buffer.from(a);
  const y = Buffer.from(b);
  return x.length === y.length && crypto.timingSafeEqual(x, y);
}

function reply(res, code, body) {
  res.writeHead(code, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, X-DM-Token'
  });
  res.end(JSON.stringify(body));
}

function showPage(res) {
  res.writeHead(200, {
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'no-store'
  });
  res.end(`<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#111827">
<title>DormMonitor</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#111827;color:#e5e7eb;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;min-height:100vh;display:grid;place-items:center;padding:20px}
main{width:min(100%,440px);background:#1f2937;border:1px solid #374151;border-radius:20px;padding:26px;box-shadow:0 18px 60px #0005}
h1{font-size:23px;margin:0 0 8px}#state{font-size:30px;font-weight:700;margin:28px 0 8px}#detail,.muted{color:#9ca3af;font-size:14px;line-height:1.6}
input{width:100%;padding:13px;border-radius:10px;border:1px solid #4b5563;background:#111827;color:#fff;margin:16px 0 10px}
button{padding:12px 16px;border:0;border-radius:10px;background:#d1d5db;color:#111827;font-weight:700}
.row{display:flex;justify-content:space-between;gap:12px;margin-top:22px;padding-top:16px;border-top:1px solid #374151;font-size:13px;color:#9ca3af}
</style></head>
<body><main>
<h1>DormMonitor</h1><div class="muted">宿舍即時環境狀態</div>
<div id="state">等待連線</div><div id="detail">輸入手機讀取密鑰以查看狀態。</div>
<input id="key" type="password" autocomplete="off" placeholder="手機讀取密鑰">
<button id="save">連線</button>
<div class="row"><span>最後更新</span><span id="time">—</span></div>
<div class="row"><span>安靜時長</span><span id="quiet">—</span></div>
</main>
<script>
const $=id=>document.getElementById(id);
const saved=localStorage.getItem('dm_read_key')||'';
$('key').value=saved;
function fmt(sec){sec=Math.max(0,Math.floor(sec));return String(Math.floor(sec/60)).padStart(2,'0')+':'+String(sec%60).padStart(2,'0')}
function paint(text,detail){$('state').textContent=text;$('detail').textContent=detail}
async function poll(){
 const key=$('key').value.trim();
 if(!key){paint('等待連線','輸入手機讀取密鑰以查看狀態。');return}
 try{
  const r=await fetch(location.pathname,{headers:{'X-DM-Token':key},cache:'no-store'});
  if(!r.ok)throw new Error(r.status===401?'密鑰錯誤':'HTTP '+r.status);
  const j=await r.json();const x=j.status;
  if(!x){paint('尚無資料','宿舍電腦尚未成功上傳狀態。');return}
  const age=Math.max(0,Date.now()-new Date(x.updated_at).getTime());
  $('time').textContent=new Date(x.updated_at).toLocaleTimeString();
  if(!Number.isFinite(age)||age>150000){paint('設備離線','最後心跳已超過 2 分 30 秒。');$('quiet').textContent='—';return}
  const q=x.state==='quiet'?Number(x.quiet_seconds)+age/1000:0;
  $('quiet').textContent=x.state==='quiet'?fmt(q):'計時已重置';
  const labels={quiet:q>=300?'可以回宿舍':'安靜觀察中',speech:'有人聲（一般音量）',loud:'吵鬧（疑似喊叫）',noise:'有較大聲音',unavailable:'無法判斷'};
  const details={quiet:q>=300?'已連續安靜至少 5 分鐘。':'正在累積安靜時間，滿 5 分鐘後提示。',speech:'檢測到一般人聲。',loud:'檢測到持續高音量人聲。',noise:'檢測到明顯聲音。',unavailable:'本機分析目前不可用。'};
  paint(labels[x.state]||'未知狀態',details[x.state]||'');
 }catch(e){paint('連線中斷',e.message);$('time').textContent='—'}
}
$('save').addEventListener('click',()=>{localStorage.setItem('dm_read_key',$('key').value.trim());poll()});
poll();setInterval(poll,15000);
</script></body></html>`);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let raw = '';
    req.on('data', chunk => {
      raw += chunk;
      if (raw.length > 4096) {
        reject(new Error('body_too_large'));
        req.destroy();
      }
    });
    req.on('end', () => {
      try {
        resolve(JSON.parse(raw || '{}'));
      } catch {
        reject(new Error('invalid_json'));
      }
    });
    req.on('error', reject);
  });
}

async function route(req, res) {
  if (req.method === 'OPTIONS') return reply(res, 204, {});
  const url = new URL(req.url, 'http://localhost');

  if (req.method === 'GET' && (url.pathname === '/dm' || url.pathname === '/')) {
    if (!req.headers['x-dm-token']) return showPage(res);
    if (!equalSecret(req.headers['x-dm-token'], process.env.DM_READ_KEY)) {
      return reply(res, 401, { ok: false, error: 'unauthorized' });
    }
    const { data, error } = await db
      .from(TABLE)
      .select('id,state,quiet_seconds,updated_at,client_time')
      .eq('id', 1)
      .limit(1);
    if (error) throw error;
    return reply(res, 200, { ok: true, status: data && data[0] ? data[0] : null });
  }

  if (req.method === 'POST' && (url.pathname === '/dm' || url.pathname === '/')) {
    if (!equalSecret(req.headers['x-dm-token'], process.env.DM_WRITE_KEY)) {
      return reply(res, 401, { ok: false, error: 'unauthorized' });
    }
    const body = await readBody(req);
    if (!ALLOWED.has(body.state)) {
      return reply(res, 400, { ok: false, error: 'invalid_state' });
    }
    const quiet = Number(body.quiet_seconds);
    if (!Number.isFinite(quiet) || quiet < 0 || quiet > 86400) {
      return reply(res, 400, { ok: false, error: 'invalid_quiet_seconds' });
    }
    const clientTime = typeof body.client_time === 'string'
      ? body.client_time.slice(0, 40)
      : null;
    const row = {
      id: 1,
      state: body.state,
      quiet_seconds: Math.floor(quiet),
      client_time: clientTime,
      updated_at: new Date().toISOString()
    };
    const { error } = await db.from(TABLE).upsert(row);
    if (error) throw error;
    return reply(res, 200, { ok: true, updated_at: row.updated_at });
  }

  return reply(res, 404, { ok: false, error: 'not_found' });
}

const server = http.createServer((req, res) => {
  route(req, res).catch(err => {
    console.error('DormMonitor API error:', err && err.message ? err.message : err);
    if (!res.headersSent) reply(res, 500, { ok: false, error: 'server_error' });
    else res.end();
  });
});

server.listen(PORT, '0.0.0.0', () => {
  console.log('DormMonitor API listening on', PORT);
});
