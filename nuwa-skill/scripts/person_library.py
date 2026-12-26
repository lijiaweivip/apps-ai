#!/usr/bin/env python3
"""女娲：在本机暂存、发布人物技能，核对两个入口并维护资料库。macOS / Python 3.9+。"""
import argparse
import ctypes
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence
import av_review
import scene_review

ROOT = Path.home()
SHARED = ROOT / '.agents/skills'
WB = ROOT / '.workbuddy/skills'
LIB = ROOT / '.agents/人物资料库'
STAGE = LIB / 'drafts'
HISTORY = LIB / 'history'
TEMPLATE = Path(__file__).resolve().parents[1] / 'assets/library.html'
KEY = '__NUWA_LIBRARY_DATA__'
FILES = ('index.html', 'index.json', '人物索引.md')
DIMENSIONS = ['01-writings', '02-conversations', '03-expression-dna',
              '04-external-views', '05-decisions', '06-timeline']
ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*-perspective')
TOKEN = re.compile(r'[a-f0-9]{20}')

def require(test, message):
    if not test:
        raise ValueError(message)

def valid_id(name):
    require(isinstance(name, str) and len(name) <= 64 and ID.fullmatch(name),
            '目录名须为小写英文、数字、单连字符组成的 xxx-perspective，最长 64 字符。')

def exists(p):
    return os.path.lexists(p)

def real_dir(p):
    require(not p.is_symlink() and p.is_dir(), '目录不存在或是软链接：' + str(p))

def mkdir(p):
    p.mkdir(mode=0o700, exist_ok=True)
    real_dir(p)

