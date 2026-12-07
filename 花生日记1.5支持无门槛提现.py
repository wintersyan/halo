# 当前脚本来自于 http://script.345yun.cn 脚本库下载！
# 当前脚本来自于 http://2.345yun.cn 脚本库下载！
# 当前脚本来自于 http://2.345yun.cc 脚本库下载！
# 脚本库官方QQ群1群: 429274456
# 脚本库官方QQ群2群: 1077801222
# 脚本库官方QQ群3群: 433030897
# 脚本库中的所有脚本文件均来自热心网友上传和互联网收集。
# 脚本库仅提供文件上传和下载服务，不提供脚本文件的审核。
# 您在使用脚本库下载的脚本时自行检查判断风险。
# 所涉及到的 账号安全、数据泄露、设备故障、软件违规封禁、财产损失等问题及法律风险，与脚本库无关！均由开发者、上传者、使用者自行承担。

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
花生加 (hsrj / 花生之家) 每日任务青龙脚本
流程: 登录 -> 任务列表 -> 签到 -> 看福利视频3次 -> 浏览京东会场 -> 浏览福利商城 -> 开奖提现(奖金->网页余额) -> 余额提现(网页->app) -> 支付宝提现(app->支付宝)

环境变量:
  # —— 方式 A：账号密码（推荐）——
  HSRJ_ACCOUNTS   一账号一行，格式「手机号#密码」。例：
                  13800138000#abc123
                  13900139000#xyz789
                  （也兼容「手机号:密码」；HSRJ_ACCOUNTS 未设置时降级用 HSRJ_TOKEN）
  HSRJ_AREA_CODE  区号前缀，默认 86 （即按 +86 手机号登录）

  # —— 方式 B：直接 token（抓包获取，可选长期有效）——
  HSRJ_TOKEN      登录 token（支持多账号：每行一个 或 用 & 分隔）
  HSRJ_COOKIE     hcbm_tk 的 cookie 值（与 HSRJ_TOKEN 一一对应，缺省复用第一个）

  # —— 通用 ——
  HSRJ_DEVICEID   设备ID（选填，默认内置抓包值；建议保持默认）
  HSRJ_SESSIONID  sessionId（选填，默认内置抓包值）
  HSRJ_DELAY      看视频两次之间的随机延时基数(秒)，默认 6
  HSRJ_DO_SIGNIN  是否签到 1/0，默认 1（今日已签会自动跳过）
  HSRJ_DO_CASHOUT 是否开奖后自动提现(奖金->网页余额) 1/0，默认 1（无未领奖金时自动跳过）
  HSRJ_DO_CASHAPP 是否将网页余额自动提现到 app 余额 1/0，默认 1（无余额/遇提现停提日自动跳过）
  HSRJ_DO_CASHALI 是否将 app 余额自动提现到支付宝 1/0，默认 1
                  （实测无门槛：余额>0即可提，有多少提多少；调 account-rest/withdraw 接口，需账号已绑定支付宝）
  HSRJ_JSON       面向网页版：1=每账号额外输出一行 ##HSRJ## {json}（完成状态+获利），默认 0

  # —— 品赞代理 IP（可选，一个账号一个IP）——
  HSRJ_PROXY_IPZAN  品赞提取接口URL（含 no/secret），如
                    https://www.ipzan.com?pid=31h5q1abg
  HSRJ_PROXY_AUTH   auth 模式下连接代理用的 用户名:密码（若提取结果本身带则无需填）
                    说明：每账号运行前自动调接口提取独立IP；需先把服务器出口IP加入品赞白名单
  HSRJ_PROXY      代理地址（选填；青龙网络连不上国内服务器时，填能通国内的代理，如 http://127.0.0.1:7890）

  账号密码登录实现: getLoginKey -> 用公钥 RSA 加密请求串生成 sign 头，
  参数用随机 AES-128-CBC 加密塞进 params，POST /user-rest/token/loginV3 后解密拿 token。
  登录返回的 token 会再套用在月任务接口上（与抓包 token 等价）。

依赖: requests + pycryptodome
  (青龙 base 镜像一般自带；缺则: pip3 install requests pycryptodome / apk add py3-pycryptodome)
