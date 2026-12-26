#!/usr/bin/env python3
"""复算跨场景匿名试验，验证语音窗口及结果。build 仅在独立草稿执行。"""
import argparse,html,hashlib,itertools,json,math,re,sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence as ev,av_review as av
from evidence import insist as need,goodtext as ok
from statistics import mean
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def number(x,n):return type(x)==int and 0<=x<=n
def sha(x):return isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x)

def sound(a,src,mm):
    clips={x['clip']:x for x in mm['clips'] if x.get('detail')}
    events={r['id']:r for r in src['items'] if r['access']!='link'}
    seen=set();hashes=set();aud=set();vis=set()
    for v in a['voices']:
        k=v['clip'];i=v['source'];p=v['prosody']
        need(ok(k) and k not in seen and i in events and sha(p['pcm']) and p['pcm'] not in hashes,'语音重复或无来源')
        seen.add(k);hashes.add(p['pcm'])
        need(all(ok(v[key]) for key in ['scene','voice','lesson','stress','limit']),'缺少核听或局限')
        need(number(v['duration'],120000) and number(v['start_ms'],10**9) and v['page'] in ev.urls(events[i]) and v['page'].startswith('https://'),'无效版本或时长')
        if v['kind']=='audio':
            need(v['page']==events[i].get('audio') and k not in clips,'独立音频入口不符')
            aud.add(i)
        else:
            c=clips.get(k)
            need(v['kind']=='video' and c and all(v[f]==c[f] for f in ('source','start_ms','page','scene','voice')) and v['duration']==c['trace']['len_ms'],'须对应同一段已逐帧复核的视频')
            vis.add(v['scene'])
        b,e=p['start'],p['end'];n=p['count']
        need(number(b,v['duration']) and number(e,v['duration']) and e-b>=1000 and number(n,5000) and n and p['unit'] in ('词','字','音节') and p['rate']==round(n*60000/(e-b),1),'语音时间或语速不符')
        need(p['windows']==(e-b-40)//10+1 and number(p['valid'],p['windows']) and p['valid']>=15,'有效发声窗不足')
        for f,lo,hi in [('hz',75,320),('db',-121,1)]:
            z=p[f]
            need(len(z)==3 and all(type(t) in (int,float) and lo<=t<=hi for t in z) and z==sorted(z),'请核对分位数')
        t=b
        for x,y in p['quiet']:
            need(number(x,e) and number(y,e) and t<=x<=y-300,'语音低能量区间有误');t=y
    need(len(vis)>=2 and (aud or ok(a.get('audio_gap'))),'缺跨场景逐帧证据或独立音频检索说明')
    return dict(voice=len(seen),audio=len(aud),visual_scenes=len(vis))

def tally(a):
    names=a['names'];sc=a['scenes'];n=len(sc);judges=a['rounds']
    labels=a['labels'];m=len(labels)
    need(len(names)==4 and len(set(names))==4 and all(ok(t,80) for t in names),'需一人和三个不同对照')
    need(m in (4,5) and len(set(labels))==m and all(ok(t,100) for t in labels),'版本标识错误')
    need(n>=8 and len(set(sc))==len(a['questions'])==len(set(a['questions']))==n and all(ok(t) for t in sc+a['questions']),'场景不足或重复')
    need(len(judges)==2 and len(a['answers'])==m and all(len(row)==n and all(ok(t,4000) for t in row) for row in a['answers']),'需要两轮完整样本')
    aliases=a.get('aliases',[])
    need(isinstance(aliases,list) and all(ok(t,80) for t in aliases),'别名无效')
    hidden={s.casefold() for s in names+aliases}
    need(all(not any(name in t.casefold() for name in hidden) for row in a['answers'] for t in row),'匿名卷出现候选姓名')
    need(len(a['basis'])==m-3,'评分版本数不符')
    table=[[[] for s in sc] for l in labels];seen=[]
    for rnd in judges:
        order=[]
        for j,(v,s,g,h,z,r) in enumerate(rnd,1):
            need(number(v,m-1) and number(s,n-1) and number(g,4) and h in ['H','M','L'] and ok(r),'投票记录错误')
            need(isinstance(z,list) and len(z)==4 and all(number(t,5) for t in z),'风格评分越界')
            order.append((v,s));table[v][s].append(dict(id=f'T{j:02}',guess=g,confidence=h,parts=z,total=sum(z),why=r))
        need(len(order)==len(set(order))==n*m and order not in seen,'缺题、重号或重复顺序');seen.append(order)
    stats=[]
    for v,samples in enumerate(table):
        expected=max(0,v-m+4)
        votes=list(itertools.chain.from_iterable(samples))
        count=[sum(x[j]['guess']==expected for x in samples) for j in (0,1)]
        row=dict(hits=count,recognized=sum(count),high=sum(x['guess']==expected and x['confidence']=='H' for x in votes),low=sum(x['guess']==expected and x['confidence']=='L' for x in votes),stable=sum(all(x['guess']==expected for x in pair) for pair in samples),confusion=[sum(x['guess']==k for x in votes) for k in range(5)],scores=[mean(x['total'] for x in pair) for pair in samples],style=samples[0][0]['total'],avg=round(mean(x['total'] for x in votes),2))
        if v<m-3:
            f=a['basis'][v]
            need(len(f)==7 and all(number(x,10) and x in (0,6,10) for x in f[:3]) and all(number(x,y) for x,y in zip(f[3:],[20,15,15,15])),'事实、诚实、来源、结构或回测越界')
            parts=[sum(f[:3])*25/30,sum(count)*10/n,mean(sum(x['parts'][1:]) for x in votes)*20/15,f[6],f[3]/2,f[4]/3,f[5]/3]
            row.update(score=sum(f[:6])+row['style'],diagnostic=round(sum(parts),2),parts=[round(z,2) for z in parts])
        stats.append(row)
    return table,stats

def check(folder,build=False):
    ref=folder/'references';file=ev.safe(ref,'cross-scene.json')
    if not file.exists():return None
    a=ev.load(file);src=ev.load(ref/'evidence.json');mm=ev.load(ref/'multimodal.json')
    need(a['schema']==1 and a['skill']==folder.name==src['skill'] and a['checked']==src['checked']==mm['checked'] and a['names'][0]==src['person'],'人物或日期不符')
    for f in ['method','heldout','limits','verdict','audit','next','search','speech_notes']:need(ok(a[f]),'缺少说明 '+f)
    need(sha(a['plan']) and a['version']==digest(folder/'SKILL.md') and a['history_ok'] is True,'基线未锁定、正文变更或史实不合格')
    out=sound(a,src,mm);table,stats=tally(a)
    v=len(stats)-4;new=stats[v];loss=[]
    if v:
        need(sha(a['baseline']) and a['baseline']!=a['version'],'新旧版本不符')
        loss=[i for i,(x,y) in enumerate(zip(stats[0]['scores'],new['scores'])) if x-y>=3]
        need(not all(x-y>=2 for x,y in zip(stats[0]['hits'],new['hits'])),'两轮均少认至少两题，请保留草稿并复查')
        if loss:need(ok(a.get('regression')),'退步须解释后再交付')
    need(len(a['basis'])==v+1 and len(a['facts'])==5 and all(ok(x) for x in a['facts']) and len(a['replies'])==v+1 and all(len(z)==5 and all(ok(x,4000) for x in z) for z in a['replies']),'事实答卷不全')
    from scene_pages import render
    for name,markup in render(a,mm,table,stats,loss).items():
        dest=ev.safe(ref,name)
        if build and (not dest.exists() or dest.read_text()!=markup):
            need(not dest.exists() or dest.read_text().startswith('<!doctype html><!--nuwa-scenes1-->'),'保留同名文件')
            ev.write(dest,markup)
        need(dest.is_file() and dest.read_text()==markup,'请先在草稿重建 '+name)
    return dict(out,hits=new['recognized'],votes=len(a['scenes'])*2,style=new['style'],score=new['score'],diagnostic=new['diagnostic'],regressions=len(loss))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['check','build']);p.add_argument('folder',type=Path)
    opts=p.parse_args();root=opts.folder.resolve()
    try:
        build=opts.action=='build'
        if build:
            for r in ('.agents/skills','.workbuddy/skills','.codex/skills'):need(not root.is_relative_to((Path.home()/r).resolve()),'只写草稿')
        ev.inspect(root,required=True);need(av.check(root),'缺少音画观察')
        r=check(root,build);need(r,'缺少跨场景清单');print(json.dumps(r,ensure_ascii=False))
    except (ValueError,KeyError,IndexError,OSError,TypeError) as e:sys.exit(str(e))
