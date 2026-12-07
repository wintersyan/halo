// 当前脚本来自于 http://script.345yun.cn 脚本库下载！
// 当前脚本来自于 http://2.345yun.cn 脚本库下载！
// 当前脚本来自于 http://2.345yun.cc 脚本库下载！
// 脚本库官方QQ群1群: 429274456
// 脚本库官方QQ群2群: 1077801222
// 脚本库官方QQ群3群: 433030897
// 脚本库中的所有脚本文件均来自热心网友上传和互联网收集。
// 脚本库仅提供文件上传和下载服务，不提供脚本文件的审核。
// 您在使用脚本库下载的脚本时自行检查判断风险。
// 所涉及到的 账号安全、数据泄露、设备故障、软件违规封禁、财产损失等问题及法律风险，与脚本库无关！均由开发者、上传者、使用者自行承担。

#!/usr/bin/env node
/**
 * ============================================================================
 * 生肖传说（h5.haximate.xyz）· 每日签到 + 广告领钻石
 * ----------------------------------------------------------------------------
 * 生肖传说入口地址:http://h5.haximate.xyz/user/reg/u/127498.html
 *
 * 一、签到流程
 *   1. GET  /user/qd                签到页面，内含「立即签到」按钮
 *   2. （前端）canvas 生成 4 位数字图片验证码，JS 内比对
 *   3. GET  /user/newsignup         真正签到
 *        -> alert('签到成功！奖励0.1充值钻石'); location='/user/qd.html'
 *        -> alert('今日已签到，请明天再来！');   location='javascript:history.back(-1)'
 *   4. GET  /user/signin_list       签到记录，可反查当天是否已签
 *
 *   ★ 关键：验证码是**前端 canvas 本地生成**，drawCode() 随机出 4 位数字画到
 *     canvas 上，点击确认时用 if(val === captchaCode) 在 JS 里比对。
 *     服务端 /user/newsignup 完全不校验验证码，也没有任何验证码图片接口
 *     （/user/captcha、/captcha.php 等均 404）。
 *     所以脚本默认跳过验证码直接签到。
 *     若站点日后改成服务端图片验证码，设 HA_CAPTCHA_MODE=ocr + HA_CAPTCHA_URL 即可自动 OCR。
 *
 * 二、广告领奖流程
 *   1. POST /user/login             username=手机号 & pwd=密码
 *   2. GET  /index/index.html       解析 uid、充值钻石余额
 *   3. GET  /qd_sign.php?uid=xx     广告菜单（0.08 钻石/次，每日约 1.0）
 *   4. GET  /ad_reward.php?uid=xx   领奖，返回 reward / cz_balance / today_count
 *   5. GET  /ad_log.php?uid=xx      今日观看次数 / 今日获得钻石
 *   ★ ad_reward.php 只校验 uid，不校验登录态；但服务端约 60s 才真入账一次，
 *     冷却期内返回 code=1 但余额不变（假成功）→ 必须以 today_count 增长判成功。
 *
 * 三、ddddocr 在线识别（默认 http://1.2.3.1:7777目前用不上。）
 *   POST /classification  {"image":"<base64>"} -> {"result":"5260"}
 *   POST /capcode         {"slidingImage":"<b64>","slidingImage2":"<b64>","type":"match"} -> 滑块
 *   其他：/detection /calculate /slideComparison /crop /select
 *   注：接口要 JSON + base64，不接受 multipart/form-data。
 *
 * ============================================================================
 * 环境变量
 *   HA_ACCOUNT       账号，格式「手机号#密码」（必填）
 *                    多账号用 & 或换行分隔，例如：
 *                      13800138000#pwd1&13900139000#pwd2
 *   HA_TASK          all | signin | ad，默认 all
 *   HA_SIGN_WAIT     签到页打开后停留毫秒，默认 2200
 *   HA_TYPE_MIN      模拟键入验证码的单字间隔下限毫秒，默认 180
 *   HA_TYPE_MAX      模拟键入验证码的单字间隔上限毫秒，默认 420
 *   HA_UID           用户 uid，留空自动解析
 *   HA_MAX_TIMES     广告最多领取次数，默认 12
 *   HA_INTERVAL      广告间隔毫秒，默认 62000
 *   HA_BASE          站点，默认 http://h5.haximate.xyz
 *   HA_DDDD_URL      ddddocr 服务，默认 http://221.224.163.211:7777
 *   HA_CAPTCHA_MODE  mock | skip | ocr，默认 mock（模拟输入验证码）
 *   HA_CAPTCHA_URL   配合 ocr，服务端验证码图片地址（该站无，故默认空）
 *   HA_USERNAME      兼容旧写法，与 HA_PASSWORD 搭配可替代 HA_ACCOUNT
 *   HA_PASSWORD
 *   HA_DRY_RUN       =1 只检查不执行
 *   HA_DEBUG         =1 详细日志
 *
 * 命令行
 *   node haximate_ad_reward.js                   # 签到 + 广告
 *   node haximate_ad_reward.js --only=signin     # 只签到
 *   node haximate_ad_reward.js --ocr=a.png       # 单独测 ddddocr
 *   node haximate_ad_reward.js --dry-run         # 只登录/检查，不真正签到或领奖
 *
 * 零依赖，仅用 Node 内置模块。
 * ⚠️ 仅供协议分析与个人学习，自动化可能违反平台协议，后果自负。
 * ============================================================================
 */

'use strict';

