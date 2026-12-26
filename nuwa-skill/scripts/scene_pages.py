"""根据校验后的投票和音轨摘要生成离线页，无网络脚本。"""
from html import escape as e
from av_review import ms
def page(person,title,date,summary,body):
    return '''<!doctype html><!--nuwa-scenes1--><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+e(person)+' · '+e(title)+'''</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f4ed;color:#193932;font:16px/1.77 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;overflow-wrap:anywhere}header{background:#103c35;color:#faf8ec;padding:46px 0 25px}main,.in{width:min(94%,1060px);margin:auto}h1,h2,h3,b{line-height:1.4}h1,h2{font-family:Georgia,"Songti SC",serif}h1{font-size:clamp(28px,4.5vw,46px);margin:.3em 0}h2{margin:1.45em 0 .6em}h3{margin:0 0 8px}a,.hit{color:#14644e;font-weight:650}a{text-underline-offset:3px}header p{color:#d8e8e1}nav{padding:16px 0;display:flex;gap:16px;flex-wrap:wrap}section,details,.scroll{background:#fffef9;border:1px solid #deddd1;border-radius:12px;margin-bottom:12px;padding:18px}p{margin:8px 0}small,.note{color:#55665d}summary{cursor:pointer;font-weight:650}table{width:100%;border-collapse:collapse;white-space:nowrap;text-align:left;font-size:15px;font-variant-numeric:tabular-nums}td,th{padding:9px 12px;border-bottom:1px solid #e1e3d8}th{color:#376355}tr:nth-child(even){background:#f0f4eb}.scroll{overflow:auto;padding:4px}.bad{color:#98401a}strong{color:#955423}.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:15px 0 5px}.tile{padding-top:14px;border-top:1px solid #ccc}.metrics{display:flex;gap:28px;flex-wrap:wrap}.metrics b{font:600 30px/1.4 Georgia;display:block}footer{margin:32px 0}details div{margin-top:10px}small{display:block}a{cursor:pointer}@media(max-width:700px){.pair{grid-template-columns:1fr}header{padding-top:25px}.metrics{gap:15px}section,details{padding:12px}.metrics b{font-size:24px}table{font-size:14px}}@media print{details>*{display:block!important}.scroll{overflow:visible}table{font-size:10px}td,th{padding:3px}}
