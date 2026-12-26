#!/usr/bin/env python3
"""核对人物多模态观察。只分析获准的本地短片，不下载视频或发布人物。"""
import argparse, array, hashlib, html, json, math, os, re, shutil, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence as ev
from evidence import insist,goodtext
def measure(clip,ffmpeg):
    clip=Path(clip).resolve(strict=True)
    insist(clip.is_file() and clip.stat().st_size<=300*1024**2 and clip.suffix.lower() in ('.mp4','.m4v','.mkv','.webm','.mov'),'请先截取授权素材中的短片')
    insist(ffmpeg,'请通过 --ffmpeg 指定可信的本地 FFmpeg 路径')
    run=[ffmpeg,'-nostdin','-hide_banner','-protocol_whitelist','file','-i',str(clip),'-t','121']
    def read(*params):
        return subprocess.run(run+list(params),capture_output=True,check=True,timeout=150)
    log=read('-an','-vf','showinfo','-f','null','-').stderr.decode(errors='replace')
    ticks=[round(float(x)*1000) for x in re.findall(r' n:\s*\d+ pts:\s*-?\d+ pts_time:([-0-9.]+)',log)]
    pcm=read('-vn','-ac','1','-ar','16000','-f','s16le','-').stdout
    a=array.array('h');a.frombytes(pcm)
    if sys.byteorder!='little':a.byteswap()
    insist(1600<=len(a)<=1920000 and len(ticks)>1 and ticks[-1]<120000 and abs(ticks[-1]-len(a)/16)<260,'需要音画同步且不超过 120 秒的短片')
    z=[20*math.log10(1e-7+math.sqrt(sum(x*x for x in a[i:i+320])/320)/32768) for i in range(0,len(a)-319,320)]
    u=sorted(z);q=.9*(len(u)-1);p=int(q)
    th=u[p]+(q-p)*(u[min(p+1,len(u)-1)]-u[p])-18
    insist(th>-98,'音轨近乎静音，请核听原件')
    quiet=[];start=None
    for i,db in enumerate(z+[th]):
        if db<th and start is None:start=i
        if db>=th and start is not None:
            if i-start>=15:quiet.append([start*20,i*20])
            start=None
    return dict(sha256=hashlib.sha256(clip.read_bytes()).hexdigest(),len_ms=round(len(a)/16),ticks=ticks,threshold=round(th,1),quiet=quiet)
def ms(n):
    s,z=divmod(n,1000);m,s=divmod(s,60);h,m=divmod(m,60)
    return f'{h:02}:{m:02}:{s:02}.{z:03}'
def number(x):return type(x)==int and x>=0
def check(folder,build=False):
    ref=folder/'references'
    f=ev.safe(ref,'multimodal.json')
    if not f.exists():return None
    a=ev.load(f);src=ev.load(ref/'evidence.json')
    insist(a['schema']==1 and a['checked']==src['checked'] and a['skill']==src['skill'] and goodtext(a['scope']),'核对人物与本轮日期')
    sources={r['id']:r for r in src['items'] if r.get('video') and r['access']!='link'}
    clips=a['clips'];insist(type(clips)==list and clips,'没有完成音画核验')
    seen=set();ids=set();works=set();videos={};fine=frames=duration=0
    for c in clips:
        i=c['source'];s=c['clip']
        insist(goodtext(s) and re.fullmatch(r'[A-Z0-9_-]{1,24}',s) and s not in ids and i in sources,'片段编号重复或来源待核')
        ids.add(s);works.add(i)
        for k in ('version','voice','view','lesson','limit','scene','speaker'):
            insist(goodtext(c[k]),s+' 缺少 '+k)
        insist(c['page'] in ev.urls(sources[i]) and c['page'].startswith('https://'),s+' 版本地址未归入来源')
        key=(i,c['version'])
        u=c['trace'];n=u['len_ms'];pts=u['ticks'];h=u['sha256'];start=c['start_ms']
        insist(re.fullmatch('[0-9a-f]{64}',h) and h not in seen,'重复或无效的片段指纹')
        seen.add(h)
        insist(number(n) and 100<=n<=120000 and number(start) and len(pts)>=2 and all(number(x) for x in pts) and pts[0]<260 and abs(n-pts[-1])<260 and all(x<y for x,y in zip(pts,pts[1:])),s+' 音画时钟异常')
        ranges=videos.setdefault(key,[])
        insist(all(start>=b or start+n<=x for x,b in ranges),s+' 同版时间重叠，请合并')
        ranges.append((start,start+n));duration+=n
        insist(type(u['threshold']) in (float,int) and -98<u['threshold']<=0,s+' 缺少音轨测量')
        last=0
        for b,e in u['quiet']:
            insist(number(b) and number(e) and last<=b<e<=n and e-b>=300,s+' 低音量区间无效');last=e
        if 'detail' in c:
            d=c['detail'];b,e=d['lo'],d['hi']
            insist(number(b) and number(e) and b<e<len(pts) and goodtext(d['observation']) and d['count']==e-b+1 and d['mode']=='consecutive',s+' 连续帧记录不完整')
            frames+=e-b+1;fine+=1
    insist(fine and len({c['scene'] for c in clips})>=2,'多模态档需要连续帧和跨场景对照')
    insist(set(a['other'])==set(sources)-works and all(goodtext(t) for t in a['other'].values()),'请逐个说明未检查入口')
    insist(len(works)>=10 and fine>=5 or goodtext(a.get('shortfall')),'素材有限时须说明覆盖缺口')
    result=dict(events=len(works),videos=len(videos),clips=len(clips),detail=fine,frames=frames,duration_ms=duration)
    dest=ev.safe(ref,'multimodal.html');body=render(a,result,src,sources)
    if build:
        insist(not dest.exists() or dest.read_text().startswith('<!doctype html><!--nuwa-av1-->'),'请保留同名用户文档')
        if not dest.exists() or dest.read_text()!=body:ev.write(dest,body)
    insist(dest.is_file() and dest.read_text()==body,'请先在草稿重建多模态观察页')
    return result
