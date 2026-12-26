#!/usr/bin/env python3
"""按访谈场次、演讲或独立文献登记来源，生成可离线查阅的笔记。"""
import re, json, sys, argparse, os, tempfile, hashlib
from pathlib import Path
from datetime import date
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from collections import Counter

TEMPLATE=Path(__file__).resolve().parents[1]/'assets/evidence.html'
FORMS={'speech':'演讲','interview':'访谈','article':'文章','book':'书籍','other':'其他'}
LEVELS={'first':'本人一手','institution':'机构记录','witness':'见证者','secondary':'二手研究'}
ACCESS={'original':'有原件','note':'来源笔记','link':'仅线索'}
SEP='__NUWA_EVIDENCE__'
def insist(test,what):
    if not test:raise ValueError(str(what))
def goodtext(s,limit=1400):
    return isinstance(s,str) and 0<len(s.strip())<=limit and not re.search(r'[\x00-\x1f\x7f]',s)
def canonical(value):
    insist(goodtext(value,2050) and not re.search(r'[\s\\<>"]',value),'网址含无效字符')
    u=urlsplit(value)
    insist(u.scheme in ('http','https') and u.hostname and not u.username and not u.password,'只支持公开 HTTP(S) 网址')
    host=u.hostname.lower().removeprefix('www.')
    path=u.path.rstrip('/')
    args=sorted((k,v) for k,v in parse_qsl(u.query) if not k.lower().startswith('utm_') and k not in ['fbclid','gclid','ref','si','t','start'])
    if host in ('youtube.com','m.youtube.com','youtu.be'):
        vid=path.strip('/') if host=='youtu.be' else dict(args).get('v','')
        if vid:return 'youtube/'+vid
    return urlunsplit(('',host,path,urlencode(args),''))
def safe(base,rel):
    insist(goodtext(rel,230) and '\\' not in rel,'文件名无效')
    p=base/rel
    insist(not Path(rel).is_absolute() and all(part and not part.startswith('.') for part in rel.split('/')) and p.resolve()==p,'禁止越界或链接 '+rel)
    return p
def load(path):
    def nodups(items):
        d=dict(items)
        insist(len(items)==len(d),'JSON 字段重复')
        return d
    return json.loads(path.read_text(encoding='utf8'),object_pairs_hook=nodups,parse_constant=lambda x:insist(False,'无效数字'))
def datepart(value):
    insist(goodtext(value,10) and re.fullmatch(r'\d{4}(-\d{2}(-\d{2})?)?',value),'日期应为年、年月或年月日')
    date.fromisoformat((value+'-01-01')[:10])
def note_name(row):
    return {'speech':'transcripts','interview':'transcripts','book':'books'}.get(row['form'],'articles')+'/'+row['id']+'.md'
def urls(row):
    return [row[key] for key in ('url','video','audio','captions') if row.get(key)]+[x[1] for x in row.get('also',[])]
def timestamp(s):
    insist(isinstance(s,str) and re.fullmatch(r'\d{2,3}:[0-5]\d:[0-5]\d(?:\.\d{3})?',s),'时间码必须为 HH:MM:SS 或 HH:MM:SS.mmm')
    h,m,ss=s.split(':')
    return 3600000*int(h)+60000*int(m)+round(float(ss)*1000)
def check_timing(ref,row):
    trace=load(safe(ref,'timecodes/'+row['id']+'.json'))
    insist(isinstance(trace,dict) and trace.get('schema')==1 and re.fullmatch(r'[0-9a-f]{64}',trace.get('sha256','')),'时间轴元数据缺失')
    cues=trace.get('cues')
    insist(type(cues)==list and len(cues)==trace.get('count') and cues,'时间轴长度错误')
    prev=-1
    for c in cues:
        insist(isinstance(c,list) and len(c)==3 and all(type(k)==int and k>=0 for k in c) and prev<=c[0]<c[1],'字幕段无效')
        prev=c[0]
    last=max(c[1] for c in cues)
    insist(last==trace.get('last_ms') and last>0,'时间轴尾部不一致')
    for t,desc in row['chapters']:
        ms=timestamp(t)
        insist(ms<last and any(a<=ms<b for a,b,_ in cues),'章节落在字幕范围外 '+row['id']+' '+t)
    return {'count':len(cues),'last_ms':last,'sha256':trace['sha256']}
def check_starts(ref,row):
    key=row['id']
    rec=load(safe(ref,'timecodes/'+key+'.starts.json'))
    insist(rec.get('schema')==1 and rec.get('type')=='utterance-starts' and re.fullmatch(r'[0-9a-f]{64}',rec.get('sha256','')) and rec.get('url') in urls(row),key+' 逐句定位来源不匹配')
    points=rec.get('markers')
    insist(type(points)==list and len(points)==rec.get('count')==row['starts'] and len(points)>0,key+' 定位记录总数不符')
    last=-1
    for t,speaker in points:
        insist(type(t)==int and t>=0 and t>=last and goodtext(speaker,150),key+' 时间倒序或发言人无效')
        last=t
    insist(last==rec.get('last_start_ms') and dict(Counter(p[1] for p in points))==rec.get('by_label'),key+' 末条或发言人计数不符')
    available={t for t,_ in points}
    insist(row.get('chapters') and all(timestamp(t) in available for t,_ in row['chapters']),key+' 章节与逐句位置不符')

