// HTTP サーバー。/api/〈機能名〉への POST と、画面のファイルだけを返す
import http from 'node:http';
import https from 'node:https';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { randomBytes, createHash, scrypt } from 'node:crypto';
import { gzipSync } from 'node:zlib';
import { extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createService } from '../core/service.js';

const WEB = fileURLToPath(new URL('../web/', import.meta.url));
const TYPE = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp', '.bin': 'application/octet-stream', '.webmanifest': 'application/manifest+json' };
const HEAD = {
  'Content-Security-Policy': "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cross-Origin-Opener-Policy': 'same-origin', 'Permissions-Policy': 'camera=(), microphone=(), geolocation=()'
};
export const crypto = {
  id: n => randomBytes(n).toString('hex'), sha: t => createHash('sha256').update(String(t)).digest('hex'),
  hash: (pw, salt) => new Promise((ok, ng) => scrypt(pw.normalize('NFKC'), salt, 32, { N: 16384, r: 8, p: 1 }, (e, k) => (e ? ng(e) : ok(k.toString('hex')))))
};

function files() {
  const m = new Map(), walk = d => { for (const f of readdirSync(join(WEB, d))) { const p = d ? `${d}/${f}` : f; if (statSync(join(WEB, p)).isDirectory()) walk(p); else { const b = readFileSync(join(WEB, p)), t = TYPE[extname(f)]; if (t) m.set('/' + p, { b, t, z: /png|webp/.test(t) ? null : gzipSync(b), tag: `"${createHash('sha1').update(b).digest('hex').slice(0, 16)}"` }); } } };
  walk(''); m.set('/', m.get('/index.html')); return m;
}

export function createApp({ content, store, config = {}, now, dev = false, trustProxy = false, tls = null }) {
  const svc = createService({ content, store, now, ...crypto, config }); let F = files();
  const send = (res, code, body, h = {}) => { const b = Buffer.from(JSON.stringify(body)); res.writeHead(code, { ...HEAD, 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...h }); res.end(b); };
  const cookie = (tok, req, days) => `kqa=${tok}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${days * 86400}${tls || (trustProxy && req.headers['x-forwarded-proto'] === 'https') ? '; Secure' : ''}`;
  async function handle(req, res) {
    const path = req.url.split('?')[0];
    if (path.startsWith('/api/')) {
      if (req.method !== 'POST' || req.headers['x-kqa'] !== '1' || !String(req.headers['content-type']).startsWith('application/json')) return send(res, 405, { error: 'できない操作です' });
      let n = 0; const bufs = []; for await (const c of req) { n += c.length; if (n > 65536) return send(res, 413, { error: '送る内容が大きすぎます' }, { Connection: 'close' }); bufs.push(c); }
      let args; try { args = n ? JSON.parse(Buffer.concat(bufs)) : {}; } catch { return send(res, 400, { error: '送った内容を読めませんでした' }); }
      const method = path.slice(5), token = /(?:^|;\s*)kqa=([0-9a-f]{64})/.exec(req.headers.cookie || '')?.[1], ip = (trustProxy && String(req.headers['x-forwarded-for'] || '').split(',')[0].trim()) || req.socket.remoteAddress || '';
      try {
        const out = await svc.call(method, args, { token, ip });
        if (out?.token) return send(res, 200, { user: out.user }, { 'Set-Cookie': cookie(out.token, req, svc.cfg.sessionDays) });
        return send(res, 200, out, method === 'logout' ? { 'Set-Cookie': cookie('', req, 0) } : {});
      } catch (e) {
        if (e.user) return send(res, e.code || 400, { error: e.message });
        console.error(new Date().toISOString(), method, e.stack); return send(res, 500, { error: '処理中に問題が起きました。もう一度お試しください' });
      }
    }
    if (!['GET', 'HEAD'].includes(req.method)) return send(res, 405, { error: 'できない操作です' });
    if (dev) F = files(); const f = F.get(path); if (!f) { res.writeHead(404, { ...HEAD, 'Content-Type': 'text/plain; charset=utf-8' }); return res.end('見つかりません'); }
    const h = { ...HEAD, 'Content-Type': f.t, ETag: f.tag, 'Cache-Control': 'no-cache', Vary: 'Accept-Encoding' }; if (req.headers['if-none-match'] === f.tag) { res.writeHead(304, h); return res.end(); }
    const z = f.z && /\bgzip\b/.test(req.headers['accept-encoding'] || ''), b = z ? f.z : f.b; if (z) h['Content-Encoding'] = 'gzip'; h['Content-Length'] = b.length; res.writeHead(200, h); res.end(req.method === 'HEAD' ? undefined : b);
  }
  const on = (req, res) => handle(req, res).catch(e => { console.error(e); if (!res.headersSent) send(res, 500, { error: '処理中に問題が起きました' }); else res.destroy(); });
  const server = tls ? https.createServer(tls, on) : http.createServer(on); server.requestTimeout = 20e3; server.headersTimeout = 10e3; server.maxHeadersCount = 60;
  return { server, svc };
}
