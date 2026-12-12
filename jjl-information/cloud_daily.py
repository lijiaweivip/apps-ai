#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JJL资讯简报 · 云端每日推送（完全自包含，零本地文件依赖）
=========================================================
运行环境：WorkBuddy 云端沙箱（能联网、能跑 Python，访问不到本机文件）
凭据：全部通过环境变量注入，不写死在脚本里。

环境变量：
  JJL_DT_APP_ID     钉钉企业内部应用 Client ID（= robotCode）
  JJL_DT_APP_SECRET 钉钉 Client Secret
  JJL_DT_USER_ID    接收人 userId
  JJL_GH_TOKEN      GitHub PAT（apps-ai 仓库 Contents 读写）
  JJL_DATE          北京时间日期 YYYY-MM-DD（由调用方/prompt 传入，可选，默认取北京时间当天）

职责：
  1. 北京时间闸门（07:00-09:59 才执行）+ 幂等（GitHub 仓库当日标记文件）
  2. 从同目录读取三个输入文件：jjl-news-MMDD.md / jjl-golden-MMDD.txt / jjl-podcast-MMDD.txt
     （这三个文件由云端 prompt 在调用本脚本前联网检索并生成）
  3. 尝试合成播客音频（edge-tts），上传 GitHub → jsDelivr 链接；失败则降级为纯文字
  4. 组装 Markdown 简报，通过钉钉企业机器人单聊接口推送

