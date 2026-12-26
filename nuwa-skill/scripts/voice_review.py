#!/usr/bin/env python3
"""测量本地 16 kHz 单声道 PCM16 WAV 中已核听的发言。窗以毫秒指定，只输出汇总。"""
import argparse,hashlib,json,wave
from pathlib import Path

def measure(path,start,end,count,unit='词'):
    import numpy as np
    if not (0<=start<end<=120000 and end-start>=1000 and count>0 and unit in ('词','字','音节')):raise ValueError('窗口或计数不合规')
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>5000000:raise ValueError('请用本地短片')
    with wave.open(str(p),'rb') as f:
        if (f.getnchannels(),f.getframerate(),f.getsampwidth())!=(1,16000,2) or f.getnframes()<end*16:raise ValueError('请用完整 PCM16 WAV')
        f.setpos(start*16);b=f.readframes(16*(end-start))
    if len(b)!=32*(end-start):raise ValueError('音轨截断')
    x=np.frombuffer(b,dtype='<i2').astype(float)/32768
    y=np.lib.stride_tricks.sliding_window_view(x,640)[::160]
    y=y-y.mean(axis=1,keepdims=True)
    power=np.cumsum(y*y,axis=1)
    db=10*np.log10(power[:,-1]/640+1e-12)
    threshold=max(-66,float(np.percentile(db,90))-24)
    # FFT 实现线性自相关。各滞后只在重叠部分归一化。
    lag=np.arange(49,215)
    co=np.fft.irfft(abs(np.fft.rfft(y,n=2048,axis=1))**2,n=2048,axis=1)[:,lag]
    co/=np.sqrt(power[:,639-lag]*np.maximum(0,power[:,-1:]-power[:,lag-1])+1e-16)
    estimates=[]
    for i,v in enumerate(co):
        if db[i]<threshold:continue
        peaks=np.where((v[1:-1]>v[:-2])&(v[1:-1]>=v[2:])&(v[1:-1]>=.62))[0]+1
        if len(peaks):
            j=next(j for j in peaks if v[j]>=.91*max(v[peaks]))
            estimates.append(16000/lag[j])
    if len(estimates)<15:raise ValueError('有效周期不足，重新选段或报告不能测量')
    def quant(z):return np.round(np.percentile(z,[10,50,90]),1).tolist()
    quiet=[];s=None
    for i,q in enumerate(list(db<threshold)+[False]):
        if q and s is None:s=i
        if not q and s is not None:
            if i-s>=30:quiet.append([start+s*10,start+i*10])
            s=None
    return dict(start=start,end=end,count=count,unit=unit,rate=round(count*60000/(end-start),1),hz=quant(estimates),db=quant(db),valid=len(estimates),windows=len(db),quiet=quiet,pcm=hashlib.sha256(b).hexdigest())

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav',type=Path)
    for p in ('start','end','count'):parser.add_argument(p,type=int)
    parser.add_argument('--unit',choices=['字','词','音节'],default='词')
    args=parser.parse_args()
    try:print(json.dumps(measure(**dict(path=args.wav,start=args.start,end=args.end,count=args.count,unit=args.unit)),ensure_ascii=False))
    except ImportError:parser.error('测量需要 NumPy 1.20 以上。阅读和校验不需要安装。')
