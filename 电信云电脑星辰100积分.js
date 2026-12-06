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
 * 星辰超级智能体（TeleAgent）每日积分自动领取
 *
 * 原理：读取本地 TeleAgent 应用的登录凭证（Chromium v10 格式，DPAPI + AES-256-GCM 双层加密），
 *       每次运行时实时解密最新 token，然后调用官方积分福利社接口领取每日 100 积分。
 *
 * 幂等设计：先查询当日领取状态，已领取则直接跳过并报告余额，可安全地每天多次执行。
 *
 * 依赖：仅使用 Node.js 内置模块 + Windows PowerShell（DPAPI 解密），无需安装任何包。
 */

const { execFile } = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

// ====================== 配置区 ======================
const TELEAGENT_DATA = "C:\\Users\\Administrator\\.local\\share\\TeleAgent";
const USER_DIR = path.join(TELEAGENT_DATA, "users", "v1_public_2095153712533934080");
const APP_VERSION = "2.5.0"; // TeleAgent 应用版本号；应用大版本升级后若接口异常，改这里
const API_BASE = "https://agent.teleai.com.cn/superCowork/sapi";
const POWERSHELL = "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe";
// ===================================================

function log(msg) {
  const ts = new Date().toLocaleString("zh-CN", { hour12: false });
  console.log("[" + ts + "] " + msg);
}

// 用 Windows DPAPI 解密 Chromium 的 os_crypt 密钥
function dpapiDecryptKey() {
  return new Promise((resolve, reject) => {
    const psScript = [
      "Add-Type -AssemblyName System.Security",
      "$ls = Get-Content -LiteralPath '" + TELEAGENT_DATA + "\\Local State' -Raw | ConvertFrom-Json",
      "$encKey = [Convert]::FromBase64String($ls.os_crypt.encrypted_key)",
      "$payload = New-Object byte[] ($encKey.Length - 5)",
      "[Array]::Copy($encKey, 5, $payload, 0, $payload.Length)",
      "$aesKey = [System.Security.Cryptography.ProtectedData]::Unprotect($payload, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser)",
      "[Console]::Write((($aesKey | ForEach-Object { $_.ToString('x2') }) -join ''))"
    ].join("; ");
    execFile(
      POWERSHELL,
      ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", psScript],
      { timeout: 30000, windowsHide: true },
      (err, stdout, stderr) => {
        if (err) {
          return reject(new Error("DPAPI 解密失败: " + err.message + (stderr ? " | " + stderr.toString().slice(0, 200) : "")));
        }
        const hex = stdout.toString().trim();
        if (!/^[0-9a-f]{64}$/.test(hex)) {
          return reject(new Error("DPAPI 密钥格式异常 (len=" + hex.length + ")"));
        }
        resolve(Buffer.from(hex, "hex"));
      }
    );
  });
}

// 用 AES-256-GCM 解密 TeleAgent 应用 token
function decryptToken(aesKey) {
  const tokenFile = path.join(USER_DIR, "app-auth", "token.json");
  if (!fs.existsSync(tokenFile)) {
    throw new Error("未找到 token.json，请确认已安装并登录星辰超级智能体");
  }
  const tokenJson = JSON.parse(fs.readFileSync(tokenFile, "utf8"));
  const blob = Buffer.from(tokenJson.encryptedToken, "base64");
  if (blob.slice(0, 3).toString() !== "v10") {
    throw new Error("未知加密格式: " + blob.slice(0, 3).toString());
  }
  const nonce = blob.slice(3, 15);
  const tag = blob.slice(blob.length - 16);
  const ciphertext = blob.slice(15, blob.length - 16);
  const d = crypto.createDecipheriv("aes-256-gcm", aesKey, nonce);
  d.setAuthTag(tag);
  return Buffer.concat([d.update(ciphertext), d.final()]).toString("utf8");
}

function buildHeaders(token, deviceId) {
  return {
    "Content-Type": "application/json",
    "X-Timestamp": Math.floor(Date.now() / 1000).toString(),
    "X-Nonce": crypto.randomUUID(),
    "X-App-Version": APP_VERSION,
    "X-OS-Type": "Windows_NT",
    "X-SuperAgent-Device-Id": deviceId,
    "X-Token": token,
    "X-Channel-Id": "",
    "X-Runtime-Env": "",
    "User-Agent":
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Electron/37.2.0"
  };
}

