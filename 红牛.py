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

# -*- coding: utf-8 -*-
"""
🐂 红牛瓶盖扫码最终版（广东21市 + 广西8市 共29市定位）
✅ 核心规则（完全按你的要求校准）：
   - 返回含「领取成功」→ 🎟️ 领取成功（1元换购券，无括号内容）
   - 返回含「获得积分奖励/获得积分」→ 🎉 获得积分奖励（无括号内容）
   - 返回含「谢谢/没有中奖」→ 🙏 谢谢品尝
   - 返回含「已兑换/无效/重复」→ ❌ 废码
✅ 定位支持：广东全部21市 + 广西8市 = 共29市随机定位
✅ 功能：每账号6次限制、自动删码、随机延迟、多账号支持
"""
import os
import sys
import json
import time
import random
import requests

# ================= 📝 基础配置 =================
# 账号环境变量名（格式：备注@authorization，多账号换行添加）
ENV_NAME = "hongniu_zh"
# 城市环境变量名（格式：广州市/深圳市/南宁市等，不填则随机29市）
CITY_ENV = "hongniu_city"
# 瓶盖码文件名
CODE_FILE = "红牛瓶盖.txt"
# 单账号每日最大扫码次数（红牛官方限制）
MAX_SCAN = 6
# 请求超时时间（秒）
REQUEST_TIMEOUT = 15

# ================= 🗺️ 广东21市 + 广西8市 精确坐标库 =================
# 数据来源：高德地图官方坐标 + 多源交叉校验
# 格式：城市名 → (纬度, 经度)，保留5位小数
CITY_COORDS = {
    # ============ 广东省21市 ============
    "广州市":   (23.12005, 113.30765),
    "深圳市":   (22.54605, 114.02597),
    "珠海市":   (22.25691, 113.56245),
    "汕头市":   (23.38391, 116.72865),
    "佛山市":   (23.03509, 113.13403),
    "韶关市":   (24.80296, 113.59446),
    "湛江市":   (21.25746, 110.36507),
    "肇庆市":   (23.07866, 112.47965),
    "江门市":   (22.57512, 113.07813),
    "茂名市":   (21.66823, 110.93125),
    "惠州市":   (23.11354, 114.41066),
    "梅州市":   (24.30457, 116.12640),
    "汕尾市":   (22.77873, 115.37292),
    "河源市":   (23.75725, 114.71372),
    "阳江市":   (21.87152, 111.97701),
    "清远市":   (23.69847, 113.04077),
    "东莞市":   (23.04302, 113.76343),
    "中山市":   (22.54518, 113.42206),
    "潮州市":   (23.66181, 116.63008),
    "揭阳市":   (23.54800, 116.37950),
    "云浮市":   (22.93798, 112.05095),
    # ============ 广西区8市 ============
    "南宁市":   (22.81775, 108.36637),
    "百色市":   (23.89774, 106.61628),
    "玉林市":   (22.65389, 110.18096),
    "贵港市":   (23.09360, 109.60215),
    "北海市":   (21.47334, 109.11925),
    "钦州市":   (21.96713, 108.62417),
    "防城港市": (21.61463, 108.34548),
    "梧州市":   (23.47480, 111.29760),
}

# 省份分组（方便日志显示）
GUANGDONG_CITIES = [k for k in CITY_COORDS.keys() if k in {
    "广州市","深圳市","珠海市","汕头市","佛山市","韶关市","湛江市",
    "肇庆市","江门市","茂名市","惠州市","梅州市","汕尾市","河源市",
    "阳江市","清远市","东莞市","中山市","潮州市","揭阳市","云浮市"}]
GUANGXI_CITIES = [k for k in CITY_COORDS.keys() if k in {
    "南宁市","百色市","玉林市","贵港市","北海市","钦州市","防城港市","梧州市"}]

# ================= 📱 请求头配置（模拟真实iPhone微信） =================
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6_2 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
    "MicroMessenger/8.0.62(0x18003e26) NetType/WIFI Language/zh_CN"
)
REFERER = "https://servicewechat.com/wxbb29c5aec689152.html"

# ================= 🛠️ 工具函数 =================
def log(msg):
    """带时间戳的日志输出"""
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

