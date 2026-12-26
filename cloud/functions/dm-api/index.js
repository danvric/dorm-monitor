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

  if (req.method === 'GET' && url.pathname === '/dm') {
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

  if (req.method === 'POST' && url.pathname === '/dm') {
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