const http = require('http');
const https = require('https');
const querystring = require('querystring');
const { URL } = require('url');
const fs = require('fs');
const path = require('path');

/* ================================ 配置 ================================= */

const ARGV = parseArgv(process.argv.slice(2));

const CONFIG = {
  base: (process.env.HA_BASE || 'http://h5.haximate.xyz').replace(/\/+$/, ''),
  account: (process.env.HA_ACCOUNT || '').trim(),
  uid: (process.env.HA_UID || '').trim(),
  task: (ARGV.only || process.env.HA_TASK || 'all').toLowerCase(),
  maxTimes: toInt(process.env.HA_MAX_TIMES, 12),
  // 广告间隔不得小于 5s，避免把 HA_INTERVAL 误设成 0 造成高频请求
  intervalMs: Math.max(5000, toInt(process.env.HA_INTERVAL, 62000)),
  signWait: toInt(process.env.HA_SIGN_WAIT, 2200),
  typeMin: toInt(process.env.HA_TYPE_MIN, 180),
  typeMax: toInt(process.env.HA_TYPE_MAX, 420),
  timeoutMs: toInt(process.env.HA_TIMEOUT, 20000),
  dryRun: process.env.HA_DRY_RUN === '1' || ARGV['dry-run'] === true,
  debug: process.env.HA_DEBUG === '1',
  ua:
    process.env.HA_UA ||
    'Mozilla/5.0 (Linux; Android 10; M2007J17C Build/QKQ1.200628.002; wv) ' +
      'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/87.0.4280.101 ' +
      'Mobile Safari/537.36  XiaoMi/MiuiBrowser/10.8.1 LT-APP/48/101/YM-RT/',
  appPackage: process.env.HA_APP_PKG || 'com.wdit.shrmtfx.sx.cs',

  // ddddocr
  ddddUrl: (process.env.HA_DDDD_URL || 'http://221.224.163.211:7777').replace(/\/+$/, ''),
  captchaMode: (process.env.HA_CAPTCHA_MODE || 'mock').toLowerCase(),
  captchaUrl: (process.env.HA_CAPTCHA_URL || '').trim(),
};

const REWARD_PER_AD = 0.08;
const REWARD_PER_SIGN = 0.1;

function parseArgv(args) {
  const out = {};
  for (const a of args) {
    const m = /^--([^=]+)(?:=(.*))?$/.exec(a);
    if (m) out[m[1]] = m[2] === undefined ? true : m[2];
    else if (!out._) out._ = a;
  }
  return out;
}

function toInt(v, def) {
  if (v === undefined || v === null || String(v).trim() === '') return def;
  const n = parseInt(v, 10);
  return Number.isFinite(n) && n >= 0 ? n : def;
}

/* ================================ 日志 ================================= */