def get_location():
    """
    📍 获取定位：
    1. 优先读环境变量 hongniu_city（如"广州市"/"南宁市"）
    2. 指定省份关键词（如"广东"/"广西"）→ 在该省范围内随机
    3. 什么都不填 → 29市中随机
    加微小偏移模拟真人
    """
    target = os.environ.get(CITY_ENV, "").strip()
    
    if target in CITY_COORDS:
        # 精确指定了某个城市
        city_name = target
        province = "广东省" if city_name in GUANGDONG_CITIES else "广西区"
    elif "广东" in target:
        city_name = random.choice(GUANGDONG_CITIES)
        province = "广东省"
    elif "广西" in target:
        city_name = random.choice(GUANGXI_CITIES)
        province = "广西区"
    else:
        # 完全随机：29市中选
        city_name = random.choice(list(CITY_COORDS.keys()))
        province = "广东省" if city_name in GUANGDONG_CITIES else "广西区"
        log(f"⚠️ 未指定城市，随机定位到：{province}·{city_name}")
    
    lat_base, lng_base = CITY_COORDS[city_name]
    # 加±0.0005的随机偏移，避免固定坐标被风控
    lat = lat_base + random.uniform(-0.0005, 0.0005)
    lng = lng_base + random.uniform(-0.0005, 0.0005)
    log(f"📍 定位成功：{province}·{city_name}（纬度:{lat:.5f}，经度:{lng:.5f}）")
    return lat, lng

def load_accounts():
    """📖 从环境变量读取账号，支持多账号"""
    env_str = os.environ.get(ENV_NAME, "").strip()
    if not env_str:
        log(f"❌ 未找到环境变量「{ENV_NAME}」，请检查配置！")
        sys.exit(1)
    
    accounts = []
    for line in env_str.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line and line.index("=") < 20:  # 跳过系统KEY=VALUE格式变量
            continue
        parts = line.split("@")
        if len(parts) >= 2:
            accounts.append({
                "name": parts[0],
                "auth": parts[1]
            })
    
    if not accounts:
        log(f"❌ 账号格式错误！正确格式：备注@authorization")
        sys.exit(1)
    log(f"👤 成功加载 {len(accounts)} 个账号")
    return accounts

def load_codes():
    """📂 读取瓶盖码，兼容青龙多目录环境"""
    possible_paths = [
        CODE_FILE,
        f"/ql/data/scripts/{CODE_FILE}",
        f"/ql/scripts/{CODE_FILE}"
    ]
    for path in possible_paths:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                codes = [line.strip() for line in f if line.strip() and len(line.strip()) > 5]
            log(f"📂 从 {path} 读取到 {len(codes)} 个瓶盖码")
            return codes, path
    
    log(f"❌ 找不到瓶盖码文件「{CODE_FILE}」，请检查路径！")
    sys.exit(1)

def save_codes(codes, path):
    """💾 实时保存剩余码，确保已扫的码自动删除"""
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(codes))
    except Exception as e:
        log(f"⚠️ 保存码文件失败：{e}")

def extract_code(raw_code):
    """从完整链接提取纯瓶盖码（自动处理HTTP前缀）"""
    code = raw_code.strip()
    if "://" in code:
        code = code.split("://", 1)[1]
    if "/" in code:
        code = code.split("/", 1)[1]
    if "?" in code:
        code = code.split("?", 1)[0]
    return code.strip()

def send_scan_request(auth, code, lat, lng):
    """🚀 发送扫码请求，返回原始响应"""
    url = "https://txc.y1b.cn/api2/cscan/qr"
    headers = {
        "Host": "txc.y1b.cn",
        "Content-Type": "application/json",
        "authorization": auth,
        "User-Agent": UA,
        "Referer": REFERER,
    }
    payload = {
        "code": f"HTTP://4XV.CN/{code}",  # 必须拼接官方前缀
        "longitude": round(lng, 5),        # 经度保留5位小数
        "latitude": round(lat, 5)          # 纬度保留5位小数
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=REQUEST_TIMEOUT)
        return resp.text
    except Exception as e:
        return f'{{"code":"-1","msg":"请求异常:{str(e)}"}}'