依赖：仅 Python 标准库。edge-tts 为可选（缺失或失败自动降级，不影响文字推送）。
"""
import os, sys, json, base64, subprocess, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

APP_ID = os.environ.get("JJL_DT_APP_ID", "")
APP_SECRET = os.environ.get("JJL_DT_APP_SECRET", "")
USER_ID = os.environ.get("JJL_DT_USER_ID", "")
GH_TOKEN = os.environ.get("JJL_GH_TOKEN", "")
REPO = "lijiaweivip/apps-ai"
FOLDER = "jjl-information"
MARK_PREFIX = ".jjl-sent-"

CST = timezone(timedelta(hours=8))


def log(*a):
    print(*a, flush=True)


def http_json(url, method="GET", body=None, headers=None, timeout=60):
    data = None
    hdr = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        hdr.update(headers)
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdr, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")
    except Exception as e:
        return -1, {"error": str(e)}


def beijing_now():
    return datetime.now(CST)


def gh_headers():
    return {"Authorization": "Bearer " + GH_TOKEN,
            "Accept": "application/vnd.github+json"}


def gh_get_file(path):
    """读取仓库文件，返回 (sha, content) 或 (None, None)"""
    url = "https://api.github.com/repos/%s/contents/%s" % (REPO, path)
    st, d = http_json(url, headers=gh_headers())
    if st == 200 and isinstance(d, dict) and "content" in d:
        return d.get("sha"), d.get("content")
    return None, None


def gh_put_file(path, content_bytes, message):
    """新建或覆盖仓库文件"""
    url = "https://api.github.com/repos/%s/contents/%s" % (REPO, path)
    sha, _ = gh_get_file(path)
    body = {"message": message,
            "content": base64.b64encode(content_bytes).decode(),
            "branch": "main"}
    if sha:
        body["sha"] = sha
    st, d = http_json(url, method="PUT", body=body, headers=gh_headers())
    return st == 200 or st == 201, d


def get_dingtalk_token():
    url = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
    st, d = http_json(url, method="POST",
                      body={"appKey": APP_ID, "appSecret": APP_SECRET})
    tok = d.get("accessToken")
    if not tok:
        log("[ERROR] 获取钉钉 accessToken 失败:", json.dumps(d, ensure_ascii=False)[:300])
    return tok


def send_dingtalk_md(token, title, text):
    url = "https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend"
    body = {
        "robotCode": APP_ID,
        "userIds": [USER_ID],
        "msgKey": "sampleMarkdown",
        "msgParam": json.dumps({"title": title, "text": text}, ensure_ascii=False),
    }
    st, d = http_json(url, method="POST", body=body,
                      headers={"x-acs-dingtalk-access-token": token})
    ok = st == 200 and isinstance(d, dict) and bool(d.get("processQueryKey"))
    return ok, st, d


def try_synth_audio(script_path, date_str, mmdd):
    """可选：合成播客音频。返回 jsDelivr URL 或 None（失败则降级）"""
    try:
        import edge_tts
    except Exception as e:
        log("[AUDIO] edge-tts 不可用，降级为纯文字:", e)
        return None
    try:
        import asyncio

        text = open(script_path, encoding="utf-8").read()
        m1 = "接下来是今天的金句"
        m2 = "今天的 JJL 资讯简报就到这里"
        i1, i2 = text.index(m1), text.index(m2)
        parts = [(text[:i1].strip(), "zh-CN-YunyangNeural", "+5%"),
                 (text[i1:i2].strip(), "zh-CN-XiaoxiaoNeural", "-8%"),
                 (text[i2:].strip(), "zh-CN-YunyangNeural", "+0%")]

        async def synth_all():
            blobs = []
            for idx, (t, voice, rate) in enumerate(parts):
                p = "/tmp/jjl_%d.mp3" % idx
                await edge_tts.Communicate(t, voice, rate=rate).save(p)
                blobs.append(open(p, "rb").read())
                os.remove(p)
            return b"".join(blobs)

        raw = asyncio.run(synth_all())
        # 可选 1.1x 变速：有 ffmpeg 就变，没有就用原速
        final = raw
        try:
            import imageio_ffmpeg
            ff = imageio_ffmpeg.get_ffmpeg_exe()
            open("/tmp/jjl_raw.mp3", "wb").write(raw)
            r = subprocess.run([ff, "-y", "-i", "/tmp/jjl_raw.mp3",
                                "-filter:a", "atempo=1.1", "-codec:a", "libmp3lame",
                                "-b:a", "48k", "/tmp/jjl_final.mp3"],
                               capture_output=True, timeout=180)
            if r.returncode == 0:
                final = open("/tmp/jjl_final.mp3", "rb").read()
            for p in ("/tmp/jjl_raw.mp3", "/tmp/jjl_final.mp3"):
                if os.path.exists(p):
                    os.remove(p)
        except Exception as e:
            log("[AUDIO] 变速跳过，用原速:", e)

        remote = "%s/jjl-podcast-%s.mp3" % (FOLDER, mmdd)
        ok, resp = gh_put_file(remote, final, "cloud: add podcast %s" % date_str)
        if not ok:
            log("[AUDIO] 上传失败:", json.dumps(resp, ensure_ascii=False)[:300])
            return None
        log("[AUDIO] 上传成功:", remote)
        return "https://cdn.jsdelivr.net/gh/%s@main/%s" % (REPO, remote)
    except Exception as e:
        log("[AUDIO] 合成异常，降级为纯文字:", e)
        return None


def main():
    now = beijing_now()
    date_str = os.environ.get("JJL_DATE") or now.strftime("%Y-%m-%d")
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    mmdd = dt.strftime("%m%d")
    week = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][dt.weekday()]

    # 0. 北京时间闸门
    if not (7 <= now.hour < 10):
        log("SKIP: 当前北京时间 %s %02d:xx，不在 07:00-09:59 执行窗口。" % (now.strftime("%Y-%m-%d"), now.hour))
        return 0

    # 0b. 幂等：GitHub 仓库当日标记
    marker = "%s/%s%s" % (FOLDER, MARK_PREFIX, dt.strftime("%Y%m%d"))
    sha, _ = gh_get_file(marker)
    if sha:
        log("SKIP: %s 今日已推送（仓库标记存在）。" % date_str)
        return 0

    # 1. 读取输入文件（prompt 生成）
    base_dir = os.environ.get("JJL_WORKDIR", ".")
    news_path = os.path.join(base_dir, "jjl-news-%s.md" % mmdd)
    golden_path = os.path.join(base_dir, "jjl-golden-%s.txt" % mmdd)
    script_path = os.path.join(base_dir, "jjl-podcast-%s.txt" % mmdd)
    for p in (news_path, golden_path):
        if not os.path.exists(p):
            log("[ERROR] 缺少输入文件:", p)
            return 1
    news = open(news_path, encoding="utf-8").read().strip()
    golden = open(golden_path, encoding="utf-8").read().strip()
    source = "来源整理：「互联网·小吉」%s" % date_str

    log("[1/4] 北京时间 %s %s %s，开始执行。" % (date_str, week, now.strftime("%H:%M")))

    # 2. 音频（可选）
    audio_url = None
    if os.path.exists(script_path):
        audio_url = try_synth_audio(script_path, date_str, mmdd)
    log("[2/4] 音频:", audio_url or "降级为纯文字")

    # 3. 组装 Markdown
    lines = [
        "## JJL资讯简报",
        "",
        "每天一分钟 · 知晓天下事",
        "",
        "**%s %s**" % (date_str, week),
        "",
        "---",
        "",
        news,
        "",
        "---",
        "",
        "**【金句】**%s" % golden,
        "",
    ]
    if audio_url:
        lines += ["---", "", "🎧 [收听今日播客](%s)" % audio_url, ""]
    lines += ["---", "", source]
    md_text = "\n".join(lines)
    title = "JJL资讯简报 %d月%d日 %s（含播客）" % (dt.month, dt.day, week) if audio_url \
        else "JJL资讯简报 %d月%d日 %s" % (dt.month, dt.day, week)

    # 4. 推送钉钉单聊
    token = get_dingtalk_token()
    if not token:
        log("[ERROR] 钉钉凭据无效，推送中止。请核对 App ID / AppSecret。")
        return 2
    ok, st, resp = send_dingtalk_md(token, title, md_text)
    if not ok:
        log("[ERROR] 钉钉推送失败:", st, json.dumps(resp, ensure_ascii=False)[:400])
        return 3
    log("[3/4] 钉钉推送成功。processQueryKey:", resp.get("processQueryKey"))

    # 5. 写幂等标记
    ok2, _ = gh_put_file(marker, (date_str + " pushed\n").encode(),
                         "cloud: mark sent %s" % date_str)
    log("[4/4] 标记写入:", "OK" if ok2 else "FAIL")
    log("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