function ts() {
  const d = new Date();
  const p = (n, l = 2) => String(n).padStart(l, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(
    d.getMinutes()
  )}:${p(d.getSeconds())}`;
}

const log = {
  info: (...a) => console.log(`[${ts()}] [INFO ]`, ...a),
  ok: (...a) => console.log(`[${ts()}] [ OK  ]`, ...a),
  warn: (...a) => console.log(`[${ts()}] [WARN ]`, ...a),
  error: (...a) => console.error(`[${ts()}] [ERROR]`, ...a),
  debug: (...a) => CONFIG.debug && console.log(`[${ts()}] [DEBUG]`, ...a),
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ============================= Cookie 容器 ============================= */

class CookieJar {
  constructor() {
    this.cookies = new Map();
  }

  setFromHeaders(setCookie) {
    if (!setCookie) return;
    const list = Array.isArray(setCookie) ? setCookie : [setCookie];
    for (const raw of list) {
      const first = String(raw).split(';')[0].trim();
      const idx = first.indexOf('=');
      if (idx <= 0) continue;
      const name = first.slice(0, idx).trim();
      const value = first.slice(idx + 1).trim();
      if (/max-age=0|expires=thu,\s*01\s*jan\s*1970/i.test(String(raw))) {
        this.cookies.delete(name);
      } else {
        this.cookies.set(name, value);
      }
    }
  }

  toString() {
    return [...this.cookies.entries()].map(([k, v]) => `${k}=${v}`).join('; ');
  }

  get(name) {
    return this.cookies.get(name);
  }
}

/** 当前会话的 Cookie 容器，多账号时每个账号重建一次 */
let jar = new CookieJar();

function resetJar() {
  jar = new CookieJar();
}

/* =============================== HTTP ================================= */

function request(method, path, opt = {}) {
  const url = new URL(path, CONFIG.base + '/');
  const isHttps = url.protocol === 'https:';
  const lib = isHttps ? https : http;

  let body = '';
  const headers = {
    Host: url.host,
    'User-Agent': CONFIG.ua,
    Accept: 'application/json, text/javascript, */*; q=0.01',
    'Accept-Language': 'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
    Connection: 'keep-alive',
    ...(opt.headers || {}),
  };

  if (opt.form) {
    body = typeof opt.form === 'string' ? opt.form : querystring.stringify(opt.form);
    headers['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8';
    headers['Content-Length'] = Buffer.byteLength(body);
  }

  const cookie = jar.toString();
  if (cookie) headers.Cookie = cookie;

  return new Promise((resolve, reject) => {
    const req = lib.request(
      {
        protocol: url.protocol,
        hostname: url.hostname,
        port: url.port || (isHttps ? 443 : 80),
        path: url.pathname + url.search,
        method,
        headers,
        timeout: CONFIG.timeoutMs,
      },
      (res) => {
        jar.setFromHeaders(res.headers['set-cookie']);
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const buf = Buffer.concat(chunks);
          const text = buf.toString('utf8');
          log.debug(`${method} ${url.pathname}${url.search} -> ${res.statusCode} (${buf.length}B)`);
          resolve({ status: res.statusCode || 0, headers: res.headers, text, buffer: buf });
        });
      }
    );
    req.on('timeout', () => req.destroy(new Error(`请求超时(${CONFIG.timeoutMs}ms)`)));
    req.on('error', reject);
    if (body) req.write(body);
    req.end();
  });
}

function parseJson(text) {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

/* ============================ ddddocr 客户端 =========================== */

/**
 * 通用 JSON POST（ddddocr 服务只收 application/json + base64）
 */
function httpJson(urlStr, payload, timeoutMs = 30000) {
  const url = new URL(urlStr);
  const isHttps = url.protocol === 'https:';
  const lib = isHttps ? https : http;
  const data = Buffer.from(JSON.stringify(payload), 'utf8');

  return new Promise((resolve, reject) => {
    const req = lib.request(
      {
        protocol: url.protocol,
        hostname: url.hostname,
        port: url.port || (isHttps ? 443 : 80),
        path: url.pathname + url.search,
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Length': data.length,
          Accept: 'application/json',
        },
        timeout: timeoutMs,
      },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const text = Buffer.concat(chunks).toString('utf8');
          const json = parseJson(text);
          if (res.statusCode !== 200) {
            const msg = (json && (json.error || json.msg)) || text.slice(0, 200);
            return reject(new Error(`ddddocr HTTP ${res.statusCode}: ${msg}`));
          }
          if (!json) return reject(new Error(`ddddocr 返回非 JSON：${text.slice(0, 200)}`));
          resolve(json);
        });
      }
    );
    req.on('timeout', () => req.destroy(new Error(`ddddocr 超时(${timeoutMs}ms)`)));
    req.on('error', reject);
    req.write(data);
    req.end();
  });
}

/**
 * 文字点选 / 字符识别：POST /classification  {"image": base64} -> {"result": "5260"}
 * @param {Buffer} imgBuf 图片二进制（PNG / BMP / JPEG / GIF 均可）
 */
async function ocrImage(imgBuf) {
  if (!Buffer.isBuffer(imgBuf) || imgBuf.length === 0) {
    throw new Error('ocrImage: 图片为空');
  }
  const res = await httpJson(`${CONFIG.ddddUrl}/classification`, {
    image: imgBuf.toString('base64'),
  });
  const result = (res.result ?? res.data ?? '').toString().trim();
  log.debug(`ddddocr /classification -> ${JSON.stringify(res).slice(0, 200)}`);
  return result;
}

/**
 * 滑块缺口识别：POST /capcode
 * @param {Buffer} bgBuf   背景图
 * @param {Buffer} cutBuf  滑块图（可为空）
 * @param {string} type    match(默认) / slider
 */
async function ocrSlider(bgBuf, cutBuf, type = 'match') {
  const payload = {
    slidingImage: bgBuf.toString('base64'),
    type,
  };
  if (cutBuf) payload.slidingImage2 = cutBuf.toString('base64');
  const res = await httpJson(`${CONFIG.ddddUrl}/capcode`, payload);
  log.debug(`ddddocr /capcode -> ${JSON.stringify(res).slice(0, 200)}`);
  return res;
}

/** 服务可用性探测：能拿到 HTTP 响应（哪怕是 400）就算可达 */
async function pingDddd() {
  try {
    // 故意发空图：正常服务会返回 400 + JSON，说明 Flask 已起来
    await httpJson(`${CONFIG.ddddUrl}/classification`, { image: '' }, 8000);
    return { ok: true, detail: 'API 正常' };
  } catch (e) {
    const msg = e.message || '';
    if (/ECONNREFUSED|ETIMEDOUT|EHOSTUNREACH|ENOTFOUND|超时/.test(msg)) {
      return { ok: false, detail: msg.slice(0, 100) };
    }
    // 有业务报错说明服务在跑
    return { ok: true, detail: 'API 已响应' };
  }
}

/* ============================ 业务：账号 ============================== */

function maskPhone(s) {
  if (!s) return '(空)';
  return s.length >= 7 ? s.slice(0, 3) + '****' + s.slice(-4) : s;
}

/**
 * 解析账号：HA_ACCOUNT="手机号#密码"，多账号用 & 或换行分隔
 *   HA_ACCOUNT=13800138000#pwd1&13900139000#pwd2
 * 兼容旧配置：HA_USERNAME + HA_PASSWORD
 * @returns {{username:string, password:string, masked:string}[]}
 */
function parseAccounts() {
  const raw = CONFIG.account;
  const list = [];

  if (raw) {
    const items = raw
      .split(/[\n&]+/)
      .map((x) => x.trim())
      .filter(Boolean);
    items.forEach((item, idx) => {
      const m = /^([^#]+)#(.+)$/.exec(item);
      if (!m) {
        throw new Error(
          `HA_ACCOUNT 第 ${idx + 1} 项格式错误："${item.slice(0, 12)}…"，应为 手机号#密码`
        );
      }
      list.push({
        username: m[1].trim(),
        password: m[2].trim(),
        masked: item.slice(0, item.indexOf('#')),
      });
    });
  } else {
    const u = (process.env.HA_USERNAME || '').trim();
    const pw = (process.env.HA_PASSWORD || '').trim();
    if (u && pw) list.push({ username: u, password: pw, masked: u });
  }

  return list;
}

