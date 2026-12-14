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
  4. 推送钉钉单聊 AI 卡片（A2UI 单卡片：emoji 排版文字 + AudioPlayer 内嵌播放）；
     卡片接口失败时自动降级为 Markdown 消息，保证每日必达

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
    """兜底：Markdown 单聊消息（AI 卡片失败时降级用）"""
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


COVER_URL = "https://cdn.jsdelivr.net/gh/%s@main/%s/jjl-podcast-cover-v3.png" % (REPO, FOLDER)
CATALOG_ID = "https://dingtalk.com/card/a2ui/catalogs/public/catalog.json"


def send_dingtalk_aicard(token, news, golden, source, date_str, week, mmdd, audio_url=None):
    """主通道：AI 卡片（A2UI）—— 单卡片内含 emoji 排版文字 + 音频内嵌播放。
    关键约束（2026-12-12 调通）：
      openSpaceId = dtv1.card//im_robot.<staffId>（小写 im_robot）
      必须带 imRobotOpenSpaceModel={"supportForward": False}
      protocolVersion="1.0"，flowStatus 用枚举名 FINISH
    返回 (ok, status, resp)
    """
    surface = "jjl-brief-%s" % mmdd
    components = [
        {"id": "root", "component": "Column",
         "children": ["titleRow", "dateRow", "div1", "newsMd", "div2", "goldenRow"] +
                     (["div3", "audioPlayer"] if audio_url else []) + ["sourceRow"]},
        {"id": "titleRow", "component": "Row", "children": ["titleIcon", "titleText"]},
        {"id": "titleIcon", "component": "Icon", "name": "ListView_L_outlined",
         "colorToken": "theme_primary1_color"},
        {"id": "titleText", "component": "Text", "text": "JJL资讯简报", "bold": True,
         "sizeToken": "common_h1_text_style__font_size",
         "colorToken": "theme_primary1_color", "weight": 1},
        {"id": "dateRow", "component": "Text",
         # 不加 📅：该 emoji 在各平台固定显示 17 号，与实际日期不符会误导
         "text": "%s年%d月%d日 %s" % (date_str[:4], int(date_str[5:7]), int(date_str[8:10]), week),
         "variant": "caption", "colorToken": "common_level3_base_color"},
        {"id": "div1", "component": "Divider", "borderColorToken": "common_line_light_color"},
        {"id": "newsMd", "component": "Markdown", "content": "📌 **今日要闻**\n\n" + news},
        {"id": "div2", "component": "Divider", "borderColorToken": "common_line_light_color"},
        {"id": "goldenRow", "component": "Row", "children": ["goldenIcon", "goldenText"]},
        {"id": "goldenIcon", "component": "Icon", "name": "Edit_L_outlined",
         "colorToken": "theme_primary1_color"},
        {"id": "goldenText", "component": "Text", "text": "💡 今日金句｜" + golden,
         "colorToken": "common_level1_base_color", "maxLine": 5, "weight": 1},
    ]
    if audio_url:
        components += [
            {"id": "div3", "component": "Divider", "borderColorToken": "common_line_light_color"},
            {"id": "audioPlayer", "component": "AudioPlayer", "url": audio_url,
             "coverUrl": COVER_URL,
             "description": "🎧 JJL资讯简报 %d月%d日 播客" % (int(date_str[5:7]), int(date_str[8:10])),
             "artist": "互联网·小吉",
             "fallbackMarkdown": "[收听今日播客](%s)" % audio_url},
        ]
    components += [
        {"id": "sourceRow", "component": "Row", "children": ["sourceIcon", "sourceText"]},
        {"id": "sourceIcon", "component": "Icon", "name": "InformationThere_L_outlined",
         "colorToken": "common_level4_base_color"},
        {"id": "sourceText", "component": "Text", "text": "—— " + source,
         "variant": "caption", "colorToken": "common_level3_base_color",
         "weight": 1, "maxLine": 3},
    ]

    a2ui_messages = [
        json.dumps({"version": "v1.0", "createSurface":
                    {"surfaceId": surface, "catalogId": CATALOG_ID}}, ensure_ascii=False),
        json.dumps({"version": "v1.0", "updateDataModel":
                    {"surfaceId": surface, "path": "/", "value": {}}}, ensure_ascii=False),
        json.dumps({"version": "v1.0", "updateComponents":
                    {"surfaceId": surface, "components": components}}, ensure_ascii=False),
    ]
    annotations = [{"surfaceId": surface, "componentId": "newsMd", "type": "artifact"}]
    if audio_url:
        annotations.append({"surfaceId": surface, "componentId": "audioPlayer", "type": "artifact"})

    body = {
        "outTrackId": "jjl-%s-%s" % (mmdd, datetime.now(CST).strftime("%H%M%S")),
        "openSpaceId": "dtv1.card//im_robot.%s" % USER_ID,
        "protocolVersion": "1.0",
        "callbackType": "STREAM",
        "imRobotOpenSpaceModel": {"supportForward": False},
        "imRobotOpenDeliverModel": {"robotCode": APP_ID, "recipients": [USER_ID]},
        "flowStatus": "FINISH",
        "a2uiMessages": a2ui_messages,
        "a2uiAnnotations": annotations,
        "summary": "JJL资讯简报 %d月%d日 %s" % (int(date_str[5:7]), int(date_str[8:10]), week),
    }
    st, d = http_json("https://api.dingtalk.com/v1.0/card/ai/instances/createAndDeliver",
                      method="POST", body=body,
                      headers={"x-acs-dingtalk-access-token": token})
    ok = (st == 200 and isinstance(d, dict) and d.get("success") is True
          and all(x.get("success") for x in d.get("result", {}).get("deliverResults", [{}])))
    return ok, st, d