def validate(folder,required=False):
    ref=folder/'references'
    f=safe(ref,'evidence.json')
    if not f.exists() and not required:return None
    insist(f.is_file(),'缺少 references/evidence.json')
    data=load(f)
    insist(isinstance(data,dict) and data.get('schema')==1 and data.get('skill')==folder.name and goodtext(data.get('person'),96),'来源清单身份或版本无效')
    date.fromisoformat(data['checked'])
    for field in ['searches','gaps']:
        items=data.get(field)
        insist(isinstance(items,list) and all(goodtext(x) for x in items),field+' 字段无效')
    rows=data.get('items')
    insist(isinstance(rows,list) and len(rows)<=2000,'items 应为不超过 2000 条的列表')
    seen=set();identified={};files=set();timings={};titles=set()
    for r in rows:
        insist(isinstance(r,dict),'来源条目无效')
        key=r.get('id')
        insist(goodtext(key,32) and re.fullmatch(r'[A-Z][A-Z0-9]*[0-9]',key) and key not in seen,'重复或无效的来源编号 '+str(key))
        seen.add(key)
        insist(goodtext(r.get('url'),2050) or (r.get('url')=='' and r.get('access')=='original'),key+' 缺少来源链接')
        for name in ['title','by','where','summary','use','limit']:
            insist(goodtext(r.get(name),2050),key+' 字段缺失或无效 '+name)
        if r['date']!='未定年':datepart(r['date'])
        else:insist('年' in r['limit'],key+' 未定年须说明时间限制')
        if 'reviewed_on' in r:insist(date.fromisoformat(r['reviewed_on'])<=date.fromisoformat(data['checked']),key+' 日期晚于汇总日')
        title=(r['date'],re.sub(r'\W','',r['title']).casefold())
        insist(title not in titles,key+' 与既有条目同名同日，请合并')
        titles.add(title)
        insist(r.get('form') in FORMS and r.get('level') in LEVELS and r.get('access') in ACCESS,key+' 类型无效')
        for field in ['video','audio','captions']:
            if field in r:insist(goodtext(r[field],2050),key+' 的 '+field+' 无效')
        for pair in r.get('also',[]):insist(isinstance(pair,list) and len(pair)==2 and all(goodtext(x,2050) for x in pair),'补充链接无效')
        for url in urls(r):
            ident=canonical(url)
            insist(identified.setdefault(ident,key)==key,key+' 与 '+identified[ident]+' 链接重复，同场材料请合并')
        if r['access']=='link':
            insist(not r.get('original') and not r.get('timed') and not r.get('chapters'),key+' 线索不能充作实读')
        else:
            files.add(note_name(r))
        if r['access']=='original':
            name=r.get('original')
            p=safe(ref/'sources',name)
            insist(name not in files and p.is_file() and p.stat().st_size>0 and goodtext(r.get('rights')),'原件记录不全或重复')
            insist(hashlib.sha256(p.read_bytes()).hexdigest()==r.get('sha256'),key+' 原件校验失败')
            insist(identified.setdefault('sha256:'+r['sha256'],key)==key,'同一原件重复登记')
            files.add(name)
        else:insist('original' not in r,'有原件请使用 original 类别')
        old=-1
        for t,label in r.get('chapters',[]):
            ms=timestamp(t);insist(ms>old and goodtext(label,420),'时间码乱序或缺少说明');old=ms
        insist(type(r.get('timed',False))==bool,'timed 字段只能为布尔值')
        if 'starts' in r:
            insist(type(r['starts'])==int and r['starts']>0 and not r.get('timed') and r['access']!='link',key+' 逐句起点和字幕必须分开登记')
            check_starts(ref,r)
        if r.get('timed'):
            insist(r.get('chapters') and (r.get('captions') or r.get('original')),key+' 缺少已核字幕网址或章节')
            timings[key]=check_timing(ref,r)
    reviewed=[r for r in rows if r['access']!='link']
    def dist(k,fields,items):
        count=Counter(r[k] for r in items)
        return {name:count[name] for name in fields}
    levels=dist('level',LEVELS,reviewed)
    forms=dist('form',FORMS,reviewed)
    count=len(reviewed);warn=[]
    if count<10:warn.append('可核材料不足 10 项')
    if levels['first']*2<=count:warn.append('本人材料未过半')
    if not any(x.get('video') for x in reviewed):warn.append('暂无已核视频')
    if not data['searches']:warn.append('未记录检索范围')
    if any(x.get('video') for x in reviewed) and not timings:warn.append('尚无可复核的逐段字幕时间轴')
    counts={'checked':data['checked'],'reviewed':count,'records':len(rows),'levels':levels,'forms':forms,'access':dist('access',ACCESS,rows),
        'videos':sum(bool(r.get('video')) for r in reviewed),'audios':sum(bool(r.get('audio')) for r in reviewed),
        'start_tracks':sum(bool(r.get('starts')) for r in reviewed),'starts':sum(r.get('starts',0) for r in reviewed),
        'situated':sum(bool(r.get('chapters')) for r in reviewed),'positions':sum(len(r.get('chapters',[])) for r in reviewed),
        'timed':len(timings),'cues':sum(t['count'] for t in timings.values()),'warnings':warn}
    return data, counts, timings