def parse_result(resp_text):
    """🎯 核心判断逻辑（完全按你的要求校准，无多余括号内容）"""
    try:
        data = json.loads(resp_text)
        code = str(data.get("code", "-1"))
        msg = str(data.get("msg", "") or data.get("message", ""))
    except:
        if resp_text.strip().startswith("<"):
            return "error", "❌ 返回HTML页面，接口可能被拦截"
        return "error", "❌ 响应解析失败"

    # ✅ 优先级1：领取成功 = 1元换购券（仅显示固定文案）
    if "领取成功" in msg:
        return "exchange", "🎟️ 领取成功"
    
    # ✅ 优先级2：获得积分 = 积分奖励（仅显示固定文案，无括号）
    if "获得积分奖励" in msg or "获得积分" in msg:
        return "points", "🎉 获得积分奖励"
    
    # ✅ 优先级3：谢谢品尝/未中奖
    if any(k in msg for k in ["谢谢", "没有中奖", "未中"]) or code == "0":
        return "miss", "🙏 谢谢品尝"
    
    # ✅ 优先级4：废码（已兑换/无效/重复）
    if any(k in msg for k in ["已兑换", "无效", "重复", "已被"]):
        return "invalid", f"❌ {msg}"
    
    # ✅ 优先级5：鉴权失效
    if any(k in msg for k in ["未登录", "失效", "登录"]):
        return "expired", f"🔑 {msg}"
    
    # ✅ 优先级6：其他中奖兜底
    if code in ("1", "200", "3", "success") or any(k in msg for k in ["中奖", "恭喜"]):
        return "win", "🎊 中奖啦"
    
    # ❓ 未知情况兜底
    return "unknown", f"❓ 未知返回：{msg[:30]}"

# ================= 🎬 主流程 =================
def main():
    log("=== 🐂 红牛瓶盖扫码 · 广东21市+广西8市 共29市定位版启动 ===")
    lat, lng = get_location()
    accounts = load_accounts()
    codes, code_path = load_codes()
    log(f"👤 账号数：{len(accounts)} | 🔑 瓶盖码数：{len(codes)}")

    for idx, acc in enumerate(accounts, 1):
        acc_name = acc["name"]
        auth = acc["auth"]
        log(f"\n--- 📱 账号[{idx}] {acc_name} 开始执行 ---")
        
        exchange_cnt = points_cnt = miss_cnt = invalid_cnt = error_cnt = 0
        scanned = 0

        while codes and scanned < MAX_SCAN:
            raw_code = codes.pop(0)
            pure_code = extract_code(raw_code)
            scanned += 1
            print(f"[{scanned}/{MAX_SCAN}] 🔍 {pure_code}", end="", flush=True)

            resp = send_scan_request(auth, pure_code, lat, lng)
            res_type, res_msg = parse_result(resp)

            if res_type == "expired":
                print(f" -> {res_msg}")
                codes.insert(0, raw_code)  # 鉴权失效，把码放回队列
                save_codes(codes, code_path)
                log("🔑 鉴权失效，停止当前账号执行")
                break
            elif res_type == "exchange":
                exchange_cnt += 1
                print(f" -> {res_msg}")
            elif res_type == "points":
                points_cnt += 1
                print(f" -> {res_msg}")
            elif res_type == "miss":
                miss_cnt += 1
                print(f" -> {res_msg}")
            elif res_type == "invalid":
                invalid_cnt += 1
                print(f" -> {res_msg}")
            elif res_type == "error":
                error_cnt += 1
                print(f" -> {res_msg}")
                codes.append(raw_code)  # 出错，把码放回队尾重试
            elif res_type == "win":
                points_cnt += 1  # 其他中奖归为积分统计
                print(f" -> {res_msg}")
            else:
                points_cnt += 1  # 未知类型保守计入积分
                print(f" -> {res_msg}")

            # 💾 每次扫码后立即保存，确保已扫的码永久删除
            save_codes(codes, code_path)

            # ⏱️ 随机延迟3-8秒，模拟真人操作，避免风控
            if codes and scanned < MAX_SCAN:
                delay = random.uniform(3, 8)
                time.sleep(delay)

        log(
            f"📊 账号[{idx}] 执行完成："
            f"🎟️换购{exchange_cnt} 🎉积分{points_cnt} 🙏谢谢{miss_cnt} "
            f"❌废码{invalid_cnt} ⚠️错误{error_cnt} | 剩余码{len(codes)}"
        )

    log("\n=== 🏁 所有账号执行完毕 ===")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("\n⏹️ 用户手动中断，程序退出")
    except SystemExit:
        raise
    except Exception as e:
        log(f"💥 程序发生未知异常：{str(e)}")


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