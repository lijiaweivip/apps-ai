# 来源核验与视频归档

## 采集顺序

1. 确定本次调研截止日，读取已有原件和清单。先前技能里的一句话或链接只作检索线索。仅使用本地材料的委托跳过外部访问。
2. 进入女娲的 scripts 目录，运行 `python3 -B evidence.py plan 姓名 "英文名"`。通过当前应用的网络检索工具实际执行中外文查询。继续沿大学档案、机构官网、主办方和原始发布频道找全片、现场提问、历次版本和更正。不要以搜索摘要代替完整核读。将实际检索范围写入 searches，不能访问的内容写入 gaps。
3. 各组分别留存证据，主任务把同场次字幕、原文、重发视频、译本、剪辑和报道并入一条，以最权威来源为主。依据可核验内容分级，观点和组织决策分开。每个模型标出至少两个不同情境的编号，给出反例与会改变结论的证据。
4. 根据可用权限保存原件。只有公开查阅权限时，保留原址、具体定位、独立中文笔记、证据边界和非复原式时间索引。不得绕过访问限制，避免复制长文、听译稿或包含第三方音乐的整段视频。用户已有的文件尽量原样保留。没有核听或观看的内容不得给出停顿、表情、音色结论。检索不到时明确列出缺口。
5. 对公开的 SRT、WebVTT，可经核实后在内存里解析完整时间轴，定位关键片段，并对照本人或主办方稿件。确认音轨、地点、版本、发言人和字幕是否自动生成。字幕时间差不能当作停顿实测。外文字幕本身能核清时不必另存翻译版。同场只记一次。

## 字幕与时间码

以实际绝对路径代替 DRAFT、FILE 和 URL。先创建人物草稿的 references/timecodes 目录。官方字幕有 HTTPS 直链时可直接输入。脚本不跟随未知跳转，无法直读时使用本地有权处理的文件。保留时间码时避免泄漏有令牌的临时链接。

```sh
python3 -B srt_to_transcript.py "URL.vtt" DRAFT/references/timecodes/V01.json --timing-only --locate "关键词"
python3 -B srt_to_transcript.py "FILE.srt" DRAFT/references/timecodes/V02.json --timing-only
```

仅当可保存内容时，YouTube 可用 `bash download_subtitles.sh "公开视频的 HTTPS 地址" "草稿旁的专用暂存目录"`，优先人工，自动字幕需注明。转录可用 `python3 -B srt_to_transcript.py "FILE.vtt" "新文件.txt" --timed`，去掉 --timed 则输出纯文本。这些操作均不覆盖现存目标。不带字幕的授权视频用可用的视频理解或语音识别工具按时段分析，保留实际观察区间。工具不可用就只做文字核对。原片与笔记不能混称。

## 清单

保存 UTF-8 的 `DRAFT/references/evidence.json`。以下是字段示例，勿把示例作为真实来源发布。

```json
{
  "schema":1, "skill":"example-perspective", "person":"示例人物", "checked":"2026-01-01",
  "searches":["实际查阅的渠道与关键词"], "gaps":["未能核实的内容"],
  "items":[
    {"id":"V01","date":"2005-06-12","title":"演讲题名","by":"主办方或署名人",
     "form":"speech","level":"first","access":"note",
     "url":"https://example.org/event","video":"https://example.org/video",
     "captions":"https://example.org/captions.vtt","timed":true,
     "chapters":[["00:00:10.100","依据实际字幕标记的转折"]],
     "where":"稿件段落或视频位置","summary":"独立阅读笔记","use":"如何应用","limit":"证据能说明到哪里"}
  ]
}
```

- id 为大写字母开头、以数字结尾的稳定编号。date 表示事件或文献日期，可为年份、年月或完整日期。checked 为本次实际核对日。网址用稳定的 HTTP(S) 来源。also 可写成若干组「显示名称、网址」的双元素数组。纯本地授权资料无公开网址时，url 留空，并使用有原件记录，避免公布私密路径。
- form 取 speech、interview、article、book、other。视频与音频是可选入口 video、audio，与主类别重叠。仅核文字的演讲没有视频入口就不填 video，音频同理。不要虚构场次。原始网页有视频也只能说有视频入口。
- level 取 first 本人直接发言或署名、institution 可证事件的机构原始记录、witness 见证者、secondary 二手研究。第一类必须以本人说过或写过的内容为证。新闻稿摘录、整理者叙述和编辑说明要分开。核到原始访谈的转录注明版本局限。
- access 取 note、original、link。note 为独立核读笔记。original 另填 original（相对 references/sources 的原件路径）、rights（保留依据）及 sha256。link 只作线索，不能算入已核来源或一手比例。脚本不会替你下载原文。where、summary、use 和 limit 均须填写核实情况。纯线索明确填写未核原因及影响。
- 只有核过时间轴且已有对应 timecodes/ID.json 才设 timed 为 true，并提供章节及字幕来源 captions。未逐段解析的章节可另写 chapters，须说明依据，不伪称核过整场。
- 脚本按编号和标准化 URL 去重，也校验原件和时间轴。主任务仍须按内容合并异址转载、同场转录和镜像。旧资料未分类的保留，不强行补数。若同一文集多个章节只有一个网址，放在同一记录或找独立来源。

## 仅有逐句起点的节目

节目方只给句首时，按原单位转换为毫秒。保留页面明确标出的发言人，分人不清写“未识别”。不通过下一句起点推算结束时间。若有完整逐句表，在记录中填正整数 starts 和准确落在表内的 chapters，保留来源网址，省略 timed。将不含原文的 JSON 记作 references/timecodes/编号.starts.json。字段为 schema（1）、type（utterance-starts）、url（条目中的来源地址）、sha256（原始字节摘要）、count（总条数）、markers（按顺序的 [起始毫秒,发言人] 数组）、by_label（发言人到条数的映射）、last_start_ms（最后一条的起点）。只有手工查到几处定位时，仅填 chapters 和 where，不报整场已解析。

## 生成与复核

在两端均从同一女娲 scripts 目录调用。将 DRAFT 替换为本轮 prepare 返回的草稿。只在草稿生成。
```sh
python3 -B evidence.py build DRAFT
python3 -B evidence.py check DRAFT
python3 -B merge_research.py DRAFT
python3 -B quality_check.py DRAFT/SKILL.md
```
输入清单生成每项笔记和可离线检索的 references/catalog.html，修改清单后须重新生成。检查 warnings 和 gaps。少于 10 项、本人材料未过半、未检得视频等均提示短板。每次只修改当前委托的人物。最后按 [本机人物发布](local-library.md) 预检、发布和校验。