async function apiGet(apiPath, headers) {
  const r = await fetch(API_BASE + apiPath, { headers });
  const text = await r.text();
  let j;
  try {
    j = JSON.parse(text);
  } catch (e) {
    throw new Error("HTTP " + r.status + " 返回非JSON: " + text.slice(0, 120));
  }
  if (r.status === 401) {
    throw new Error("认证失败(401)：token 可能已过期，请打开星辰超级智能体应用重新登录以刷新凭证");
  }
  return j;
}

async function main() {
  log("步骤1/4: 实时解密本地登录凭证 (DPAPI + AES-256-GCM)");
  const aesKey = await dpapiDecryptKey();
  const token = decryptToken(aesKey);

  // 检查 token 有效期并提示
  const jwtPart = token.includes(":") ? token.split(":").slice(1).join(":") : token;
  try {
    const b64 = jwtPart.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(Buffer.from(b64, "base64").toString("utf8"));
    if (payload && payload.exp) {
      const expDate = new Date(payload.exp * 1000);
      if (expDate.getTime() < Date.now()) {
        log("警告: 凭证已于 " + expDate.toLocaleString("zh-CN") + " 过期，请打开星辰超级智能体重新登录");
      } else {
        log("凭证有效至: " + expDate.toLocaleString("zh-CN", { hour12: false }));
      }
    }
  } catch (e) {
    log("提示: 凭证有效期信息解析跳过");
  }

  const deviceMeta = JSON.parse(
    fs.readFileSync(path.join(TELEAGENT_DATA, "app-auth", "device-meta.json"), "utf8")
  );
  const headers = buildHeaders(token, deviceMeta.deviceId);

  log("步骤2/4: 查询积分福利社每日任务状态");
  const st = await apiGet("/user/portal/companyStore/v2/checkDayTask", headers);
  if (st.code !== 200) {
    throw new Error("状态查询失败: " + JSON.stringify(st).slice(0, 200));
  }
  const daily = (st.data && st.data.daily_task) || {};
  log(
    "福利社: " + (st.data ? st.data.brand_title : "?") +
    " | 每日可领: " + daily.daily_claimable_points + " 积分" +
    " | 今日已领: " + (daily.claimed_today ? "是" : "否") +
    " | 累计已领: " + daily.total_claimed_points + " 积分"
  );

  const queryBalance = async () => {
    const uc = await apiGet("/user/portal/companyStore/userCenter", headers);
    return uc.data ? uc.data.current_points_balance : "?";
  };

  if (daily.claimed_today) {
    log("步骤3/4: 今日已领取，跳过领取操作");
    log("步骤4/4: 当前积分余额: " + (await queryBalance()));
    console.log("RESULT=ALREADY_CLAIMED");
    return;
  }

  log("步骤3/4: 调用领取接口 (每日登录 " + daily.daily_claimable_points + " 积分)");
  const claim = await apiGet("/user/portal/companyStore/checkTask?type=daily_login", headers);
  log("领取接口返回: code=" + claim.code + " msg=" + claim.msg);

  log("步骤4/4: 复核领取结果");
  const st2 = await apiGet("/user/portal/companyStore/v2/checkDayTask", headers);
  const daily2 = (st2.data && st2.data.daily_task) || {};
  const balance = await queryBalance();
  log("今日已领: " + (daily2.claimed_today ? "是" : "否") + " | 当前积分余额: " + balance);

  if (daily2.claimed_today) {
    console.log("RESULT=CLAIMED_OK 今日领取 +" + daily.daily_claimable_points + " 积分，余额 " + balance);
  } else {
    console.log("RESULT=CLAIM_FAILED 领取接口未生效，请检查日志");
    process.exitCode = 2;
  }
}

main().catch((e) => {
  console.error("[" + new Date().toLocaleString("zh-CN", { hour12: false }) + "] 执行失败: " + (e && e.message));
  console.log("RESULT=ERROR");
  process.exit(1);
});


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