@contextmanager
def locked(write):
    for p in (ROOT/'.agents', SHARED, ROOT/'.workbuddy', WB):
        real_dir(p)
    if write:
        mkdir(LIB)
    real_dir(LIB)
    fd = os.open(LIB, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield
    finally:
        os.close(fd)

def scan(folder):
    real_dir(folder)
    for entry in sorted(folder.rglob('*')):
        require(not entry.is_symlink() and (entry.is_dir() or entry.is_file()),
                '人物包内含软链接或特殊文件，请先确认：' + str(entry))
        if entry.is_file():
            yield entry

def fingerprint(folder):
    h = hashlib.sha256()
    for p in scan(folder):
        if p.name == '.DS_Store':
            continue
        stat = p.stat()
        h.update(json.dumps([str(p.relative_to(folder)),stat.st_size,stat.st_mode]).encode())
        with p.open('rb') as file:
            for chunk in iter(lambda:file.read(1048576), b''):
                h.update(chunk)
    return h.hexdigest()

def match(pattern, text, default=None):
    m = re.search(pattern, text, re.M)
    return m.group(1).strip() if m else default

def date_after(label, text):
    value = match(label+r'\s*[:：]\s*(\d{4}-\d\d-\d\d)', text)
    if value:
        try:
            return dt.date.fromisoformat(value).isoformat()
        except ValueError:
            return None

def documents(paths):
    # macOS 的系统 Ruby 自带 Psych。只解析 YAML 标头，禁止对象反序列化和别名。
    heads, bodies = [], []
    for folder in paths:
        text = (folder/'SKILL.md').read_text(encoding='utf-8')
        m = re.match(r'\A---[ \t]*\n(.+?)\n---[ \t]*\n(.*)\Z',text,re.S)
        require(m and m[2].strip() and len(m[1]) < 65536, folder.name+' 的 SKILL.md 缺少有效头部或正文。')
        heads.append(m[1])
        bodies.append(m[2])
    if not heads:
        return []
    code = """rows=JSON.parse(STDIN.read).map do |s|
      begin
        tree=Psych.parse(s).root
        keys=tree.children.each_slice(2).map{|k,v| k.value}
        raise if keys.uniq.length != keys.length
        YAML.safe_load(s)
      rescue StandardError
        nil
      end
    end
    STDOUT.write(JSON.generate(rows))"""
    proc = subprocess.run(['/usr/bin/ruby','--disable-gems','-ryaml','-rjson','-e',code],
                          input=json.dumps(heads), encoding='utf-8', capture_output=True, timeout=15,
                          env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
    require(proc.returncode == 0,'系统 YAML 解析器不可用，未发布。')
    rows = json.loads(proc.stdout)
    for folder,head in zip(paths,rows):
        require(isinstance(head,dict) and head.get('name') == folder.name,
                folder.name+' 的 YAML 无效、字段重复或 name 与目录不一致。')
        desc = head.get('description')
        require(isinstance(desc,str) and 0<len(desc.strip())<=1024 and not re.search(r'[<>]|\[TODO|\[人名\]',desc),
                folder.name+' 的 description 为空、过长或带占位符。')
    return list(zip(rows,bodies))

def routes(name):
    a,w = SHARED/name,WB/name
    good = a.is_dir() and not a.is_symlink() and (a/'SKILL.md').is_file()
    try:
        linked = good and w.is_symlink() and w.samefile(a) and (w/'SKILL.md').samefile(a/'SKILL.md')
    except OSError:
        linked = False
    return good,linked

def preflight(name, update):
    valid_id(name)
    a,w=SHARED/name,WB/name
    require(not exists(ROOT/'.codex/skills'/name), '存在同名 Codex 独立技能，已停止。')
    if update:
        real_dir(a)
        require((a/'SKILL.md').is_file(), '共享技能不完整。')
    else:
        require(not exists(a), '已有同名技能，更新请使用 prepare --update。')
    require(not exists(w) or (update and routes(name)[1]),
            'WorkBuddy 同名入口冲突或断链，保留现场：'+str(w))

def parse_person(folder,files,head,body):
    plain = body.replace('**','')
    title = match(r'^#[ \t]+(\S[^\n]*)$',plain,folder.name)
    person = re.split(r'\s+·\s+|\s*[｜|]\s*|\s+[-—]\s+',title,1)[0].strip()
    focus = match(r'^(?:[-*>][ \t]*)?擅长领域[：:][ \t]*(\S[^\n]*)$',plain)
    if not focus:
        focus = match(r'视角(?:分析|审视)(.+?)(?:问题|，提供反馈|。)',head['description'],'')
    focus = focus.replace('/','、').strip()
    date = date_after(r'调研(?:时间|日期|截止)',plain)
    model = match(r'^###[ \t]*(?:模型|心智模型)[ \t]*1[ \t]*[:：.、][ \t]*(\S[^\n]*)$',plain,'')
    counts = dict(articles=0,transcripts=0,books=0,other=0)
    research = 0
    for p in files:
        rel = p.relative_to(folder).parts
        if any(c.startswith('.') or c=='__pycache__' for c in rel):
            continue
        if rel[:2]==('references','sources') or rel[0]=='sources':
            part = rel[2:] if rel[0]=='references' else rel[1:]
            k=part[0] if len(part)>1 and part[0] in counts else 'other'
            counts[k]+=1
        if rel[:2]==('references','research') and p.stem in DIMENSIONS and p.suffix=='.md' and p.stat().st_size:
            research+=1
    report = folder/'FIDELITY.md'
    notice = report.read_text(encoding='utf-8').replace('**','') if report.is_file() else ''
    value = match(r'总分\s*[:：]\s*(\d{1,3}(?:\.\d+)?)\s*/\s*100',notice)
    score = float(value) if value is not None and 0<=float(value)<=100 else None
    if score is not None and score.is_integer():
        score=int(score)
    grade=match(r'等级\s*[:：]?\s*([A-F][+-]?)',notice) if score is not None else None
    sdate=date_after('测试日期',notice)
    codex,wb=routes(folder.name)
    entry=dict(id=folder.name,name=person,focus=focus or '未标注',date=date,model=model,
                research=research,sources=sum(counts.values()),**counts,score=score,grade=grade,
                score_date=sdate,fidelity=report.is_file(),path=str(SHARED/folder.name),
                codex=codex,workbuddy=wb)

    catalog=evidence.inspect(folder)
    if catalog is not None:
        require(evidence.load(folder/'references/evidence.json')['person']==person,'来源档案与人物姓名不匹配')
        entry['evidence']=catalog
        av=av_review.check(folder)
        if av:entry['multimodal']=av
        if (folder/'references/cross-scene.json').exists():
            require(av,'跨场景记录缺少音画依据。')
            trial=scene_review.check(folder)
            require(trial and trial['score']==entry['score'],'跨场景重算与保真分不符。')
            entry['cross_scene']=trial
    return entry

def collect():
    folders=sorted(p for p in SHARED.glob('*-perspective') if ID.fullmatch(p.name)
                   and p.is_dir() and not p.is_symlink() and (p/'SKILL.md').is_file())
    all_files=[list(scan(p)) for p in folders]
    return [parse_person(p,files,h,b) for p,files,(h,b) in zip(folders,all_files,documents(folders))]

def validate_draft(p,quick):
    files=list(scan(p))
    require(not any(f.name=='SKILL.md' and f.parent!=p for f in files),'不允许嵌套另一个技能。')
    head,body=documents([p])[0]
    item=parse_person(p,files,head,body)
    require(item['name'] and item['name'][0] not in '·｜|—-' and item['name']!=p.name
            and '[人名]' not in item['name'] and item['model'] and '[名称]' not in item['model'] and
            item['date'] and item['focus']!='未标注' and '[实际擅长' not in item['focus'],'请填写一级标题、擅长领域、调研时间和模型1。')
    for k in DIMENSIONS[:3 if quick else 6]:
        f=p/'references/research'/(k+'.md')
        require(f.is_file() and f.read_text(encoding='utf-8').strip(),'缺少调研文件或内容为空：'+f.name)
    return item

def render(items, updated):
    template=TEMPLATE.read_text(encoding='utf-8')
    require(template.count(KEY)==1,'人物资料库 HTML 模板缺失或异常。')
    data={'updated':updated,'library':str(LIB),'people':items}
    raw=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    safe=raw.replace('&',r'\u0026').replace('<',r'\u003c').replace('>',r'\u003e')
    html=template.replace(KEY,safe)
    def cell(t):
        return str(t).replace('|',r'\|').replace('\n',' ').replace('<','&lt;').replace('>','&gt;')
    lines=['# 女娲 · 人物资料库','',
           f"共 {len(items)} 人，{sum(x['sources'] for x in items)} 份素材。更新于 {updated}。",'',
           '[打开可搜索的资料库](index.html) · [结构化数据](index.json)','',
           '| 人物 | 擅长领域 | 调研日期 | 素材 | 调研文件 | 保真度 | Codex 入口 | WorkBuddy 入口 | 技能名 |',
           '|---|---|---|---:|---:|---|---|---|---|']
    for x in items:
        url=Path(x['path']).as_uri()
        link=f"[{cell(x['name'])}]({url}/SKILL.md)"
        score=f"[{x['score']}/100 {x['grade'] or ''}]({url}/FIDELITY.md)" if x['score'] is not None else '未评分'
        fields=[link,cell(x['focus']),x['date'] or '未标注',str(x['sources']),str(x['research']),score,
                '已连接' if x['codex'] else '待检查','已连接' if x['workbuddy'] else '待检查','`'+x['id']+'`']
        lines.append('| '+' | '.join(fields)+' |')
    lines+=['','素材按本地素材目录内的可见文件数统计，调研报告单列。保真度取自既有评分报告。入口状态仅反映文件可读和链接指向。','']
    for row in items:
        if not row.get('evidence'): continue
        e=row['evidence']
        f=e['forms']
        lines+=['### '+cell(row['name'])+' · [来源档案]('+Path(row['path']).as_uri()+'/references/catalog.html)','',
         f"已核 {e['reviewed']} 项，其中本人一手 {e['levels']['first']} 项。演讲 {f['speech']}、访谈 {f['interview']}、文章 {f['article']}、书籍 {f['book']}、其他 {f['other']}。视频入口 {e['videos']} 个，可与上述类型重叠。仅线索 {e['access']['link']} 条。",'']
        lines.extend(['- '+cell(m) for m in e['warnings']])
    return dict(zip(FILES,[html.encode(),raw.encode(),'\n'.join(lines).encode()]))

def atomic(path,raw):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.nuwa-')
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if exists(tmp):
            os.unlink(tmp)

def index_state():
    result={}
    for key in FILES:
        f=LIB/key
        require(not f.is_symlink() and (not exists(f) or f.is_file()),'索引文件路径有冲突：'+str(f))
        result[key]=f.read_bytes() if f.is_file() else None
    return result

def write_index(items):
    old=index_state()
    updated=dt.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')
    contents=render(items,updated)
    changed=[]
    try:
        for key in ('index.json','人物索引.md','index.html'):
            if contents[key]!=old[key]:
                atomic(LIB/key,contents[key])
                changed.append(key)
        require(index_state()==contents,'写入索引后回读不一致。')
    except BaseException:
        for key in reversed(changed):
            if old[key] is None:
                (LIB/key).unlink()
            else:
                atomic(LIB/key,old[key])
        raise

def summary(items):
    missing=[x['id'] for x in items if not (x['workbuddy'] and x['codex'])]
    return dict(people=len(items),sources=sum(x['sources'] for x in items),
                sources_unit='本地素材文件（原件和笔记）。各人物已核的独立来源数见 evidence.reviewed，未分类者数量未知。',
                research=sum(x['research'] for x in items),unlinked=missing,index=str(LIB/'index.html'))

def check():
    items=collect()
    old=index_state()
    require(old['index.json'], '尚未生成索引。')
    date=json.loads(old['index.json'])['updated']
    require(render(items,date)==old,'索引与当前数据或模板不一致，请刷新索引。')
    stats=summary(items)
    require(not stats['unlinked'],'未连接：'+', '.join(stats['unlinked']))
    return stats

def prepare(name,update,quick,deep=False,multimodal=False):
    preflight(name,update)
    mkdir(STAGE)
    token=secrets.token_hex(10)
    job=STAGE/token
    job.mkdir(mode=0o700)
    target=job/name
    base=None
    if update:
        base=fingerprint(SHARED/name)
        shutil.copytree(SHARED/name,target,symlinks=True)
        require(base==fingerprint(target),'复制期间原件发生变化。')
    else:
        for rel in ('references/research','references/sources/articles','references/sources/transcripts','references/sources/books'):
            (target/rel).mkdir(parents=True,exist_ok=True)
    meta=dict(name=name,quick=quick,base=base,deep=deep or multimodal,multimodal=multimodal)
    atomic(job/'job.json',json.dumps(meta).encode())
    return dict(token=token,draft=str(target),mode='update' if update else 'new',quick=quick,multimodal=multimodal)

def move(src,dst,swap=False):
    # 同卷原子交换，更新时旧版留在原草稿位置。新建使用排他重命名。
    fn=ctypes.CDLL(None,use_errno=True).renamex_np
    fn.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
    fn.restype=ctypes.c_int
    if fn(os.fsencode(src),os.fsencode(dst),2 if swap else 4):
        err=ctypes.get_errno()
        raise OSError(err,os.strerror(err),str(dst))

def validate_test(folder,record):
    answers=folder/'references/fidelity-test/answers.md'
    require(record['score'] is not None and record['score_date'] and record['score_date']>=record['date'] and
            answers.is_file() and len(answers.read_text().strip())>100,'深度档须有独立评测和完整答卷。')
    report=(folder/'FIDELITY.md').read_text().replace('**','')
    dims=['立场一致性','风格辨识度','边缘诚实度','来源透明度','结构完整度']
    total=0
    for dim,limit in zip(dims,[30,20,20,15,15]):
        rows=re.findall(r'^\|\s*'+dim+r'\s*\|\s*(\d+)\s*/\s*'+str(limit)+r'\s*\|',report,re.M)
        require(len(rows)==1 and int(rows[0])<=limit,'请检查评分项 '+dim)
        total+=int(rows[0])
    grade='A' if total>=85 else 'B' if total>=70 else 'C' if total>=55 else 'D'
    require(record['score']==total and record['grade']==grade,'总分或等级不一致。')

def notify_workbuddy(link, live):
    """After commit only. Notify directory watchers without replacing or following the link."""
    try:
        if not link.is_symlink() or not link.samefile(live):
            return 'check_entry'
        os.utime(link, follow_symlinks=False)
        return 'link_touched'
    except (OSError, NotImplementedError, ValueError):
        # The skill and index have already committed. A stale menu is not a failed publish.
        return 'check_description'

def publish(token,preview):
    require(TOKEN.fullmatch(token),'草稿编号不合法。')
    real_dir(STAGE)
    job=STAGE/token
    real_dir(job)
    meta=job/'job.json'
    require(not meta.is_symlink() and meta.is_file(),'草稿元数据无效。')
    state=json.loads(meta.read_text(encoding='utf-8'))
    name=state['name']
    update=state['base'] is not None
    preflight(name,update)
    draft,live,link=job/name,SHARED/name,WB/name
    record=validate_draft(draft,state['quick'])
    if update and (live/'references/multimodal.json').exists():
        require(record.get('multimodal'),'不能丢弃已有的音画观察档案。')
    if update and (live/'references/cross-scene.json').is_file():
        require(record.get('cross_scene'),'不能丢弃跨场景记录。')
    if state.get('multimodal'):
        require(record.get('cross_scene'),'多模态档须提供语音核验及三人对照双轮匿名测评。')
        pack=evidence.load(draft/'references/cross-scene.json')
        require(len(pack['labels'])==(5 if update else 4),'请按是否有基线保留试卷。')
        if update:
            require(pack['baseline']==scene_review.digest(live/'SKILL.md'),'匿名回测基线与当前版本不同。')
        for name2 in ('voice.html','cross-scene.html'):
            require(name2 in (draft/'SKILL.md').read_text(),'请链接语音与盲测档案。')
        report=(draft/'FIDELITY.md').read_text().replace('**','')
        require(re.search(r'^\|\s*风格辨识度\s*\|\s*'+str(record['cross_scene']['style'])+r'\s*/\s*20\s*\|',report,re.M),'首题风格与原始记录不一致。')
        require(state.get('deep') and record.get('multimodal'),'多模态档须有已检查的音画记录。')
        require('multimodal.html' in (draft/'SKILL.md').read_text(),'请在技能正文引用音画档案。')
        require((draft/'references/fidelity-test/style.md').is_file() and
                (draft/'references/fidelity-test/style.md').stat().st_size>180,'须保留匿名风格评审依据。')
        if update:
            for rel in ('references/multimodal.json','references/fidelity-test/style.md'):
                require(not (live/rel).exists() or (live/rel).read_bytes()!=(draft/rel).read_bytes(),'多模态更新须重新核查并评审。')
    if state.get('deep'):
        e=record.get('evidence')
        require(e and e['reviewed'] and e['checked']==record['date'],'深度档须提供同次调研的来源档案。')
        manifest=evidence.load(draft/'references/evidence.json')
        require(manifest['searches'],'缺少公开演讲、访谈及视频的检索记录。')
        if e['warnings']:require(manifest['gaps'],'资料覆盖有限，请在 gaps 中交代证据边界。')
        validate_test(draft,record)
        if update:
            for rel in ('FIDELITY.md','references/fidelity-test/answers.md'):
                require(not (live/rel).is_file() or (draft/rel).read_bytes()!=(live/rel).read_bytes(),'必须重新独立评测，不能沿用旧答卷或评分。')
    if update and (live/'references/evidence.json').is_file():
        require(record.get('evidence'),'不能悄悄丢弃上版来源清单。')
    if update and record.get('evidence') and (live/'FIDELITY.md').exists() and (draft/'FIDELITY.md').exists():
        if (live/'SKILL.md').read_bytes()!=(draft/'SKILL.md').read_bytes():
            require((live/'FIDELITY.md').read_bytes()!=(draft/'FIDELITY.md').read_bytes(),'技能已变更，不能复用原评分。')

    if update:
        require(fingerprint(live)==state['base'],'原件在暂存后有变化，保留两份版本，请重新比较合并。')
    for row in collect():
        require(row['id']==name or row['name'].casefold()!=record['name'].casefold(),
                '已有同名人物：'+row['id']+'，请核对是否应更新。')
    index_state()
    if preview:
        return dict(preview=True,id=name,warnings=record.get('evidence',{}).get('warnings',[]),action='update' if update else 'new',link=str(link))
    mkdir(HISTORY)
    archive=HISTORY/token
    require(not exists(archive),'发布历史编号冲突。')
    created=moved=archived=False
    rel=os.path.relpath(live,WB)
    try:
        move(draft,live,swap=update)
        moved=True
        if update:
            require(fingerprint(draft)==state['base'],'提交前原件已变化，正在撤回本次交换。')
        if not exists(link):
            os.symlink(rel,link)
            created=True
        require(all(routes(name)),'无法确认两端入口。')
        for p in scan(live):
            other=link/p.relative_to(live)
            require(other.samefile(p) and os.access(other,os.R_OK),'无法从两端读取：'+str(p))
        items=collect()
        curr=next(row for row in items if row['id']==name)
        require(curr['workbuddy'] and curr['codex'],'目标未在索引双端就绪。')
        move(job,archive)
        archived=True
        write_index(items)
    except BaseException:
        if archived:
            move(archive,job)
        if created and link.is_symlink() and os.readlink(link)==rel:
            link.unlink()
        if moved:
            move(live,draft,swap=update)
        raise
    notice='link_created' if created else notify_workbuddy(link,live)
    return dict(id=name,codex=str(live),workbuddy=str(link),samefile=True,workbuddy_notice=notice,
                prior=str(archive/name) if update else None,**summary(items))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='action',required=True)
    q=sub.add_parser('prepare',help='新建暂存稿或复制已有角色')
    q.add_argument('name')
    q.add_argument('--update',action='store_true')
    q.add_argument('--quick',action='store_true',help='快速档校验前三个调研维度')
    q.add_argument('--deep',action='store_true',help='深度档须附可复核的来源档案和本轮评测')
    q.add_argument('--multimodal',action='store_true',help='多模态深度蒸馏，包含深度档全部检查')
    r=sub.add_parser('publish',help='从暂存稿发布一个人物、建立入口、刷新索引')
    r.add_argument('token')
    r.add_argument('--dry-run',action='store_true')
    sub.add_parser('index',help='根据人物技能重建索引，不创建链接')
    sub.add_parser('check',help='只读核对索引内容和双端文件入口')
    args=ap.parse_args()
    write=args.action!='check' and not getattr(args,'dry_run',False)
    with locked(write):
        if args.action=='prepare':
            require(not ((args.deep or args.multimodal) and args.quick),'深度档与快速档不能同时启用')
            result=prepare(args.name,args.update,args.quick,args.deep,args.multimodal)
        elif args.action=='publish':
            result=publish(args.token,args.dry_run)
        elif args.action=='index':
            items=collect()
            write_index(items)
            result=summary(items)
        else:
            result=check()
    print(json.dumps(dict(ok=True,**result),ensure_ascii=False))

if __name__=='__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, IndexError, TypeError, subprocess.SubprocessError, AttributeError) as e:
        print(json.dumps(dict(ok=False,error=str(e)),ensure_ascii=False),file=sys.stderr)
        sys.exit(1)