def try_synth_audio(script_path, date_str, mmdd):
    """可选：合成播客音频。返回 jsDelivr URL 或 None（失败则降级）"""
    try:
        import edge_tts
    except Exception as e:
        log("[AUDIO] edge-tts 不可用，降级为纯文字:", e)
        return None, None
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
        # 兜底：即便变速失败，raw(24kHz MPEG-2) 也必须转成标准 MPEG-1 44.1kHz
        final = raw
        try:
            import imageio_ffmpeg
            ff = imageio_ffmpeg.get_ffmpeg_exe()
            open("/tmp/jjl_raw.mp3", "wb").write(raw)
            # 关键修复：edge-tts 原生为 24kHz/单声道/MPEG-2 Layer III，钉钉
            # AudioPlayer 对非标准采样率/编码兼容性差，易"语音播放异常"。
            # 统一重采样为 48kHz / 立体声，输出标准 MPEG-1 Layer III (v1) / 128k。
            r = subprocess.run([ff, "-y", "-i", "/tmp/jjl_raw.mp3",
                                "-filter:a", "atempo=1.1,aresample=48000,pan=stereo|c0=c0|c1=c0",
                                "-ar", "48000", "-ac", "2",
                                "-codec:a", "libmp3lame", "-b:a", "128k",
                                "/tmp/jjl_final.mp3"],
                               capture_output=True, timeout=180)
            if r.returncode == 0:
                final = open("/tmp/jjl_final.mp3", "rb").read()
            for p in ("/tmp/jjl_raw.mp3", "/tmp/jjl_final.mp3"):
                if os.path.exists(p):
                    os.remove(p)
        except Exception as e:
            log("[AUDIO] 变速跳过，改用原速并重新编码为标准格式:", e)
            try:
                r2 = subprocess.run([ff, "-y", "-i", "/tmp/jjl_raw.mp3",
                                     "-af", "aresample=48000,pan=stereo|c0=c0|c1=c0",
                                     "-ar", "48000", "-ac", "2",
                                     "-codec:a", "libmp3lame", "-b:a", "128k",
                                     "/tmp/jjl_48k.mp3"],
                                    capture_output=True, timeout=180)
                if r2.returncode == 0 and os.path.exists("/tmp/jjl_48k.mp3"):
                    final = open("/tmp/jjl_48k.mp3", "rb").read()
                    os.remove("/tmp/jjl_48k.mp3")
            except Exception as e2:
                log("[AUDIO] 兜底重编码也失败:", e2)

        remote = "%s/jjl-podcast-%s.mp3" % (FOLDER, mmdd)
        ok, resp = gh_put_file(remote, final, "cloud: add podcast %s" % date_str)
        if not ok:
            log("[AUDIO] 上传失败:", json.dumps(resp, ensure_ascii=False)[:300])
            return None, None
        log("[AUDIO] 上传成功:", remote)
        # 关键修复：jsDelivr 的 @main 动态引用会对音频 Range 流式请求偶发 301
        # 重定向，钉钉播放器不跟随导致"语音播放异常"。改用固定 commit SHA 的
        # 永久引用，无重定向、可缓存。resp 内含本次提交的 commit.sha。
        commit_sha = ""
        try:
            commit_sha = resp.get("commit", {}).get("sha", "") or ""
        except Exception:
            commit_sha = ""
        ref = commit_sha if commit_sha else "main"
        return "https://cdn.jsdelivr.net/gh/%s@%s/%s" % (REPO, ref, remote), final
    except Exception as e:
        log("[AUDIO] 合成异常，降级为纯文字:", e)
        return None, None


def get_oapi_token():
    """旧版 oapi access_token（媒体上传接口用）"""
    url = "https://oapi.dingtalk.com/gettoken?appkey=%s&appsecret=%s" % (APP_ID, APP_SECRET)
    st, d = http_json(url)
    return d.get("accessToken") or d.get("access_token")