</style><header id="top"><div class="in">女娲　 /　'''+e(person)+'　 /　'+e(date)+'<h1>'+e(title)+'</h1>'+summary+'</div></header><main>'+body+'<footer><a href="#top">回到顶部 ↑</a></footer></main></html>\n'
def grid(labels,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+e(i)+'</th>' for i in labels)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(str(z))+'</td>' for z in r)+'</tr>' for r in rows)+'</tbody></table></div>'
def para(t):return '<p>'+e(t)+'</p>'
def render(a,mm,table,stats,loss):
    n=len(a['scenes']);labels=a['labels'];names=a['names']+['不确定'];v=len(stats)-4
    def line(x):return ' → '.join(str(x(i)) for i in range(v+1))
    def metric(value,key):return '<span><b>'+e(str(value))+'</b>'+e(key)+'</span>'
    head=para(a['verdict'])+'<div class="metrics">'+metric(line(lambda i:stats[i]['recognized']),'认对次数 / '+str(2*n))+metric(line(lambda i:stats[i]['stable']),'两轮都认对 / '+str(n))+metric(line(lambda i:stats[i]['avg']),'平均风格 / 20')+'</div>'
    h='<nav><a href="#performance">成绩</a><a href="#matrix">混淆情况</a><a href="#sample">匿名样本</a><a href="#test">事实与回测</a><a href="voice.html">语音与逐帧观察</a><a href="catalog.html">来源档案</a></nav>'
    h+='<h2 id="performance">同题对照</h2>'+grid(['版本','原制总分','正式风格','第一轮认出','第二轮认出','新制诊断'],[[labels[i],s['score'],s['style'],s['hits'][0],s['hits'][1],s['diagnostic']] for i,s in enumerate(stats[:v+1])])
    h+=para(a['audit'])+para(a['method'])
    h+=grid(['版本','思维 /25','认人 /20','场景 /20','回测 /15','诚实 /10','来源 /5','结构 /5'],[[labels[i]]+z['parts'] for i,z in enumerate(stats[:v+1])])
    h+='<p class="note">原制取立场三题、正式风格第一轮、边界、来源、结构。诊断分将立场按比例换算，认人按命中比例，场景按节奏、具体、适配三项平均折算，另计历史题。用未舍入的分值加总。两套分数不能相减。</p>'
    h+='<h2 id="matrix">被认成了谁</h2>'+grid(['样本来源']+names+['高信心认对','低信心认对','两轮都对'],[[labels[i]]+x['confusion']+[x['high'],x['low'],x['stable']] for i,x in enumerate(stats)])
    h+=para('每行按两轮合计。对照人物被猜成目标人物共 '+str(sum(r['confusion'][0] for r in stats[v+1:]))+' / '+str(n*6)+' 次。允许不确定。各版本共用对照答卷，实际人选比例不同。')+para(a['limits'])
    h+='<h2>逐场看差异</h2>'
    def verdict(i,s):return ' / '.join(names[r['guess']] for r in table[i][s])
    h+=grid(['场合']+[l+' · 两次猜测' for l in labels[:v+1]]+['风格均分','变化'],[[t]+[verdict(i,s) for i in range(v+1)]+[line(lambda i:stats[i]['scores'][s]),('%+.1f'%(stats[v]['scores'][s]-stats[0]['scores'][s])) if v else '—'] for s,t in enumerate(a['scenes'])])
    h+=para(a.get('regression',''))+para(a['next'])
    h+='<h2 id="sample">揭晓后的原始答卷</h2><p>均为测试生成的模拟文本，不能作为本人引语。四项依次为独特辨识度、节奏、动作或类比、场合适配，每项最高 5 分。每个编号仅在所在轮次有效。</p>'
    for s,t in enumerate(a['scenes']):
        h+='<details><summary>'+str(s+1).zfill(2)+'　'+e(t)+'　·　'+line(lambda i:stats[i]['scores'][s])+'</summary>'+para(a['questions'][s])+'<div class="pair">'
        for i,l in enumerate(labels):
            h+='<div class="tile"><b>'+e(l)+'</b>'+para(a['answers'][i][s])
            for j,r in enumerate(table[i][s]):
                cls='hit' if r['guess']==max(0,i-v) else 'bad'
                g=names[r['guess']];conf={'L':'低','M':'中','H':'高'}[r['confidence']]
                h+=f'<small class="{cls}">第{j+1}轮 {r["id"]}　{e(g)} · {conf}　'+ '/'.join(map(str,r['parts']))+'　'+str(r['total'])+'/20</small><small>'+e(r['why'])+'</small>'
            h+='</div>'
        h+='</div></details>'
    h+='<h2 id="test">事实核对和历史回测</h2>'+para(a['heldout'])
    for q,t in enumerate(a['facts']):
        h+='<details><summary>'+e(t)+'</summary>'
        for i in range(v+1):h+='<h3>'+e(labels[i])+'　'+str(a['basis'][i][q if q<4 else 6])+' 分</h3>'+para(a['replies'][i][q])
        h+='</details>'
    h+='<small>事前方案 SHA-256　'+a['plan']+'</small>'
    cpage=page(names[0],'跨场景匿名盲测',a['checked'],head,h)
    cc={x['clip']:x for x in mm['clips']}
    va=a['voices'];audio=sum(x['kind']=='audio' for x in va)
    total=sum(x['prosody']['end']-x['prosody']['start'] for x in va)
    detail=sum(cc[x['clip']]['detail']['count'] for x in va if x['kind']=='video')
    head=para(a['speech_notes'])+'<div class="metrics">'+metric(audio,'独立音频片段')+metric(len(va)-audio,'视频发言窗')+metric(detail,'本轮逐帧核看')+metric(round(total/1000,2),'秒语音测量窗')+'</div>'
    h='<nav><a href="cross-scene.html">盲测对照</a><a href="multimodal.html">累计音画记录</a><a href="catalog.html">来源档案</a></nav><h2>怎样读取数据</h2>'+para(a['search'])
    h+=para('主讲人窗口先核听分人。计数来自人工听辨的近似值，含重复和句内停顿，缩写按读法估计。短窗不宜推算整场。单声道 16 kHz，40 ms 窗，每 10 ms 一次。低于局部第 90 百分位减 24 dB 或 −66 dBFS 较高者的部分不估基频。75–320 Hz 内用归一化自相关峰，门槛 0.62，取达到最大峰 91% 的最早峰。')
    h+=para('基频和能量均列第 10、50、90 百分位，基频仅含通过门槛的窗。低能量至少 300 ms，算法与累计音画页不同。音量压缩、观众、回声及倍频或半频误差都可能干扰结果。重读来自听辨，不能以音量直接推算情绪。时间按各自版本计，剪辑或压缩音轨跳转可能有偏差。')
    h+=grid(['场景','样本','速率 / 分','估测基频 Hz','能量 dBFS','有效窗'],[[t['scene'],t['source'],str(p['rate'])+p['unit'],' / '.join(map(str,p['hz'])),' / '.join(map(str,p['db'])),str(p['valid'])+'/'+str(p['windows'])] for t in va for p in [t['prosody']]])
    for t in va:
        k=t['clip'];p=t['prosody'];st=t['start_ms'];fmt=lambda b:ms(st+b)
        h+='<section><h3>'+e(t['source']+'　'+t['scene'])+'</h3><a href="'+e(t['page'])+'" target="_blank" rel="noreferrer">原始入口 ↗</a>　核听 '+fmt(0)+' – '+fmt(t['duration'])+'<br>测量 '+fmt(p['start'])+' – '+fmt(p['end'])+'　约 '+str(p['count'])+' '+p['unit']
        h+=para(t['voice']+'　听辨重音集中在 '+t['stress']+'。')
        if t['kind']=='video':
            c=cc[k];d=c['detail'];ticks=c['trace']['ticks']
            h+='<a href="multimodal.html#'+e(k)+'">连续 '+str(d['count'])+' 帧　'+fmt(ticks[d['lo']])+' – '+fmt(ticks[d['hi']])+'</a>'+para(d['observation']+' 观察描述中的秒数从短片起点算起。')
        h+='<strong>如何迁移</strong>'+para(t['lesson'])+'<small>'+e(t['limit'])+'</small><small>低能量区间　'+('　'.join(fmt(b)+'–'+fmt(z) for b,z in p['quiet']) or '未检出')+'</small></section>'
    return {'cross-scene.html':cpage,'voice.html':page(names[0],'关键段落的声音与动作',a['checked'],head,h)}