def render(a,result,src,sources):
    esc=html.escape
    body=[]
    for c in a['clips']:
        u=c['trace'];st=c['start_ms'];i=c['source'];d=c.get('detail')
        evid=''
        if d:
            lo=u['ticks'][d['lo']];hi=u['ticks'][d['hi']]
            evid=f'<aside><b>连续 {d["count"]} 帧</b>　{ms(st+lo)} – {ms(st+hi)}<p>{esc(d["observation"])}</p></aside>'
        quiet='　'.join(ms(st+b)+'–'+ms(st+e) for b,e in u['quiet']) or '未检出达到阈值的区间'
        line=f'<details><summary>测量依据 · {len(u["ticks"])} 个解码帧</summary><p>阈值 {u["threshold"]} dBFS。低音量区间　{quiet}</p><small>短片 SHA-256　{u["sha256"]}</small></details>'
        body.append(f'<article id="{c["clip"]}" data-fine="{int(bool(d))}"><div class="row"><b>{i}　{esc(c["scene"])}</b><a target="_blank" rel="noreferrer" href="{esc(c["page"])}">查看来源 ↗</a></div><h2>{esc(c["version"])}</h2><div class="meta">{ms(st)} – {ms(st+u["len_ms"])}　·　{esc(c["speaker"])}</div><dl>'+''.join('<dt>'+l+'</dt><dd>'+esc(c[k])+'</dd>' for l,k in [('听到','voice'),('看到','view'),('应用','lesson'),('边界','limit')])+'</dl>'+evid+line+'</article>')
    rest=''.join(f'<p><a href="{esc(sources[i]["video"])}" target="_blank" rel="noreferrer">{i}</a>　{esc(t)}</p>' for i,t in a['other'].items())
    template=(Path(__file__).resolve().parents[1]/'assets/multimodal.html').read_text()
    return template.replace('@@NAME@@',esc(src['person'])).replace('@@DATE@@',a['checked']).replace('@@STATS@@',''.join(f'<span><strong>{result[k]}</strong>{v}</span>' for k,v in [('events','个场次'),('videos','份影像'),('clips','段音画'),('detail','段逐帧'),('frames','帧复核')])).replace('@@SCOPE@@',esc(a['scope']+a.get('shortfall',''))).replace('@@OTHER@@',rest).replace('@@BODY@@',''.join(body))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['measure','build','check']);ap.add_argument('path',type=Path)
    ap.add_argument('--ffmpeg',default=shutil.which('ffmpeg') or os.environ.get('NUWA_FFMPEG'))
    opts=ap.parse_args()
    try:
        if opts.action=='measure':v=measure(opts.path,opts.ffmpeg)
        else:
            folder=opts.path.resolve()
            if opts.action=='build':
                for root in ['.agents/skills','.workbuddy/skills','.codex/skills']:
                    insist(not folder.is_relative_to((Path.home()/root).resolve()),'只能写草稿或独立目录')
            ev.inspect(folder,required=True)
            v=check(folder,opts.action=='build');insist(v,'没有多模态清单')
        print(json.dumps(v,ensure_ascii=False))
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