def send_dingtalk_voice(new_token, audio_bytes, mmdd):
    """可靠音频通道。AI 卡片内嵌 AudioPlayer 依赖外部 CDN，国内访问 jsDelivr
    海外节点不稳，易报"语音播放异常"。此处把音频压到钉钉语音 2MB 限制内，
    上传钉钉自有媒体库，再以钉钉原生语音消息(sampleAudio)发送，必能播放。
    失败仅告警，不影响主推送流程。"""
    try:
        import subprocess as sp
        import requests
        src_p = "/tmp/jjl_voice_src_%s.mp3" % mmdd
        out_p = "/tmp/jjl_voice_%s.mp3" % mmdd
        open(src_p, "wb").write(audio_bytes)
        try:
            import imageio_ffmpeg
            ff = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ff = "ffmpeg"
        sp.run([ff, "-y", "-i", src_p, "-ar", "48000", "-ac", "1",
                "-b:a", "96k", "-codec:a", "libmp3lame", out_p],
               capture_output=True, timeout=180)
        if not os.path.exists(out_p):
            log("[VOICE] 压缩失败，跳过"); return False
        data = open(out_p, "rb").read()
        dur = "140"
        try:
            pr = sp.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                         "-of", "csv=p=0", out_p], capture_output=True, text=True, timeout=30)
            dur = str(int(float(pr.stdout.strip()) + 0.5))
        except Exception:
            pass
        oapi_tok = get_oapi_token()
        if not oapi_tok:
            log("[VOICE] 旧版token获取失败，跳过"); return False
        up = requests.post(
            "https://oapi.dingtalk.com/media/upload?access_token=" + oapi_tok,
            data={"type": "voice"},
            files={"media": ("jjl-%s.mp3" % mmdd, data, "audio/mpeg")},
            timeout=60).json()
        media_id = up.get("media_id")
        if not media_id:
            log("[VOICE] 上传失败:", json.dumps(up, ensure_ascii=False)[:300]); return False
        body = {"robotCode": APP_ID, "userIds": [USER_ID], "msgKey": "sampleAudio",
                "msgParam": json.dumps({"mediaId": media_id, "duration": dur}, ensure_ascii=False)}
        st, resp = http_json("https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend",
                             method="POST", body=body,
                             headers={"x-acs-dingtalk-access-token": new_token})
        ok = bool(resp.get("processQueryKey"))
        log("[VOICE] 原生语音消息:", "OK" if ok else json.dumps(resp, ensure_ascii=False)[:300])
        for p in (src_p, out_p):
            if os.path.exists(p):
                os.remove(p)
        return ok
    except Exception as e:
        log("[VOICE] 异常，跳过:", e); return False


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
    audio_bytes = None
    if os.path.exists(script_path):
        audio_url, audio_bytes = try_synth_audio(script_path, date_str, mmdd)
    log("[2/4] 音频:", audio_url or "降级为纯文字")

    # 3. 推送钉钉单聊（主：AI 卡片单卡片含内嵌音频；降级：Markdown + 音频链接）
    token = get_dingtalk_token()
    if not token:
        log("[ERROR] 钉钉凭据无效，推送中止。请核对 App ID / AppSecret。")
        return 2
    ok, st, resp = send_dingtalk_aicard(token, news, golden, source,
                                        date_str, week, mmdd, audio_url)
    if ok:
        log("[3/4] AI 卡片推送成功。outTrackId:", resp.get("result", {}).get("outTrackId"))
    else:
        log("[WARN] AI 卡片失败(%s)，降级 Markdown:" % st,
            json.dumps(resp, ensure_ascii=False)[:300])
        lines = ["## JJL资讯简报", "", "每天一分钟 · 知晓天下事", "",
                 "**%s %s**" % (date_str, week), "", "---", "", news, "",
                 "---", "", "**【金句】**%s" % golden, ""]
        if audio_url:
            lines += ["---", "", "🎧 [收听今日播客](%s)" % audio_url, ""]
        lines += ["---", "", source]
        title = "JJL资讯简报 %d月%d日 %s" % (dt.month, dt.day, week)
        ok, st, resp = send_dingtalk_md(token, title, "\n".join(lines))
        if not ok:
            log("[ERROR] 钉钉推送失败:", st, json.dumps(resp, ensure_ascii=False)[:400])
            return 3
        log("[3/4] Markdown 降级推送成功。processQueryKey:", resp.get("processQueryKey"))

    # 3b. 可靠音频：钉钉原生语音消息（绕开卡片内嵌 AudioPlayer 的 CDN 不稳问题）
    if audio_bytes:
        send_dingtalk_voice(token, audio_bytes, mmdd)

    # 5. 写幂等标记
    ok2, _ = gh_put_file(marker, (date_str + " pushed\n").encode(),
                         "cloud: mark sent %s" % date_str)
    log("[4/4] 标记写入:", "OK" if ok2 else "FAIL")
    log("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