"""

import os
import re
import sys
import time
import random
import string
import socket
import hashlib
import base64
import json as _json
from urllib.parse import quote, unquote, urlparse

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    import urllib3
    urllib3.disable_warnings()  # IP 直连兜底会关闭证书校验，屏蔽告警
except ImportError:
    sys.stderr.write("缺少 requests，请先 pip install requests\n")
    raise

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad, unpad
    from Crypto.PublicKey import RSA
    from Crypto.Cipher import PKCS1_v1_5
except ImportError:
    sys.stderr.write("缺少 pycryptodome，请先 pip install pycryptodome "
                     "(或 apk add py3-pycryptodome)\n")
    raise

# ---------- 常量 ----------
DOMAIN = "hsrjh5.huashengjia100.com"
LOGIN_DOMAIN = "hsrj-api.huashengjia100.com"   # 登录/账号接口走 API 主域名
FALLBACK_IPS = ["221.204.65.191", "221.204.34.77"]   # DNS 解析失败时的直连兜底 IP 列表（Host 头仍带正确域名；CDN IP 会变，多备几个）
DEFAULT_BASE = f"https://{DOMAIN}/api/h5-rest"
LOGIN_BASE = f"https://{LOGIN_DOMAIN}"
HOST_H5 = DOMAIN
PKG = "com.jf.lkrj"
APP_VERSION = "604110"
HS_VERSION = "6.4.11"

# ---------- 账号密码登录加密封装常量（逆向自 App 6.4.11） ----------
AES_IV = "5698274814688181"
RSA_PUB_B64 = (
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDMCJwiuJ2rznDixvE/hodTAIj1fH71j9GO"
    "m4pT28ofMcHQO4vE0AEcvrGsWx0YFgdQlKwTS7GoYoDG2LQcD04GlTLE6OVgMa+eXQSYMkLc"
    "UQdv+0m912D4ILubIy3Vm3awbqzofan6fjP/2qnqtr5/Yyje0MoSC0umdQUZrUgZfQIDAQAB"
)

# 抓包时记录到的设备标识（仅作 UA 透传，非强校验，可保持默认）
DEF_DEVICEID = "e39e56adf907f45e"
DEF_SESSIONID = "d2d5600adcd583ad3289a8ef2bd045de"

# ---------- 日志 ----------
def log(*a):
    print("[花生加]", *a, flush=True)

def mask(tok):
    if not tok or len(tok) < 12:
        return "****"
    return tok[:6] + "****" + tok[-4:]

def mask_phone(phone):
    """手机号脱敏：仅显示前3后4，如 138****8000"""
    if not phone:
        return "****"
    phone = str(phone).strip()
    if len(phone) <= 4:
        return "*" * len(phone)
    return phone[:3] + "*" * max(0, len(phone) - 7) + phone[-4:]

def _to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default

# ---------- 通知 ----------
def notify(title, content):
    # 青龙内置 notify（无频道时会自行打印错误，可忽略），失败则降级打印
    try:
        from notify import send as _send
    except Exception:
        try:
            from sendNotify import send as _send
        except Exception:
            _send = None
    if _send:
        try:
            _send(title, content)
        except Exception:
            pass  # 无通知渠道等情况，忽略
    # 无论如何都已在主流程用 log 打印过汇总

class NetworkError(Exception):
    pass

# ---------- 会话（带连接重试，超时偏短以便快速暴露网络问题） ----------
_session = requests.Session()
_retry = Retry(connect=1, read=1, redirect=0, backoff_factor=0.5,
               status_forcelist=[500, 502, 503, 504])
_session.mount("https://", HTTPAdapter(max_retries=_retry))

# IP 直连兜底用的会话：不重试、短超时，避免 IP 不通时长时间挂起
_session_ip = requests.Session()
_session_ip.mount("https://", HTTPAdapter(max_retries=Retry(connect=0)))

# 当前激活账号的品赞代理（do_account 每账号开始时设置）
_CUR_PROXY = None

# ---------- 品赞代理 (ipzan) ----------
# 环境变量:
#   HSRJ_PROXY_IPZAN  品赞提取接口URL（含 no/secret），如
#     https://service.ipzan.com/core-extract?num=1&no=xxxx&minute=1&repeat=1&protocol=1&pool=ordinary&mode=auth&secret=xxx
#   HSRJ_PROXY_AUTH   auth 模式下连接代理用的 用户名:密码（若提取结果本身带则无需填）
#   一个账号一个IP：每个账号运行前调用 extract_ipzan() 提取独立IP
import urllib.request as _urlreq

def _ipzan_extract(url, timeout=20):
    """调用品赞提取接口，返回解析后的代理条目列表。

    兼容多种返回格式：
      - JSON: data.proxy_list / list / 字符串
      - 品赞 auth 模式明文: "ip:port 用户名 密码"（空格三段）
      返回每项为 dict {"host":..., "port":..., "user":..., "pass":...} 或 None。
    """
    if not url:
        return []
    try:
        with _urlreq.urlopen(url, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "ignore")
    except Exception as e:
        log(f"品赞提取失败: {e}")
        return []
    raw = raw.strip()
    # ---- 明文格式: "ip:port user pass" ----
    parts = raw.split()
    if len(parts) >= 3 and ":" in parts[0]:
        host_port = parts[0]
        if ":" in host_port.rsplit(":", 1)[-1]:  # ipv6? 忽略简单场景
            pass
        host, port = host_port.rsplit(":", 1)
        return [{"host": host, "port": port, "user": parts[1], "pass": parts[2]}]
    if len(parts) == 1 and "@" in parts[0]:
        # user:pass@ip:port
        up, hp = parts[0].rsplit("@", 1)
        if ":" in up and ":" in hp:
            u, pw = up.split(":", 1)
            h, p = hp.rsplit(":", 1)
            return [{"host": h, "port": p, "user": u, "pass": pw}]
    # ---- JSON ----
    try:
        j = _json.loads(raw)
    except Exception:
        j = None
    if isinstance(j, dict):
        if j.get("code") not in (0, "0", None) and j.get("status") not in (200, 0):
            log(f"品赞提取返回异常: {_json.dumps(j, ensure_ascii=False)[:160]}")
        d = j.get("data", {})
        lst = None
        if isinstance(d, dict):
            for k in ("proxy_list", "list", "proxies", "proxyList", "data", "ipList"):
                if isinstance(d.get(k), list):
                    lst = d[k]; break
        elif isinstance(d, list):
            lst = d
        if lst is None and isinstance(j.get("data"), list):
            lst = j["data"]
        if lst:
            out = []
            for x in lst:
                x = str(x).strip()
                if not x:
                    continue
                if "@" in x:
                    up, hp = x.rsplit("@", 1)
                    if ":" in up and ":" in hp:
                        u, pw = up.split(":", 1); h, p = hp.rsplit(":", 1)
                        out.append({"host": h, "port": p, "user": u, "pass": pw})
                elif ":" in x:
                    h, p = x.rsplit(":", 1)
                    out.append({"host": h, "port": p, "user": "", "pass": ""})
            return out
        if isinstance(d, str) and d.strip():
            return _parse_entry_line(d.strip())
        if isinstance(j.get("data"), str) and j["data"].strip():
            return _parse_entry_line(j["data"].strip())
    return []

def _parse_entry_line(line):
    """把单个条目字符串解析成 dict，兼容 'ip:port user pass' 或 'user:pass@ip:port' 或 'ip:port'。"""
    parts = line.split()
    if len(parts) >= 3 and ":" in parts[0]:
        h, p = parts[0].rsplit(":", 1)
        return [{"host": h, "port": p, "user": parts[1], "pass": parts[2]}]
    if "@" in line:
        up, hp = line.rsplit("@", 1)
        if ":" in up and ":" in hp:
            u, pw = up.split(":", 1); h, p = hp.rsplit(":", 1)
            return [{"host": h, "port": p, "user": u, "pass": pw}]
    if ":" in line:
        h, p = line.rsplit(":", 1)
        return [{"host": h, "port": p, "user": "", "pass": ""}]
    return []

def _make_proxy(entry, auth):
    """把品赞返回的单条代理（dict 或字符串）转成 requests 用的 proxies dict。
    auth 提供附加的用户名:密码（格式 'user:pass'）。
    """
    if isinstance(entry, dict):
        user = entry.get("user", "") or ""
        pw = entry.get("pass", "") or ""
        if not user and auth:
            user, _, pw = auth.partition(":")
        hp = f"{entry['host']}:{entry['port']}"
        if user:
            return {"http": f"http://{user}:{pw}@{hp}", "https": f"http://{user}:{pw}@{hp}"}
        return {"http": f"http://{hp}", "https": f"http://{hp}"}
    # 字符串兼容
    e = entry.strip()
    if "@" in e:
        return {"http": "http://" + e, "https": "http://" + e}
    if auth:
        return {"http": "http://" + auth + "@" + e, "https": "http://" + auth + "@" + e}
    return {"http": "http://" + e, "https": "http://" + e}

def get_ipzan_proxy(url, auth=""):
    """提取一个可用代理 dict；失败返回 None。"""
    if not url:
        return None
    items = _ipzan_extract(url)
    if not items:
        return None
    return _make_proxy(items[0], auth)

# 默认品赞提取 URL（环境变量可覆盖）
IPZAN_URL = os.environ.get("HSRJ_PROXY_IPZAN", "").strip()
IPZAN_AUTH = os.environ.get("HSRJ_PROXY_AUTH", "").strip()

# 代理支持：若配置了代理（能连通国内的节点），域名解析/连接都走代理，可绕过本地 DNS/网络限制
_PROXY = os.environ.get("HSRJ_PROXY") or os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
if _PROXY:
    _session.proxies = {"http": _PROXY, "https": _PROXY}
    _session_ip.proxies = {"http": _PROXY, "https": _PROXY}
    log(f"已启用代理: {_PROXY}")

# ---------- UA / 请求 ----------
def build_ua(token, devid, sess):
    return (
        "Mozilla/5.0 (Linux; Android 16; V2426A Build/BP2A.250605.031.A3_V000L1; wv) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/134.0.6998.135 "
        "Mobile Safari/537.36;webank/h5face;webank/1.0;netType:NETWORK_WIFI;"
        f"appVersion:{APP_VERSION};packageName:{PKG}---?token={token}"
        f"&hsVerison={HS_VERSION}&deviceid={devid}&sessionId={sess}&sourcePage=??|??|0"
    )

def multipart_body(fields):
    """构造 multipart/form-data 请求体，返回 (bytes, content_type)"""
    boundary = "----WebKitFormBoundary" + "".join(
        random.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(16)
    )
    buf = []
    for k, v in fields.items():
        buf.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{str(v)}\r\n")
    buf.append(f"--{boundary}--\r\n")
    body = "".join(buf).encode("utf-8")
    ctype = f"multipart/form-data; boundary={boundary}"
    return body, ctype

# ---------- 账号密码登录（一次性换取 token） ----------
def _md5(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()

def _aes_encrypt(pt, key):
    c = AES.new(key.encode("utf-8"), AES.MODE_CBC, AES_IV.encode("utf-8"))
    return base64.b64encode(c.encrypt(pad(pt.encode("utf-8"), 16))).decode("utf-8")

def _aes_decrypt(ct_b64, key):
    c = AES.new(key.encode("utf-8"), AES.MODE_CBC, AES_IV.encode("utf-8"))
    return unpad(c.decrypt(base64.b64decode(ct_b64)), 16).decode("utf-8")

def _rsa_sign(text):
    """用内置 RSA 公钥做 PKCS1v15 加密（实际起到签名/混淆作用）。"""
    k = RSA.import_key(base64.b64decode(RSA_PUB_B64))
    return base64.b64encode(PKCS1_v1_5.new(k).encrypt(text.encode("utf-8"))).decode("utf-8")

def _calc_date_key(date_key, public_key):
    """getLoginKey 返回的 dateKey/publicKey 结合偏移量重排成 AES key。"""
    rnd = random.randint(0, 18)
    m_r, m_p = _md5(str(rnd)), _md5(public_key)
    p1 = (int(date_key[23:]) % 9) + 1
    p2 = (rnd % 9) + 1
    return (str(p2) + str(p1) + m_p[p2:] + m_r[p2:] + date_key[p1:]
            + m_r[:p2] + m_p[:p2] + date_key[:p1] + str(p2))

LOGIN_DEFAULTS = {
    "deviceImei/deviceUUID": True,
}

def _login_build_headers(token=""):
    """登录请求头（user-rest 域名原生 App 请求头风格）。"""
    import socket as _sock
    imei = "".join(random.choices("0123456789abcdef", k=16))
    return {
        "clientPlatform": "android",
        "clientFramework": "native",
        "platforms": "android",
        "appInfo": "Peanut_60411",
        "appVersion": "60411",
        "deviceInfo": "DeviceName_Xiaomi_Mi 10",
        "OSInfo": "android_12",
        "netType": "1",
        "deviceImei": imei,
        "deviceUUID": imei,
        "regid": "".join(random.choices("0123456789abcdef", k=20)),
        "oaid": "".join(random.choices("0123456789abcdef", k=32)),
        "User-Agent": ("Mozilla/5.0 (Linux; Android 12; Mi 10 Build/SKQ1.211006.001; wv) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
                       "Chrome/120.0.6099.193 Mobile Safari/537.36"),
        "token": token,
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
    }

def login_via_account(account, password, area_code="86", proxy=None, timeout=20):
    """走 getLoginKey -> loginV3，返回 (token, login_headers, raw_extra) 或抛异常/None。

    成功需对 loginV3 返回的加密 data 用随机 AES key 解密得到 token。
    网络失败抛 NetworkError；接口报错（密码错/风控等）返回 None 并打印 msg。
    """
    sess = requests.Session()
    if proxy:
        # 支持 dict(品赞) 或 纯URL字符串
        if isinstance(proxy, dict):
            sess.proxies = proxy
        else:
            sess.proxies = {"http": proxy, "https": proxy}
    phone = account.strip()
    if phone.startswith("+"):
        phone = phone[1:]
    if area_code and phone.startswith(area_code):
        pass

    # 1) getLoginKey
    h1 = _login_build_headers()
    try:
        r1 = sess.post(LOGIN_BASE + "/user-rest/token/getLoginKey",
                       headers=h1, timeout=timeout)
        k = r1.json()
    except Exception as e:
        raise NetworkError(f"getLoginKey 请求失败: {e}")
    kd = k.get("data", {}) if k.get("status") == 200 else {}
    dk, pk = kd.get("dateKey", ""), kd.get("publicKey", "")
    if not dk or not pk:
        log(f"login getLoginKey 返回异常: {_json.dumps(k, ensure_ascii=False)[:200]}")
        return None

    # 2) 构造加密 params 与 sign
    aes_key = "".join(random.choices(string.ascii_letters + string.digits, k=16))
    key = _calc_date_key(dk, pk)
    params = {
        "areaCode": f"+{area_code}", "mobile": phone, "passWord": password,
        "verificationCode": "", "type": "1", "key": key,
        "key1": str(len(dk)), "jiguangVerifyFlag": "0",
        "loginToken": "", "voiceFlag": "0",
    }
    enc = _aes_encrypt(_json.dumps(params, ensure_ascii=False, separators=(",", ":")), aes_key)
    t_ms = str(int(time.time() * 1000))
    sign = _rsa_sign(f"k={aes_key}&n=hsRj@01@0ZzO2&t={t_ms}")

    # 3) loginV3
    h2 = _login_build_headers()
    h2["sign"] = sign
    h2["eMode"] = "1"
    try:
        r2 = sess.post(LOGIN_BASE + "/user-rest/token/loginV3", headers=h2,
                       data=f"params={quote(enc)}", timeout=timeout)
        j = r2.json()
    except Exception as e:
        raise NetworkError(f"loginV3 请求失败: {e}")

    if j.get("status") == 200 and j.get("data"):
        data_b64 = j["data"]
        try:
            dec = _aes_decrypt(unquote(data_b64), aes_key)
            info = _json.loads(dec)
        except Exception as e:
            log(f"loginV3 解密失败: {e}")
            return None
        token = info.get("token") or ""
        if not token:
            log(f"loginV3 返回中无 token: {_json.dumps(info, ensure_ascii=False)[:200]}")
            return None
        return token
    else:
        log(f"账号登录失败: status={j.get('status')} msg={j.get('msg')} "
            f"ret={_json.dumps(j.get('data',''), ensure_ascii=False)[:120]}")
        return None

def _post(base, path, token, cookie, fields, devid, sess, verify=True,
         session=None, timeout=10, proxies=None):
    body, ctype = multipart_body(fields)
    ua = build_ua(token, devid, sess)
    headers = {
        "Host": HOST_H5,
        "token": token,
        "X-Requested-With": PKG,
        "Origin": f"https://{HOST_H5}",
        "User-Agent": ua,
        "Content-Type": ctype,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    }
    if cookie:
        headers["Cookie"] = cookie if cookie.startswith("hcbm_tk=") else f"hcbm_tk={cookie}"
    sess = session or _session
    try:
        r = sess.post(base + path, data=body, headers=headers,
                      timeout=timeout, verify=verify, proxies=proxies)
        return r.json()
    except requests.exceptions.ConnectionError as e:
        raise NetworkError(f"网络连接失败（DNS/路由/超时）: {e}")
    except requests.exceptions.RequestException as e:
        raise NetworkError(f"请求异常: {e}")

def api(path, token, cookie, fields, devid, sess, base, proxy=None):
    """发起请求；可指定 proxy（品赞代理 dict）；未指定则用当前激活账号的代理。域名解析失败自动切IP兜底。"""
    if proxy is None:
        proxy = _CUR_PROXY
    try:
        return _post(base, path, token, cookie, fields, devid, sess, verify=True, proxies=proxy)
    except NetworkError as e:
        if DOMAIN in base:
            last = None
            for ip in FALLBACK_IPS:
                log(f"  (域名解析失败，尝试 IP 直连兜底 {ip})")
                fb = base.replace(f"https://{DOMAIN}", f"https://{ip}")
                try:
                    return _post(fb, path, token, cookie, fields, devid, sess,
                                 verify=False, session=_session_ip, timeout=12, proxies=proxy)
                except NetworkError as e2:
                    last = e2
                    continue
            raise NetworkError(f"域名与 IP({','.join(FALLBACK_IPS)}) 均不可达，请检查 青龙 环境网络: {last}")
        else:
            raise

def api_form(path, token, fields, devid, sess, timeout=20):
    """hsrj-api 域名 form-urlencoded 请求（提现到支付宝等 App 接口），走当前账号品赞代理。"""
    headers = {
        "Host": LOGIN_DOMAIN,
        "clientPlatform": "android",
        "appInfo": "Peanut_60411",
        "appVersion": "60411",
        "deviceImei": devid,
        "deviceUUID": devid,
        "token": token,
        "User-Agent": build_ua(token, devid, sess),
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
    }
    s = requests.Session()
    if _CUR_PROXY:
        s.proxies = _CUR_PROXY
    try:
        r = s.post(LOGIN_BASE + path, data=fields, headers=headers, timeout=timeout)
        return r.json()
    except requests.exceptions.RequestException as e:
        raise NetworkError(f"api_form 请求异常: {e}")

# ---------- 账号流程 ----------
def do_account(token, cookie, devid, sess, delay, base, do_signin, do_cashout, do_cashapp, do_cashali,
               acct_proxy=None):
    global _CUR_PROXY
    token = token.strip()
    if not token:
        return None
    # 每个账号独立品赞 IP：优先用外部传入；否则若配置了 HSRJ_PROXY_IPZAN 则此处提取
    _CUR_PROXY = None
    if acct_proxy is not None:
        _CUR_PROXY = acct_proxy or None
    elif IPZAN_URL:
        _CUR_PROXY = get_ipzan_proxy(IPZAN_URL, IPZAN_AUTH)
    if _CUR_PROXY:
        if isinstance(_CUR_PROXY, dict):
            p = _CUR_PROXY.get("http", "")
            log(f"本账号使用品赞代理: {p.split('@')[-1] if '@' in p else p}")
        else:
            log(f"本账号使用直连代理: {str(_CUR_PROXY).split('@')[-1]}")
    log(f"===== 账号 {mask(token)} 开始 =====")

    # 1) 登录校验
    ok = False
    info = None
    log("正在请求 getUserInfo 校验登录...")
    try:
        info = api("/mine/getUserInfo", token, cookie, {"token": token}, devid, sess, base)
    except NetworkError as e:
        log(f"登录失败：{e}")
        return {"token": token, "ok": False, "video": "网络错误", "mall": "网络错误"}

    if info and info.get("status") == 200 and info.get("data"):
        ok = True
        d = info.get("data", {})
        who = d.get("mobile") or d.get("nickName") or d.get("code") or "未知"
        log(f"登录成功: {who} (role={d.get('role','')})")
    else:
        try:
            tl = api("/actEveryDay/task/list", token, cookie,
                     {"issueNo": "", "token": token}, devid, sess, base)
        except NetworkError as e:
            log(f"登录失败：{e}")
            return {"token": token, "ok": False, "video": "网络错误", "mall": "网络错误"}
        if tl and tl.get("status") == 200 and tl.get("data"):
            ok = True
            log("登录成功 (通过任务列表校验)")
        else:
            log(f"登录失败：token 可能已失效，请重新抓取。返回: {str(info)[:200]}")
            return {"token": token, "ok": False, "video": "token失效", "mall": "token失效"}

    # 2) 任务列表 + 期号
    try:
        enter = api("/actEveryDay/enter", token, cookie, {"token": token}, devid, sess, base)
    except NetworkError as e:
        log(f"获取任务列表失败：{e}")
        return {"token": token, "ok": True, "video": "网络错误", "mall": "网络错误"}
    issue_no = None
    org_issue_no = None
    last_org_issue_no = None  # 上一期(刚开奖)的全局期号，开奖提现应该用它
    last_award = None    # 上期开奖获利(已中奖金额元), 用于当期获利日志
    last_desc = ""
    if enter and enter.get("data"):
        ed = enter.get("data", {})
        issue_no = ed.get("issueNo") or (ed.get("issueInfo") or {}).get("issueNo")
        org_issue_no = (ed.get("issueInfo") or {}).get("orgIssueNo")
        lii = ed.get("lastIssueInfo") or {}
        if isinstance(lii, dict):
            last_award = lii.get("awardAmount")
            last_desc = lii.get("statusDesc") or ""
            last_org_issue_no = lii.get("lastOrgIssueNo")
    if not issue_no:
        tl = api("/actEveryDay/task/list", token, cookie,
                 {"issueNo": "", "token": token}, devid, sess, base)
        issue_no = tl.get("data", {}).get("issueNo") if tl else None
    # 开奖提现应针对上一期(已开奖)领奖：优先 lastIssueInfo.lastOrgIssueNo
    claim_issue = last_org_issue_no or org_issue_no
    log(f"当前期号 issueNo = {issue_no} (orgIssueNo={org_issue_no})")
    log(f"上一期(已开奖) orgIssueNo = {last_org_issue_no}  → 开奖提现期号使用: {claim_issue}")
    try:
        last_award_f = float(last_award) if last_award not in (None, "") else 0.0
    except (TypeError, ValueError):
        last_award_f = 0.0
    if last_desc in ("已中奖", None, "") and last_award_f > 0:
        log(f"上期开奖获利提示: {last_desc} ¥{last_award_f}")
    result = {"token": token, "ok": True, "video": "未执行", "jd": "未执行", "mall": "未执行", "signin": "未执行", "cashout": "未执行", "cashapp": "未执行", "cashali": "未执行"}
    result["_profit"] = last_award_f
    result["_profit_desc"] = (last_desc or "未中奖") if last_award_f > 0 else "未中奖"

    tl = api("/actEveryDay/task/list", token, cookie,
             {"issueNo": str(issue_no) if issue_no else "", "token": token}, devid, sess, base)
    tasks = (tl or {}).get("data", {}).get("taskList", []) if tl else []

    # 0) 签到 (actEveryDay/signIn) —— 今日已签则跳过
    if do_signin:
        si = (tl or {}).get("data", {}).get("signInInfo", {})
        if si.get("signedToday"):
            result["signin"] = "今日已签"
            log("[签到] 今日已签，跳过")
        elif not issue_no:
            log("[签到] 缺少 issueNo，跳过")
            result["signin"] = "缺少 issueNo"
        else:
            try:
                r = api("/actEveryDay/signIn", token, cookie,
                        {"issueNo": str(issue_no), "token": token}, devid, sess, base)
            except NetworkError as e:
                log(f"[签到] 调用异常: {e}")
                result["signin"] = "网络错误"
            else:
                if r and r.get("status") == 200:
                    d = r.get("data", {})
                    result["signin"] = f"完成 reward={d.get('rewardCount')} 连续{d.get('continuousDays')}天"
                    log(f"[签到] 完成: reward={d.get('rewardCount')} "
                        f"连续签到{d.get('continuousDays')}天 msg={r.get('msg')}")
                else:
                    result["signin"] = f"失败: {str(r)[:120]}"
                    log(f"[签到] 调用返回异常: {str(r)[:200]}")

    # 3) 看福利视频3次 (taskCode=6)
    video_task = next((t for t in tasks if t.get("taskCode") == 6), None)
    if not video_task:
        log("未找到 [看福利视频] 任务")
        result["video"] = "未找到任务"
    else:
        limit = video_task.get("limitCount") or 3
        done = video_task.get("completedCount") or 0
        log(f"[看福利视频] 已完成 {done}/{limit}")
        if done >= limit:
            result["video"] = f"已刷满 {done}/{limit}"
            log("看福利视频 已刷满，跳过")
        else:
            if not issue_no:
                log("看福利视频 缺少 issueNo，无法执行")
                result["video"] = "缺少 issueNo"
            else:
                cnt = done
                for i in range(limit - done):
                    try:
                        r = api("/actEveryDay/completeAdTask", token, cookie,
                                {"issueNo": str(issue_no), "token": token}, devid, sess, base)
                    except NetworkError as e:
                        log(f"  第 {cnt + 1} 次调用异常: {e}")
                        break
                    if not r or r.get("status") != 200:
                        log(f"  第 {cnt + 1} 次调用失败/已达上限，停止")
                        break
                    d = r.get("data", {})
                    cnt = d.get("currentVideoCount", cnt + 1)
                    log(f"  第 {cnt} 次完成: reward={d.get('rewardCount')} "
                        f"currentVideoCount={d.get('currentVideoCount')} "
                        f"limitCount={d.get('limitCount')}")
                    if d.get("currentVideoCount", 0) >= (d.get("limitCount") or limit):
                        break
                    if i < (limit - done - 1):
                        time.sleep(random.uniform(delay * 0.6, delay * 1.4))
                result["video"] = f"完成 {cnt}/{limit}"

    # 3.5) 浏览京东会场 (completeFlTask, taskCode=7)
    jd_task = next((t for t in tasks if t.get("taskCode") == 7), None)
    if not jd_task:
        log("未找到 [浏览京东会场] 任务")
        result["jd"] = "未找到任务"
    else:
        jd_done = jd_task.get("completedCount") or 0
        jd_limit = jd_task.get("limitCount") or 1
        log(f"[浏览京东会场] 已完成 {jd_done}/{jd_limit}")
        if jd_done >= jd_limit:
            result["jd"] = f"已刷满 {jd_done}/{jd_limit}"
            log("浏览京东会场 已刷满，跳过")
        elif not issue_no:
            log("浏览京东会场 缺少 issueNo，无法执行")
            result["jd"] = "缺少 issueNo"
        else:
            try:
                jr = api("/actEveryDay/completeFlTask", token, cookie,
                         {"issueNo": str(issue_no), "taskCode": "7", "token": token}, devid, sess, base)
            except NetworkError as e:
                log(f"[浏览京东会场] 调用异常: {e}")
                result["jd"] = "网络错误"
            else:
                if jr and jr.get("status") == 200 and jr.get("data"):
                    result["jd"] = f"完成 reward={jr.get('data').get('rewardCount')}"
                    log(f"[浏览京东会场] 完成: reward={jr.get('data').get('rewardCount')} "
                        f"msg={jr.get('msg')}")
                else:
                    result["jd"] = f"失败: {str(jr)[:100]}"
                    log(f"[浏览京东会场] 返回异常: {str(jr)[:180]}")

    # 4) 浏览福利商城 (getOtherTaskList 中 taskType=22)
    try:
        ot = api("/actEveryDay/getOtherTaskList", token, cookie, {"token": token}, devid, sess, base)
    except NetworkError as e:
        log(f"[浏览福利商城] 获取任务失败: {e}")
        result["mall"] = "网络错误"
        log(f"===== 账号 {mask(token)} 结束: {result} =====\n")
        return result

    mall = None
    if ot and ot.get("data"):
        for t in ot.get("data", {}).get("taskList", []):
            if t.get("taskType") == 22:
                mall = t
                break
    if mall and (mall.get("taskStatus") == 1 or
                 (mall.get("finishCount") or 0) >= (mall.get("taskLimitCount") or 1)):
        result["mall"] = "已完成"
        log("[浏览福利商城] 已完成，跳过")
    else:
        try:
            r = api("/actEveryDay/finishWatchTask", token, cookie,
                    {"taskType": "22", "token": token}, devid, sess, base)
        except NetworkError as e:
            log(f"[浏览福利商城] 调用异常: {e}")
            result["mall"] = "网络错误"
            log(f"===== 账号 {mask(token)} 结束: {result} =====\n")
            return result
        if r and r.get("status") == 200:
            d = r.get("data", {})
            result["mall"] = f"完成 reward={d.get('rewardCount')}"
            log(f"[浏览福利商城] 完成: reward={d.get('rewardCount')} msg={r.get('msg')}")
        else:
            result["mall"] = f"失败: {str(r)[:120]}"
            log(f"[浏览福利商城] 调用返回异常: {str(r)[:200]}")

    # 5) 开奖后提现 (drawResult + claimAll) —— 把上一期命中奖金领取到余额
    if do_cashout:
        # 领奖期号已在期号捕获阶段算好 = 上一期(已开奖)的 orgIssueNo (claim_issue)
        try:
            if not claim_issue:
                ent = api("/actEveryDay/enter", token, cookie, {"token": token}, devid, sess, base)
                ed = (ent or {}).get("data", {}) if ent else {}
                lii = ed.get("lastIssueInfo") or {}
                claim_issue = lii.get("lastOrgIssueNo") or (ed.get("issueInfo") or {}).get("orgIssueNo")
            if not claim_issue and issue_no:
                claim_issue = issue_no
        except NetworkError as e:
            log(f"[提现] 获取期号失败: {e}")
        if not claim_issue:
            log("[提现] 未取到有效期号，跳过")
            result["cashout"] = "缺少期号"
        else:
            # 查询开奖结果
            try:
                dr = api("/actEveryDay/issue/drawResult", token, cookie,
                         {"issueNo": str(claim_issue), "token": token}, devid, sess, base)
            except NetworkError as e:
                log(f"[提现] 查询开奖失败: {e}")
                result["cashout"] = "网络错误"
            else:
                data = (dr or {}).get("data", {}) if dr else {}
                has_claimed = data.get("hasClaimed")
                status_ok = bool(dr and dr.get("status") == 200 and data)
                if not status_ok:
                    log(f"[提现] drawResult 返回异常: {str(dr)[:200]}")
                    result["cashout"] = f"查询异常: {str(dr)[:60]}"
                elif has_claimed == 1:
                    result["cashout"] = "已提现"
                    log(f"[提现] 本期已领取过，跳过")
                else:
                    # 统计本期可领取的命中金额。
                    # 注意: hasClaimed=0 说明尚未 claimAll；betDetails 里 awardAmount>0 且 settled 的注即为应领取奖金。
                    # takeStatus 不可作为"是否已领"依据(实测中奖注=2表示已结算待领，未中奖注=1)，故不据此过滤。
                    winnings = [
                        b for b in data.get("betDetails", [])
                        if b.get("status") == "settled"
                        and (b.get("awardAmount") or 0) > 0
                    ]
                    total = sum(float(b.get("awardAmount") or 0) for b in winnings)
                    if total <= 0:
                        result["cashout"] = "无奖金"
                        log(f"[提现] 本期无未领取奖金 (hasClaimed={has_claimed})，跳过")
                    else:
                        try:
                            ca = api("/actEveryDay/claimAll", token, cookie,
                                     {"issueNo": str(claim_issue), "token": token}, devid, sess, base)
                        except NetworkError as e:
                            log(f"[提现] claimAll 调用异常: {e}")
                            result["cashout"] = "网络错误"
                        else:
                            cd = (ca or {}).get("data", {}) if ca else {}
                            if ca and ca.get("status") == 200 and cd:
                                amt = cd.get("claimAmount")
                                bal_after = cd.get("balanceAfter")
                                result["cashout"] = f"提现 ¥{amt} 余额 ¥{bal_after}"
                                log(f"[提现] 成功领取 ¥{amt}，当前余额 ¥{bal_after} "
                                    f"(预期{total}) recordId={cd.get('recordId')}")
                            else:
                                result["cashout"] = f"提现失败: {str(ca)[:120]}"
                                log(f"[提现] claimAll 返回异常: {str(ca)[:200]}")

    # 6) 网页余额 -> app 余额（有多少提多少）
    if do_cashapp:
        # 查网页可提现余额
        try:
            rb = api("/actEveryDay/balance", token, cookie, {"token": token}, devid, sess, base)
        except NetworkError as e:
            log(f"[余额提现] 查询余额失败: {e}")
            result["cashapp"] = "网络错误"
        else:
            rd = (rb or {}).get("data", {}) if rb else {}
            if not (rb and rb.get("status") == 200 and "balance" in rd):
                result["cashapp"] = f"查询异常: {str(rb)[:80]}"
                log(f"[余额提现] balance 返回异常: {str(rb)[:160]}")
            else:
                try:
                    bal = float(rd.get("balance") or 0)
                except (TypeError, ValueError):
                    bal = 0.0
                stop_days = rd.get("withdrawStopDay") or ""
                today = time.strftime("%d").lstrip("0") or "0"
                in_stop = any(d.strip() == today for d in str(stop_days).split(","))
                if bal <= 0:
                    result["cashapp"] = "无可提余额"
                    log(f"[余额提现] 网页余额 ¥{bal}，无余额可提，跳过")
                elif in_stop:
                    result["cashapp"] = f"今日({today})停提"
                    log(f"[余额提现] 今天({today}号)为停提日({stop_days})，跳过")
                else:
                    try:
                        wd = api("/actEveryDay/withdraw", token, cookie,
                                 {"amount": str(bal), "token": token}, devid, sess, base)
                    except NetworkError as e:
                        log(f"[余额提现] withdraw 调用异常: {e}")
                        result["cashapp"] = "网络错误"
                    else:
                        wrd = (wd or {}).get("data", {}) if wd else {}
                        ok = bool(wd and wd.get("status") == 200 and wrd.get("success"))
                        if ok:
                            before = wrd.get("balanceBefore")
                            after = wrd.get("balanceAfter")
                            result["cashapp"] = f"提 ¥{before} -> app，余 ¥{after}"
                            log(f"[余额提现] 成功：¥{before} 已提入 app 余额，余额剩 ¥{after} "
                                f"(recordId={wrd.get('recordId')})")
                        else:
                            result["cashapp"] = f"提现失败: {str(wd)[:100]}"
                            log(f"[余额提现] withdraw 返回异常: {str(wd)[:180]}")


# ---------- 主程序 ----------
def parse_credentials():
    """解析本次运行要用的账号清单。

    返回 (login_list, mode)：
      login_list 中每项为 dict：
        - token 模式: {"token":..., "cookie":...}
        - 账号密码模式: {"account":..., "password":...}
      mode: "password" 或 "token"。无配置返回 ([], None)。

    账号密码格式（HSRJ_ACCOUNTS，多账号每行一个）：
        手机号#密码
        13800138000#abc123
        13900139000#xyz789
    """
    raw_acc = os.environ.get("HSRJ_ACCOUNTS", "").strip()
    raw_t = os.environ.get("HSRJ_TOKEN", "").strip()

    # 优先账号密码（手机号#密码，每行一个）
    if raw_acc:
        out = []
        for line in re.split(r"[\r\n]+", raw_acc):
            line = line.strip()
            if not line:
                continue
            # 兼容分隔符：# 、 : 、 空格
            sep = "#" if "#" in line else (":" if ":" in line else None)
            if sep:
                ac, _, pwd = line.partition(sep)
                out.append({"account": ac.strip(), "password": pwd.strip()})
            else:
                out.append({"account": line, "password": ""})
        return out, "password"

    # 其次 token
    if raw_t:
        toks = [x.strip() for x in re.split(r"[\n&]", raw_t) if x.strip()]
        raw_c = os.environ.get("HSRJ_COOKIE", "").strip()
        cks = [x.strip() for x in re.split(r"[\n&]", raw_c) if x.strip()] if raw_c else []
        out = []
        for i, t in enumerate(toks):
            ck = cks[i] if i < len(cks) else (cks[0] if cks else "")
            out.append({"token": t, "cookie": ck})
        return out, "token"

    return [], None

def emit_account_results(summary, creds, mode):
    """HSRJ_JSON=1 时：为网页版输出每账号结构化结果。

    格式: ##HSRJ## {json}
      json: { "phone": 完整手机号(用于回写数据库), "done": bool,
              "signin": bool, "video": bool, "jd": bool, "mall": bool,
              "win": float(上期获利元), "ok": bool }
    """
    import json as _json
    # 把 summary 与 creds 对齐（password 模式下按手机号匹配）
    for i, s in enumerate(summary):
        if mode == "password" and i < len(creds):
            phone = creds[i].get("account", "")
        else:
            phone = ""
        # 任务是否完成判定（依据 result 里的状态串）
        def _is_done(val):
            v = str(val or "")
            return ("完成" in v or "已刷满" in v or "已签" in v or
                    "已完成" in v or "完成 reward" in v)
        out = {
            "phone": phone,
            "ok": bool(s.get("ok")),
            "done": False,
            "signin": _is_done(s.get("signin")),
            "video": _is_done(s.get("video")),
            "jd": _is_done(s.get("jd")),
            "mall": _is_done(s.get("mall")),
            "win": float(s.get("_profit") or 0.0),
        }
        out["done"] = all([out["signin"], out["video"], out["jd"], out["mall"]])
        print("##HSRJ## " + _json.dumps(out, ensure_ascii=False), flush=True)


def main():
    creds, mode = parse_credentials()
    if not creds:
        log("未配置登录账号，退出。请设置以下任一：")
        log("  方式A(账号密码): export HSRJ_ACCOUNTS='手机号#密码'   # 多账号每行一个")
        log("  方式B(直接token): export HSRJ_TOKEN='64fa8..._1305021836_2'")
        return

    devid = os.environ.get("HSRJ_DEVICEID", DEF_DEVICEID).strip()
    sess = os.environ.get("HSRJ_SESSIONID", DEF_SESSIONID).strip()
    delay = float(os.environ.get("HSRJ_DELAY", "6"))
    do_signin = os.environ.get("HSRJ_DO_SIGNIN", "1").strip() not in ("0", "false", "False")
    do_cashout = os.environ.get("HSRJ_DO_CASHOUT", "1").strip() not in ("0", "false", "False")
    do_cashapp = os.environ.get("HSRJ_DO_CASHAPP", "1").strip() not in ("0", "false", "False")
    do_cashali = os.environ.get("HSRJ_DO_CASHALI", "1").strip() not in ("0", "false", "False")
    base = os.environ.get("HSRJ_BASE", DEFAULT_BASE).strip().rstrip("/")
    area_code = os.environ.get("HSRJ_AREA_CODE", "86").strip()
    proxy = os.environ.get("HSRJ_PROXY") or os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")

    # 启动网络诊断
    if DOMAIN in base:
        try:
            cached_ip = socket.gethostbyname(DOMAIN)
            log(f"DNS 解析 {DOMAIN} -> {cached_ip}")
        except Exception as e:
            log(f"DNS 解析 {DOMAIN} 失败: {e}（将尝试 IP 直连兜底）")

    desc = "账号密码" if mode == "password" else "token"
    log(f"共 {len(creds)} 个账号({desc}模式)，开始执行...  (base={base})\n")
    summary = []
    for i, cred in enumerate(creds, start=1):
        token = None
        cookie = None
        who = ""
        acct_proxy = None   # 本账号品赞代理 dict（或直连代理字符串）
        # 若启用品赞，每账号先提取独立IP
        if IPZAN_URL:
            acct_proxy = get_ipzan_proxy(IPZAN_URL, IPZAN_AUTH)
            if not acct_proxy:
                log(f"[{i}/{len(creds)}] 品赞代理提取失败，本账号直连")
        elif proxy:
            acct_proxy = proxy  # 直连代理（字符串），品赞未启用
        try:
            if mode == "password":
                ac = cred["account"]
                who = mask_phone(ac) if ac else ac
                log(f"===== [{i}/{len(creds)}] 账号 {who} 登录中 =====")
                new_tok = login_via_account(ac, cred.get("password", ""), area_code, acct_proxy)
                if not new_tok:
                    log(f"[{i}/{len(creds)}] {who} 账号密码登录失败，跳过")
                    summary.append({"token": who, "ok": False,
                                    "video": "登录失败", "mall": "登录失败",
                                    "signin": "未执行", "_who": who})
                    continue
                token = new_tok
                who = mask_phone(ac) if ac else ""
                log(f"[{i}/{len(creds)}] {ac[:3]}**** 登录成功, token={mask(token)}")
            else:
                token = cred["token"]
                cookie = cred.get("cookie", "")
                who = mask(token)

            if not token:
                continue
            res = do_account(token, cookie, devid, sess, delay, base, do_signin, do_cashout, do_cashapp, do_cashali,
                             acct_proxy=acct_proxy)
            if who:
                res["_who"] = who
        except NetworkError as ne:
            log(f"[{i}/{len(creds)}] 账号执行网络错误: {ne}")
            res = {"token": mask(token or who or ""), "ok": False,
                   "video": "网络错误", "mall": "网络错误", "signin": "未执行"}
        except Exception as e:
            log(f"[{i}/{len(creds)}] 账号执行异常: {e}")
            res = {"token": mask(token or who or ""), "ok": False,
                   "video": "异常", "mall": "异常", "signin": "未执行"}
        if res:
            summary.append(res)

    # ---- 面向网页版：每账号输出一行结构化结果（HSRJ_JSON=1 时开启）----
    if os.environ.get("HSRJ_JSON", "0").strip() == "1":
        emit_account_results(summary, creds, mode)

    # 汇总通知
    if summary:
        lines = []
        total_profit = 0.0
        for s in summary:
            tag = s.get("_who") or mask(s.get("token", ""))
            profit = float(s.get("_profit") or 0.0)
            total_profit += profit
            lines.append(f"账号 {tag}: "
                         f"签到[{s.get('signin')}] 视频[{s.get('video')}] 京东[{s.get('jd')}] "
                         f"商城[{s.get('mall')}] 开奖提现[{s.get('cashout')}] "
                         f"余额提现[{s.get('cashapp')}] 支付宝提现[{s.get('cashali')}] 上期获利 ¥{profit:g}")
        # 单独打印每账号获利 + 总获利
        log("---- 上期获利明细 ----")
        for s in summary:
            tag = s.get("_who") or mask(s.get("token", ""))
            profit = float(s.get("_profit") or 0.0)
            log(f"  {tag}: 上期获利 ¥{profit:g}")
        log(f"  -------- 总账号获利合计: ¥{total_profit:g} --------")
        lines.append("")
        lines.append(f"🏆 总账号获利合计: ¥{total_profit:g}（{len(summary)} 个账号）")
        title = "花生加 每日任务"
        content = "\n".join(lines)
        log("---- 汇总 ----\n" + content)
        notify(title, content)

if __name__ == "__main__":
    main()


# 当前脚本来自于 http://script.345yun.cn 脚本库下载！
# 当前脚本来自于 http://2.345yun.cn 脚本库下载！
# 当前脚本来自于 http://2.345yun.cc 脚本库下载！
# 脚本库官方QQ群1群: 429274456
# 脚本库官方QQ群2群: 1077801222
# 脚本库官方QQ群3群: 433030897
# 脚本库中的所有脚本文件均来自热心网友上传和互联网收集。
# 脚本库仅提供文件上传和下载服务，不提供脚本文件的审核。
# 您在使用脚本库下载的脚本时自行检查判断风险。
# 所涉及到的 账号安全、数据泄露、设备故障、软件违规封禁、财产损失等问题及法律风险，与脚本库无关！均由开发者、上传者、使用者自行承担。