async function login(account) {
  const username = account && account.username;
  const password = account && account.password;
  if (!username || !password) {
    throw new Error('缺少账号：请设置 HA_ACCOUNT="手机号#密码"');
  }

  try {
    await request('GET', '/user/login.html', {
      headers: {
        Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'X-Requested-With': CONFIG.appPackage,
      },
    });
  } catch (e) {
    log.warn('预访问登录页失败（忽略）：', e.message);
  }

  const res = await request('POST', '/user/login', {
    headers: {
      'X-Requested-With': 'XMLHttpRequest',
      Origin: CONFIG.base,
      Referer: `${CONFIG.base}/user/login.html`,
    },
    form: { username, pwd: password },
  });

  const data = parseJson(res.text);
  log.debug('登录响应：', res.text.slice(0, 300));
  if (!data) throw new Error(`登录响应不是 JSON：${res.text.slice(0, 200)}`);
  if (Number(data.status) !== 1) {
    throw new Error(`登录失败：${data.info || res.text.slice(0, 200)}`);
  }
  log.ok(`登录成功：${data.info || ''}`);
  return data;
}

/** 首页：拿 uid + 余额 */
async function fetchIndex() {
  const res = await request('GET', '/index/index.html', {
    headers: {
      Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
      'X-Requested-With': CONFIG.appPackage,
      Referer: `${CONFIG.base}/index/index.html`,
    },
  });

  if (res.status !== 200) throw new Error(`首页拉取失败，HTTP ${res.status}`);

  let uid = null;
  for (const re of [
    /qd_sign\.php\?uid=(\d+)/,
    /\/user\/renwu\/uid\/(\d+)/,
    /transfer[^"']*\?uid=(\d+)/,
    /[?&]uid=(\d+)/,
  ]) {
    const m = res.text.match(re);
    if (m) {
      uid = m[1];
      break;
    }
  }

  // 「充值钻石」后面的数字
  let balance = null;
  const bm = /充值钻石[\s\S]{0,400}?(\d+\.\d{2})/.exec(res.text);
  if (bm) balance = Number(bm[1]);

  return { uid, balance, html: res.text };
}

async function resolveUid() {
  if (CONFIG.uid) {
    log.info(`使用环境变量指定 uid：${CONFIG.uid}`);
    return CONFIG.uid;
  }
  const idx = await fetchIndex();
  if (!idx.uid) throw new Error('未能从首页解析出 uid，请通过 HA_UID 手动指定');
  log.ok(`解析到 uid：${idx.uid}`);
  return idx.uid;
}

/* ============================ 业务：签到 ============================== */

/** 读取签到记录，判断今天是否已签 */
async function getSigninStatus() {
  const res = await request('GET', '/user/signin_list', {
    headers: {
      Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
      'X-Requested-With': CONFIG.appPackage,
      Referer: `${CONFIG.base}/index/index.html`,
    },
  });

  const html = res.text || '';
  const text = html
    .replace(/<(style|script)[^>]*>[\s\S]*?<\/\1>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ');

  log.debug(`signin_list: HTTP ${res.status}, ${html.length}B`);

  // 页面结构：
  //   <div class="record-card">
  //     <div class="record-time">2026-12-06 19:45:16</div>
  //     <div class="money-text">+0.10 钻石</div>
  //   </div>
  // 按记录块切分，比"日期→奖励"的正则跨标签匹配稳定得多
  const records = [];
  const blocks = html.split(/class\s*=\s*["']record-card["']/i).slice(1);
  for (const b of blocks) {
    const tm = b.match(/(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})/);
    if (!tm) continue;
    const mm = b.match(/([+\-]?\d+(?:\.\d+)?)\s*钻\s*石/);
    records.push({
      date: tm[1],
      time: tm[2],
      reward: mm ? Number(mm[1]) : 0,
      title: (b.match(/record-title[^>]*>([^<]{0,40})/) || [, ''])[1].trim(),
    });
  }

  // 兜底：结构变化时退回纯文本正则
  if (records.length === 0) {
    const flat = text.replace(/\s+/g, ' ');
    const re =
      /(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})[^]{0,120}?([+\-]?\d+(?:\.\d+)?)\s*钻\s*石/g;
    let m;
    while ((m = re.exec(flat)) !== null) {
      records.push({ date: m[1], time: m[2], reward: Number(m[3]), title: '' });
    }
  }

  const today = todayStr();
  const todayRecords = records.filter((r) => r.date === today);
  return {
    ok: res.status === 200,
    todaySigned: todayRecords.length > 0,
    todayReward: todayRecords.reduce((s, r) => s + r.reward, 0),
    records: records.slice(0, 10),
    today,
  };
}

function todayStr() {
  // 容器时区常常是 UTC，而站点按北京时间（UTC+8）划分自然日，
  // 直接用 new Date() 会在 00:00~08:00 之间算错一天，故显式加 8 小时。
  const d = new Date(Date.now() + 8 * 3600 * 1000);
  return d.toISOString().slice(0, 10);
}

/* ---------------------- 模拟真人节奏的小工具 ---------------------- */

/** 随机整数 [min, max] */
function randInt(min, max) {
  const a = Math.min(min, max);
  const b = Math.max(min, max);
  return a + Math.floor(Math.random() * (b - a + 1));
}

function randomDigits(n) {
  let out = '';
  for (let i = 0; i < n; i++) out += randInt(0, 9);
  return out;
}

/**
 * 逐位「敲入」验证码，每位之间留出人手打字间隔
 * @param {string} code  要输入的字符
 * @param {string} label 日志里的名称
 */
async function typeCode(code, label = '验证码') {
  let typed = '';
  for (const ch of code) {
    await sleep(randInt(CONFIG.typeMin, CONFIG.typeMax));
    typed += ch;
    log.debug(`键盘输入：${typed}${'·'.repeat(Math.max(0, code.length - typed.length))}`);
  }
  log.ok(`${label}已输入：${code}`);
  await sleep(randInt(500, 1100)); // 输完到点「确认」的停顿
  return code;
}

/**
 * 假装输入图片验证码
 *
 * 该站验证码由页面 canvas 本地生成、只在 JS 变量里比对，服务端 /user/newsignup
 * 完全不校验，也没有验证码图片接口，所以拿不到「正确答案」也不需要。
 * 这里按真人的节奏走一遍：看图 → 逐位输入 → 停顿 → 提交，
 * 目的只是让请求序列与时序更接近真实操作，而不是机械地瞬间 POST。
 */
async function pretendTypeCaptcha() {
  const code = randomDigits(4);
  log.info('页面弹出图片验证码，准备输入…');
  await sleep(randInt(700, 1400)); // 辨认验证码的反应时间
  return typeCode(code);
}

/**
 * 取验证码
 *   mock（默认）：模拟逐位输入，服务端不校验
 *   skip        ：完全不处理
 *   ocr         ：从 HA_CAPTCHA_URL 下载真实图片交给 ddddocr，再模拟输入识别结果
 */
async function acquireCaptcha() {
  if (CONFIG.captchaMode === 'skip') {
    log.info('验证码：已配置 skip，直接提交签到');
    return null;
  }

  if (CONFIG.captchaMode === 'ocr') {
    if (!CONFIG.captchaUrl) {
      log.warn('HA_CAPTCHA_MODE=ocr 但未配置 HA_CAPTCHA_URL，改为模拟输入');
      return { code: await pretendTypeCaptcha(), source: 'mock' };
    }
    const url = /^https?:/i.test(CONFIG.captchaUrl)
      ? CONFIG.captchaUrl
      : `${CONFIG.base}${CONFIG.captchaUrl.startsWith('/') ? '' : '/'}${CONFIG.captchaUrl}`;
    try {
      const res = await request('GET', url, {
        headers: {
          Accept: 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8',
          Referer: `${CONFIG.base}/user/qd.html`,
        },
      });
      const type = String(res.headers['content-type'] || '');
      const isImage = /^image\//i.test(type) || looksLikeImage(res.buffer);
      if (!res.buffer.length || !isImage) {
        log.warn(`验证码地址未返回图片（HTTP ${res.status}, ${type || '无 type'}），改为模拟输入`);
        return { code: await pretendTypeCaptcha(), source: 'mock' };
      }
      const code = await ocrImage(res.buffer);
      log.ok(`ddddocr 识别验证码：${code || '（空）'}`);
      if (!code) return { code: await pretendTypeCaptcha(), source: 'mock' };
      return { code: await typeCode(code), source: 'server' };
    } catch (e) {
      log.warn(`验证码获取/识别失败：${e.message}，改为模拟输入`);
      return { code: await pretendTypeCaptcha(), source: 'mock' };
    }
  }

  // mock / 未知模式
  return { code: await pretendTypeCaptcha(), source: 'mock' };
}

function looksLikeImage(buf) {
  if (!buf || buf.length < 8) return false;
  const sig = buf.slice(0, 8);
  return (
    (sig[0] === 0x89 && sig[1] === 0x50) || // PNG
    (sig[0] === 0xff && sig[1] === 0xd8) || // JPEG
    sig.toString('ascii', 0, 2) === 'BM' || // BMP
    sig.toString('ascii', 0, 3) === 'GIF' // GIF
  );
}

/**
 * 每日签到
 *   1. GET /user/qd          打开签到页
 *   2. 停留一会儿（模拟浏览页面）
 *   3. GET /user/signin_list 查今天是否已签
 *   4. 假装输入图片验证码（逐位 + 延时）
 *   5. GET /user/newsignup   提交，解析弹窗文案
 */
async function signIn() {
  log.info('---------------- 每日签到 ----------------');

  // 1) 打开签到页
  let pageOk = false;
  for (const p of ['/user/qd', '/user/qd.html']) {
    try {
      const res = await request('GET', p, {
        headers: {
          Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
          'X-Requested-With': CONFIG.appPackage,
          Referer: `${CONFIG.base}/index/index.html`,
        },
      });
      if (res.status === 200 && /签到|立即签到/.test(res.text)) {
        pageOk = true;
        log.ok(`签到页面已打开：${p}`);
        break;
      }
    } catch (e) {
      log.debug(`${p} 打开失败：${e.message}`);
    }
  }
  if (!pageOk) log.warn('签到页面未正常打开，继续尝试签到接口');

  // 2) 模拟浏览页面，再点「签到」入口
  const pageStay = CONFIG.signWait + randInt(0, 900);
  log.info(`停留 ${(pageStay / 1000).toFixed(1)}s 后点击「签到」…`);
  await sleep(pageStay);

  // 3) 查今天是否已签（避免无谓请求）
  let status = { todaySigned: false, todayReward: 0 };
  try {
    status = await getSigninStatus();
    log.info(
      `签到记录：今日${status.todaySigned ? '已签' : '未签'}` +
        `${status.todaySigned ? `（+${status.todayReward.toFixed(2)} 钻石）` : ''}`
    );
  } catch (e) {
    log.warn(`签到记录读取失败：${e.message}`);
  }

  if (status.todaySigned) {
    log.ok('今天已经签过，无需重复签到');
    return { ok: true, already: true, message: '今日已签到', reward: 0 };
  }

  // 4) 验证码：默认走模拟输入（含逐位延时）
  let captcha = null;
  try {
    captcha = await acquireCaptcha();
  } catch (e) {
    log.warn(`验证码环节异常（不影响签到）：${e.message}`);
  }

  if (CONFIG.dryRun) {
    log.warn('HA_DRY_RUN=1，已走完模拟输入，跳过实际提交');
    return {
      ok: true,
      already: false,
      dryRun: true,
      message: 'dry-run',
      reward: 0,
      captcha: captcha ? captcha.code : null,
    };
  }

  // 5) 提交签到
  const qs = captcha && captcha.code ? `?code=${encodeURIComponent(captcha.code)}` : '';
  log.info('提交签到…');
  const res = await request('GET', `/user/newsignup${qs}`, {
    headers: {
      Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
      'X-Requested-With': CONFIG.appPackage,
      Referer: `${CONFIG.base}/user/qd.html`,
    },
  });

  const msg = extractAlert(res.text);
  log.debug('签到响应：', (res.text || '').slice(0, 300));

  // 等弹窗动画结束，像真人一样看完提示
  await sleep(randInt(600, 1200));

  if (!msg) {
    if (!res.text) {
      throw new Error(`签到接口返回空（HTTP ${res.status}），登录会话可能已失效`);
    }
    throw new Error(`签到响应无法解析：${(res.text || '').slice(0, 160)}`);
  }

  if (/今日已签到|已经签到|明天再来/.test(msg)) {
    log.ok(`签到结果：${msg}`);
    return { ok: true, already: true, message: msg, reward: 0 };
  }

  if (/签到成功|成功/.test(msg)) {
    const rm = msg.match(/([\d.]+)\s*钻石/);
    const reward = rm ? Number(rm[1]) : REWARD_PER_SIGN;
    log.ok(`签到成功：${msg}`);
    return { ok: true, already: false, message: msg, reward };
  }

  log.warn(`签到返回未知结果：${msg}`);
  return { ok: false, message: msg, reward: 0 };
}

/** 从 PHP 跳转页里取 alert('...') */
function extractAlert(html) {
  if (!html) return '';
  const patterns = [
    /alert\(\s*['"]([^'"]*)['"]\s*\)/,
    /<script[^>]*>\s*([^<]{2,80})\s*<\/script>/,
  ];
  for (const re of patterns) {
    const m = html.match(re);
    if (m && m[1] && !/^\s*(window|location|history|document)/.test(m[1])) {
      return m[1].trim();
    }
  }
  return '';
}

/* ============================ 业务：广告 ============================== */

async function openAdMenu(uid) {
  const res = await request('GET', `/qd_sign.php?uid=${encodeURIComponent(uid)}`, {
    headers: {
      Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
      'X-Requested-With': CONFIG.appPackage,
      Referer: `${CONFIG.base}/qd_sign.php?uid=${uid}`,
    },
  });

  if (res.status !== 200 || !res.text.includes('广告领奖中心')) {
    throw new Error(`广告菜单打开失败，HTTP ${res.status}`);
  }

  const per = res.text.match(/<strong>\s*([\d.]+)\s*<\/strong>\s*<span>钻石\s*\/\s*次/);
  const daily = res.text.match(/每日合计\s*([\d.]+)\s*钻石/);
  log.ok(
    `广告菜单已打开${per ? `，单次 ${per[1]} 钻石` : ''}${daily ? `，每日合计 ${daily[1]} 钻石` : ''}`
  );
  return { per: per ? Number(per[1]) : REWARD_PER_AD, daily: daily ? Number(daily[1]) : 1.0 };
}

/** 今日广告进度（建立基准，避免把冷却期的假成功算作成功） */
async function getAdStatus(uid) {
  const res = await request('GET', `/ad_log.php?uid=${encodeURIComponent(uid)}`, {
    headers: {
      Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
      'X-Requested-With': CONFIG.appPackage,
      Referer: `${CONFIG.base}/qd_sign.php?uid=${uid}`,
    },
  });

  const text = res.text.replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ');
  const count = text.match(/今日观看次数\s*(\d+)\s*次/);
  const diamond = text.match(/今日获得钻石\s*([\d.]+)\s*钻石/);

  return {
    ok: res.status === 200,
    todayCount: count ? Number(count[1]) : null,
    todayDiamond: diamond ? Number(diamond[1]) : null,
  };
}

async function claimOnce(uid) {
  const res = await request('GET', `/ad_reward.php?uid=${encodeURIComponent(uid)}`, {
    headers: {
      'X-Requested-With': 'XMLHttpRequest',
      Referer: `${CONFIG.base}/qd_sign.php?uid=${uid}`,
    },
  });

  const data = parseJson(res.text);
  if (!data) {
    return { code: -1, msg: `响应非 JSON（HTTP ${res.status}）`, balance: null, todayCount: null };
  }
  return {
    code: Number(data.code),
    msg: data.msg || '',
    reward: data.reward != null ? Number(data.reward) : null,
    balance: data.cz_balance != null ? Number(data.cz_balance) : null,
    todayCount: data.today_count != null ? Number(data.today_count) : null,
  };
}

function isLimitMessage(msg = '') {
  return /(上限|已达|已领完|次数已|明日|明天|无广告|没有广告|任务已结束|活动结束)/.test(msg);
}

async function watchAds(uid) {
  log.info('---------------- 广告领钻石 ----------------');
  const rule = await openAdMenu(uid);

  const base = await getAdStatus(uid);
  if (base.ok) {
    log.info(
      `当前状态：今日已看 ${base.todayCount ?? '-'} 次，已得 ${base.todayDiamond ?? '-'} 钻石`
    );
  } else {
    log.warn('未能读取当日广告明细，将以接口余额变化作为判据');
  }

  if (CONFIG.dryRun) {
    log.warn('HA_DRY_RUN=1，跳过广告领取');
    return { successCount: 0, balance: null, todayCount: base.todayCount };
  }

  let successCount = 0;
  let lastBalance = null;
  let lastToday = base.todayCount;
  let noGainStreak = 0;

  for (let i = 1; i <= CONFIG.maxTimes; i++) {
    let r;
    try {
      r = await claimOnce(uid);
    } catch (e) {
      log.error(`第 ${i} 次领取请求异常：${e.message}`);
      r = { code: -1, msg: `请求异常：${e.message}`, balance: null, todayCount: null };
    }

    // 判据：今日次数增长 > 余额增长 > 接口 code
    let granted;
    if (lastToday != null && r.todayCount != null) {
      granted = r.todayCount > lastToday;
    } else if (lastBalance != null && r.balance != null) {
      granted = round2(r.balance) > round2(lastBalance);
    } else {
      granted = r.code === 1 && !/重复|已领取/.test(r.msg || '');
    }

    if (granted) {
      successCount += 1;
      noGainStreak = 0;
      log.ok(
        `第 ${i} 次：+${r.reward != null ? r.reward : REWARD_PER_AD} 钻石 | ` +
          `余额 ${r.balance ?? '-'} | 今日第 ${r.todayCount ?? '-'} 次 | ${r.msg}`
      );
    } else {
      noGainStreak += 1;
      log.warn(
        `第 ${i} 次：未入账（${r.code === 1 ? '冷却中/假成功' : 'code=' + r.code}）` +
          ` | 余额 ${r.balance ?? '-'} | 今日 ${r.todayCount ?? '-'} 次 | ${r.msg || '-'}`
      );
    }

    if (r.balance != null) lastBalance = r.balance;
    if (r.todayCount != null) lastToday = r.todayCount;

    if (isLimitMessage(r.msg)) {
      log.warn(`命中上限提示，提前结束：${r.msg}`);
      break;
    }
    if (noGainStreak >= 3) {
      log.warn('连续 3 次未入账，判定已达今日上限或触发风控，结束任务');
      break;
    }
    if (i < CONFIG.maxTimes) {
      const wait = CONFIG.intervalMs + Math.floor(Math.random() * 5000);
      log.info(`等待 ${Math.round(wait / 1000)}s 后进行下一次广告任务...`);
      await sleep(wait);
    }
  }

  log.info(
    `广告小结：成功 ${successCount} 次，约 ${(successCount * (rule.per || REWARD_PER_AD)).toFixed(2)} 钻石` +
      `${lastBalance != null ? `，充值钻石余额 ${lastBalance}` : ''}` +
      `${lastToday != null ? `，今日共 ${lastToday} 次` : ''}`
  );
  return { successCount, balance: lastBalance, todayCount: lastToday };
}

function round2(n) {
  return Math.round(Number(n) * 100) / 100;
}

/* ============================== 主流程 ================================ */

/** 跑单个账号：登录 → 签到 → 广告 */
async function runAccount(acc) {
  log.info(`---------- 账号 ${maskPhone(acc.username)} ----------`);
  resetJar(); // 每个账号独立会话，避免 Cookie 串号

  const result = { account: acc.username, signin: null, ad: null };

  await login(acc);

  if (CONFIG.task === 'all' || CONFIG.task === 'signin') {
    try {
      result.signin = await signIn();
    } catch (e) {
      log.error(`签到失败：${e.message}`);
      result.signin = { ok: false, message: e.message, reward: 0 };
    }
  }

  if (CONFIG.task === 'all' || CONFIG.task === 'ad') {
    try {
      const uid = await resolveUid();
      result.ad = await watchAds(uid);
    } catch (e) {
      log.error(`广告任务失败：${e.message}`);
      result.ad = { ok: false, message: e.message, successCount: 0 };
    }
  }

  return result;
}

async function main() {
  const accounts = parseAccounts();

  log.info('================ 生肖传说 · 每日任务 ================');
  log.info(`站点：${CONFIG.base}  任务：${CONFIG.task}  账号数：${accounts.length || 0}`);

  // 单图 OCR 测试分支
  if (ARGV.ocr) {
    const p = String(ARGV.ocr);
    if (!fs.existsSync(p)) throw new Error(`图片不存在：${p}`);
    const buf = fs.readFileSync(p);
    log.info(`识别图片：${p}（${buf.length} 字节）`);
    const code = await ocrImage(buf);
    log.ok(`识别结果：${code || '（空）'}`);
    return { mode: 'ocr', code };
  }

  if (accounts.length === 0) {
    throw new Error('未配置账号：请设置环境变量 HA_ACCOUNT="手机号#密码"');
  }

  accounts.forEach((a, i) =>
    log.info(`  ${i + 1}. ${maskPhone(a.username)}${a.password ? `（密码 ${a.password.length} 位）` : ''}`)
  );

  const results = [];
  for (let i = 0; i < accounts.length; i++) {
    const acc = accounts[i];
    try {
      const r = await runAccount(acc);
      results.push({ ...r, ok: true });
    } catch (e) {
      log.error(`账号 ${maskPhone(acc.username)} 执行失败：${e.message}`);
      results.push({
        account: acc.username,
        ok: false,
        error: e.message,
        signin: null,
        ad: null,
      });
    }

    if (i < accounts.length - 1) {
      const gap = randInt(4000, 9000);
      log.info(`切换下一个账号，等待 ${(gap / 1000).toFixed(1)}s…`);
      await sleep(gap);
    }
  }

  // 汇总
  log.info('================ 执行结果 ================');
  for (const r of results) {
    const parts = [`账号 ${maskPhone(r.account)}：`];
    if (r.ok === false) {
      parts.push(`失败（${r.error}）`);
    } else {
      if (r.signin) {
        const tag = r.signin.ok === false ? '失败' : r.signin.already ? '今日已签' : r.signin.dryRun ? '模拟完成' : '成功';
        parts.push(
          `签到${tag}` +
            `${r.signin.reward ? ` +${r.signin.reward.toFixed(2)}` : ''}` +
            `${r.signin.captcha ? `（验证码 ${r.signin.captcha}）` : ''}`
        );
      }
      if (r.ad) {
        if (r.ad.ok === false) parts.push(`广告失败（${r.ad.message}）`);
        else
          parts.push(
            `广告 ${r.ad.successCount} 次 ≈ ${(r.ad.successCount * REWARD_PER_AD).toFixed(2)}` +
              `${r.ad.balance != null ? `，余额 ${r.ad.balance}` : ''}`
          );
      }
    }
    log.info(parts.join(' '));
  }

  return { accounts: results };
}

/* =========================== 青龙通知（可选） ========================== */

async function notify(title, content) {
  try {
    const candidates = [
      path.join(process.cwd(), 'sendNotify.js'),
      path.join(__dirname, 'sendNotify.js'),
      '/ql/scripts/sendNotify.js',
    ];
    for (const p of candidates) {
      try {
        if (fs.existsSync(p)) {
          const { sendNotify } = require(p);
          if (typeof sendNotify === 'function') {
            await sendNotify(title, content);
            log.info('已发送青龙通知');
            return;
          }
        }
      } catch (e) {
        log.debug(`通知模块加载失败(${p})：${e.message}`);
      }
    }
    log.debug('未找到 sendNotify.js，跳过通知');
  } catch (e) {
    log.debug('通知异常：', e.message);
  }
}

/* ================================ 入口 =============================== */

if (require.main === module) {
  main()
    .then(async (r) => {
      if (!r || r.mode) return; // OCR 单测不发通知

      let signReward = 0;
      let adTimes = 0;
      let fails = 0;
      const lines = [`站点：${CONFIG.base}`];

      for (const a of r.accounts) {
        const one = [maskPhone(a.account)];
        if (a.ok === false) {
          fails += 1;
          one.push('失败');
        } else {
          if (a.signin) {
            const s2 = a.signin;
            if (s2.reward) signReward += s2.reward;
            one.push(
              s2.ok === false
                ? '签到失败'
                : s2.already
                ? '今日已签'
                : s2.dryRun
                ? '模拟完成'
                : `签到+${(s2.reward || 0).toFixed(2)}`
            );
          }
          if (a.ad && a.ad.ok !== false) {
            adTimes += a.ad.successCount || 0;
            one.push(`广告${a.ad.successCount || 0}次`);
          }
        }
        lines.push(one.join(' '));
      }

      lines.push(
        `合计：签到 +${signReward.toFixed(2)}，广告 ${adTimes} 次` + (fails ? `，失败 ${fails} 个` : '')
      );

      await notify('生肖传说 · 每日任务完成', lines.join('\n'));
      process.exit(0);
    })
    .catch(async (e) => {
      log.error('任务失败：', e && e.stack ? e.stack : e);
      await notify('生肖传说 · 每日任务失败', String((e && e.message) || e));
      process.exit(1);
    });
}

module.exports = {
  parseAccounts,
  login,
  fetchIndex,
  resolveUid,
  signIn,
  getSigninStatus,
  openAdMenu,
  getAdStatus,
  claimOnce,
  watchAds,
  pretendTypeCaptcha,
  typeCode,
  ocrImage,
  ocrSlider,
  CONFIG,
};


// 当前脚本来自于 http://script.345yun.cn 脚本库下载！
// 当前脚本来自于 http://2.345yun.cn 脚本库下载！
// 当前脚本来自于 http://2.345yun.cc 脚本库下载！
// 脚本库官方QQ群1群: 429274456
// 脚本库官方QQ群2群: 1077801222
// 脚本库官方QQ群3群: 433030897
// 脚本库中的所有脚本文件均来自热心网友上传和互联网收集。
// 脚本库仅提供文件上传和下载服务，不提供脚本文件的审核。
// 您在使用脚本库下载的脚本时自行检查判断风险。
// 所涉及到的 账号安全、数据泄露、设备故障、软件违规封禁、财产损失等问题及法律风险，与脚本库无关！均由开发者、上传者、使用者自行承担。