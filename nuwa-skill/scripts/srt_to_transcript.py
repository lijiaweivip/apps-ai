#!/usr/bin/env python3
"""读取已获准处理的 SRT 或 WebVTT。可只保留时间轴和词数，原文留在内存。"""
from pathlib import Path
import argparse, re, json, html, sys, hashlib
from urllib.parse import urlsplit
import subprocess

TIME=r'(?:\d+:)?\d{2}:\d{2}[.,]\d{1,3}'
LINE=re.compile(r'^('+TIME+r')\s*-->\s*('+TIME+r')(?:\s+.*)?$')
def millis(t):
    p=t.replace(',','.').split(':')
    h=int(p[0]) if len(p)==3 else 0
    m=int(p[-2]);s,f=p[-1].split('.')
    if m>=60 or int(s)>=60: raise ValueError('时间超出范围 '+t)
    return ((h*60+m)*60+int(s))*1000+int(f.ljust(3,'0'))
def stamp(n):
    return f'{n//3600000:02d}:{(n//60000)%60:02d}:{(n//1000)%60:02d}.{n%1000:03d}'
def cues(content):
    text=content.lstrip('\ufeff').replace('\r\n','\n').replace('\r','\n')
    out=[]
    for block in re.split(r'\n[ \t]*\n',text):
        lines=[s.strip() for s in block.strip().splitlines()]
        if not lines or re.match(r'^(?:WEBVTT|STYLE|REGION|NOTE)(?:\s|$)',lines[0]):continue
        idx=next((i for i,line in enumerate(lines[:2]) if '-->' in line),None)
        if idx is None:continue
        m=LINE.fullmatch(lines[idx])
        if not m:raise ValueError('时间轴格式无效 '+lines[idx][:60])
        a,b=map(millis,m.groups())
        if b<=a or (out and a<out[-1][0]):raise ValueError('起止时间倒置或字幕未按时间排序')
        if any('-->' in x for x in lines[idx+1:]):raise ValueError('字幕段之间缺少空行')
        phrase=' '.join(lines[idx+1:])
        phrase=re.sub(r'<v(?:\.[\w.-]+)*\s+([^>]+)>',r'\1 ｜ ',phrase)
        phrase=html.unescape(re.sub(r'<[^>]+>','',phrase))
        phrase=' '.join(phrase.split())
        if phrase:out.append((a,b,phrase))
    if not out:raise ValueError('没有可解析的字幕，检查下载结果和编码')
    return out
def transcript(rows):
    output=[];buf=[];prev='';end=0
    for a,b,text in rows:
        if a-end>2000 and buf:
            output.append(' '.join(buf));buf=[]
        full=text
        if a<=end+250 and prev:
            old=prev.split();new=text.split()
            for n in range(min(len(old),len(new)),0,-1):
                if old[-n:]==new[:n] and (n>=2 or full==prev):
                    text=' '.join(new[n:]);break
        prev=full;end=b
        if not text:continue
        buf.append(text)
        line=' '.join(buf)
        if len(line)>200 or re.search(r'[。！？.!?]$',text):
            output.append(line);buf=[]
    if buf:output.append(' '.join(buf))
    return '\n\n'.join(output)
def clean_srt(text):return transcript(cues(text))
clean_vtt=clean_srt
def timing(raw, rows):
    return {'schema':1,'sha256':hashlib.sha256(raw).hexdigest(),'count':len(rows),
        'last_ms':max(x[1] for x in rows),'cues':[[a,b,len(re.findall(r"[\w’'-]+",text))] for a,b,text in rows]}
def read_target(s):
    u=urlsplit(s)
    if u.scheme:
        if u.scheme!='https' or not u.hostname or u.username or u.password or not u.path.lower().endswith(('.vtt','.srt')):
            raise ValueError('远程输入只支持公开 HTTPS 字幕直链')
        return subprocess.run(['/usr/bin/curl','-q','--fail','--silent','--show-error','--proto','=https','--max-time','45','--max-filesize','16777216','--',s],stdout=subprocess.PIPE,check=True,timeout=55).stdout
    return Path(s).read_bytes()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input');p.add_argument('output',nargs='?')
    p.add_argument('--timing-only',action='store_true',help='只输出无原文的毫秒时间轴、分词数和校验值')
    p.add_argument('--locate',action='append',default=[],help='定位检索词，只显示时间')
    p.add_argument('--timed',action='store_true',help='有权归档的文本按段保留时间')
    args=p.parse_args()
    if args.timing_only and args.timed:p.error('只能选择一种格式')
    if urlsplit(args.input).scheme and not args.output:p.error('远程输入须指定输出文件')
    out=Path(args.output) if args.output else Path(args.input).with_name(Path(args.input).stem+('_times.json' if args.timing_only else '_transcript.txt'))
    if out.is_symlink() or out.exists():raise ValueError('输出已存在，换新文件名')
    raw=read_target(args.input)
    if len(raw)>16777216:raise ValueError('字幕超出 16 MiB')
    rows=cues(raw.decode('utf-8-sig'))
    if args.timing_only:body=json.dumps(timing(raw,rows),ensure_ascii=False,separators=(',',':'))
    elif args.timed:body='\n'.join(f'{stamp(a)} --> {stamp(b)}  {t}' for a,b,t in rows)
    else:body=transcript(rows)
    with out.open('x',encoding='utf8') as f:f.write(body+'\n')
    print(f'{len(rows)} 段，最后一段结束于 {stamp(max(b for a,b,t in rows))}，输出 {out}')
    for term in args.locate:
        print(term, [stamp(a) for a,b,t in rows if term.casefold() in t.casefold()][:12])
if __name__=='__main__':
    try: main()
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        sys.exit(str(e))