def note(r,when,tr):
    def a(text,url):return '['+text+']('+url.replace('(','%28').replace(')','%29')+')'
    ls=['# '+r['id']+' · '+r['title'],'',r['date']+'　'+r['by']+'　'+FORMS[r['form']]+'　'+LEVELS[r['level']],'','核对日期 '+when+' · '+ACCESS[r['access']],'']
    links=[a('来源页',r['url'])] if r['url'] else []
    for field,label in [('video','视频入口'),('audio','音频入口'),('captions','字幕来源')]:
        if r.get(field) and r[field]!=r['url']:links.append(a(label,r[field]))
    links.extend(a(n,u) for n,u in r.get('also',[]))
    ls+=['　'.join(links),'','**查阅位置**　'+r['where'],'','## 阅读记录','',r['summary'],'','## 如何使用','',r['use'],'','## 证据边界','',r['limit'],'']
    if r.get('original'):
        from urllib.parse import quote
        ls+=['[已存原件](../'+quote(r['original'],safe='/')+')　'+r['rights'],'']
    if tr:ls+=['[无原文时间轴](../../timecodes/'+r['id']+'.json) · '+str(tr['count'])+' 段，时间以所链版本为准。','']
    if r.get('starts'):ls+=['[发言人及起点](../../timecodes/'+r['id']+'.starts.json) · '+str(r['starts'])+' 个逐句起点，无结束时间。','']
    for tc,desc in r.get('chapters',[]):ls+=['- '+tc+'　'+desc]
    return '\n'.join(ls).strip()+'\n'
def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix='.stage-')
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f:f.write(s)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def inspect(folder,build=False,required=False):
    folder=Path(folder).resolve()
    result=validate(folder,required or build)
    if result is None:return None
    data,counts,times=result
    ref=folder/'references'
    original={r['original'] for r in data['items'] if 'original' in r}
    doc=dict(data,stats=counts,times=times,forms=FORMS,levels=LEVELS,access=ACCESS)
    raw=json.dumps(doc,ensure_ascii=False).replace('&',r'\u0026').replace('<',r'\u003c').replace('>',r'\u003e')
    template=TEMPLATE.read_text(encoding='utf8')
    insist(template.count(SEP)==1,'资料页模板受损')
    plans={safe(ref,'catalog.html'):template.replace(SEP,raw)}
    for r in data['items']:
        if r['access']=='link':continue
        path=note_name(r)
        insist(path not in original,'与原件冲突 '+path)
        target=safe(ref,'sources/'+path)
        plans[target]=note(r,r.get('reviewed_on',data['checked']),times.get(r['id']))
    for p,s in plans.items():
        if p.is_file() and p.read_text(encoding='utf8')==s:continue
        insist(build,'资料清单与归档不一致，请在草稿执行 evidence.py build 生成 '+p.name)
        if p.exists():
            first=p.read_text(encoding='utf8').splitlines()[:1]
            insist(first and (first[0].startswith('# '+p.stem+' · ') if p.suffix=='.md' else 'data-nuwa-catalog' in first[0]),'保留已有非生成文件 '+str(p))
    if build:
        for p,s in plans.items():
            if not p.exists() or p.read_text(encoding='utf8')!=s:write(p,s)
    catalogued={str(p.relative_to(ref/'sources')) for p in plans if p.parent!=ref}|original
    existing={str(p.relative_to(ref/'sources')) for p in (ref/'sources').rglob('*') if p.is_file() and not any(x.startswith('.') for x in p.relative_to(ref/'sources').parts)}
    extra=existing-catalogued
    counts['unlisted']=len(extra)
    if extra:counts['warnings'].append(str(len(extra))+' 个旧文件未分类')
    return counts
def plan(names):
    for name in names:
        for words in ('公开演讲 现场 完整 字幕','原始访谈 现场问答 文字实录','署名 公开信','keynote original video captions','oral history interview transcript','talk Q&A archive transcript'):
            print('"'+name+'" '+words)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['plan','build','check']);p.add_argument('target',nargs='+')
    args=p.parse_args()
    if args.mode=='plan':plan(args.target);return
    insist(len(args.target)==1,'仅指定一个人物草稿')
    folder=Path(args.target[0]).resolve()
    if args.mode=='build':
        for root in ['.agents/skills','.workbuddy/skills','.codex/skills']:
            insist(not folder.is_relative_to((Path.home()/root).resolve()),'只能写草稿或独立测试目录')
    print(json.dumps(inspect(folder,build=args.mode=='build',required=True),ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as ex:sys.exit(str(ex))
