# JJL资讯简报 · 云端每日任务操作手册

> 本手册不含任何凭据。凭据由任务提示词通过环境变量注入（JJL_DT_APP_ID / JJL_DT_APP_SECRET / JJL_DT_USER_ID / JJL_GH_TOKEN / JJL_DATE）。
> 执行者：WorkBuddy 云端沙箱。所有日期一律以北京时间为准。

【第0步 时间闸门（必须先做）】
执行 `TZ=Asia/Shanghai date +'%Y-%m-%d %H'`，取北京时间日期 D(YYYY-MM-DD) 与小时 H。
若 H < 7 或 H >= 10，立即结束：只回复「非北京时间早间执行窗口，跳过」，不检索、不推送。
若 7 <= H < 10，继续执行。

【第1步 检索当日简报原文】
联网检索微信公众号「365资讯简报」在北京时间当天(D)发布的简报全文。可尝试搜索「365资讯简报 D日 简报」「365资讯简报 微语 D日」等，尽量拿到当天全部条目与末尾「微语」。
必须如实使用可核查的原文，禁止编造。

【第1b步 兜底：公众号抓不到时启用全网资讯】
若多种检索方式尝试后仍无法拿到「365资讯简报」当天(D)的可用全文（包括内容不完整、只有前几天旧文、条目明显不足 15 条）：
1. 不要停止任务，改用全网检索：搜索当天(D)的国内外要闻（可搜「D日 新闻早报」「D日 每日新闻简报」「今日要闻 D」「news today」等多个中英文关键词，交叉多个来源核实）。
2. 从核实过的当日新闻中整理出 15 条要闻，每条一句话，与第2步同样的风格。
3. 金句改为自编：原创一条面向同事、积极向上的当日金句（一两句话，工作场景适用，如奋斗/协作/成长主题），不得抄袭现成名言。
4. 后续步骤（加工、生成文件、合成播客、推送卡片）完全照常执行。
5. 记录「本日为兜底模式」，供第5步预警使用。

【第2步 加工（严格遵守长期规则）】
1. 每条要闻保留原意，整理成编号列表（1. 2. 3. …）。
2. 刊名里的「365」一律改为「JJL」。
3. 原文【微语】一律改称【金句】。
4. 留学行业过滤：逐条判断是否涉及留学/出国/国际教育；若为消极负向（诈骗、政策收紧、安全事件、负面政策等）则整条隐藏，后续序号依次前移；正向或中性保留。
5. 文末署名固定为：来源整理：「互联网·小吉」D

【第3步 写出三个输入文件（写到云端当前工作目录，文件名用 MMDD，如 1218）】
- jjl-news-MMDD.md：过滤后的编号要闻正文，每行一条，从「1. 」开始，不加标题、不加署名。
- jjl-golden-MMDD.txt：金句正文一行，不带【金句】前缀。
- jjl-podcast-MMDD.txt：口语化播客口播稿，书面语转口语（如「改售为租」写成「由卖改为租」）。必须包含两个锚点字符串「接下来是今天的金句」和「今天的 JJL 资讯简报就到这里」——脚本依赖它们切分音频。开头为欢迎语与日期，结尾含来源署名与「我们明天再见」。

【第4步 拉取脚本并执行】
  curl -s -o cloud_daily.py https://raw.githubusercontent.com/lijiaweivip/apps-ai/main/jjl-information/cloud_daily.py
  export JJL_DATE="$(TZ=Asia/Shanghai date +%Y-%m-%d)"
  export JJL_WORKDIR="$PWD"
  python3 cloud_daily.py
脚本自动完成：北京时间闸门、GitHub 幂等检查、音频合成上传（edge-tts，失败自动降级为纯文字）、推送钉钉 AI 卡片（单卡片内含排版文字 + 音频内嵌播放；卡片接口失败自动降级为 Markdown 消息）、写当日标记。

【第5步 兜底预警（仅兜底模式执行）】
⚠️ 铁律：预警**只发李佳伟本人的钉钉单聊（userId 033612306726065370）**，永不群发、永不抄送任何人。即使将来简报卡片改为推送到群聊或多个接收人，预警也必须且只能发到这一个 userId。
若第1b步启用了兜底模式，推送简报卡片之外，必须额外做两件事：
1. 在本次任务会话的最终回复中，明确写出：「⚠️ 预警：今日未能从公众号「365资讯简报」获取 D 的简报，已改用全网资讯整理（含自编金句）。」
2. 同时向钉钉单聊发一条预警消息。用 Python 执行（避免 shell 多层转义出错）：
  python3 - <<'PYEOF'
  import os, json, urllib.request
  def post(url, body, headers=None):
      req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode(), method="POST",
              headers={"Content-Type": "application/json", **(headers or {})})
      return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
  tok = post("https://api.dingtalk.com/v1.0/oauth2/accessToken",
             {"appKey": os.environ["JJL_DT_APP_ID"], "appSecret": os.environ["JJL_DT_APP_SECRET"]})["accessToken"]
  text = ("⚠️ **JJL简报预警**\n\n今日未能从公众号「365资讯简报」获取当日简报。\n\n"
          "已自动改用**全网资讯**整理 15 条要闻，金句为自编内容。\n\n"
          "如连续多日出现此预警，请检查公众号检索渠道。")
  r = post("https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend",
           {"robotCode": os.environ["JJL_DT_APP_ID"], "userIds": [os.environ["JJL_DT_USER_ID"]],
            "msgKey": "sampleMarkdown",
            "msgParam": json.dumps({"title": "JJL简报预警", "text": text}, ensure_ascii=False)},
           {"x-acs-dingtalk-access-token": tok})
  print("预警发送:", "OK" if r.get("processQueryKey") else r)
  PYEOF
3. 预警发送结果（成功/失败）写进收尾报告。

【第6步 收尾报告】
如实报告：北京时间日期、要闻条数、**内容来源（公众号 / 全网兜底）**、是否触发留学负向过滤、金句来源（公众号微语 / 自编）、音频是否成功、预警是否已发（仅兜底日）、脚本输出。
- 输出含 DONE 表示已推送成功。
- 输出含 SKIP 属于正常（非早间窗口或当天已推过），不要因此另行手动推送。
- 任何报错（尤其是钉钉 accessToken 获取失败）如实说明原因，不要宣称成功。
