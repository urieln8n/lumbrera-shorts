import json,sys,subprocess,os,numpy as np,wave,asyncio
from playwright.async_api import async_playwright
G=json.load(open('guiones.json'));FPS=15
async def uno(nombre):
    g=G[nombre];os.makedirs(f'f_{nombre}',exist_ok=True)
    async with async_playwright() as p:
        b=await p.chromium.launch();pg=await b.new_page(viewport={'width':1080,'height':1920})
        await pg.add_init_script(f'window.GUION={json.dumps(g,ensure_ascii=False)}')
        await pg.goto('file://'+os.path.abspath(os.environ.get('PLANTILLA','plantilla.html')));await pg.evaluate('document.fonts.ready');await pg.wait_for_timeout(300)
        dur=await pg.evaluate('DUR');ev=await pg.evaluate('EVENTOS');json.dump({'dur':dur,'ev':ev},open(f'{nombre}.ev.json','w'))
        n=int(dur*FPS)
        for i in range(n):
            await pg.evaluate(f'draw({i/FPS})');await pg.screenshot(path=f'f_{nombre}/{i:05d}.png')
        await b.close()
    # audio sintético
    sr=44100;a=np.zeros(int(dur*sr)+sr)
    def tono(t0,fs,d,v,dec):
        tt=np.arange(int(d*sr))/sr;s=sum(np.sin(2*np.pi*f*tt) for f in fs)/len(fs)*np.exp(-tt*dec)*v;i=int(t0*sr);a[i:i+len(s)]+=s[:len(a)-i]
    for e in ev:
        k,t=e['k'],e['t']
        if k=='tic':tono(t,[1500],.06,.25,60)
        elif k=='ding':tono(t,[880,1320],1.2,.35,3)
        elif k=='ding2':tono(t,[660,990,1320],1.8,.3,2)
        elif k=='suave':tono(t,[523,784],1.5,.15,2.5)
        elif k=='whoosh':
            d=.5;tt=np.arange(int(d*sr))/sr;s=np.random.randn(len(tt))*np.sin(np.pi*tt/d)*.05;i=int(t*sr);a[i:i+len(s)]+=s
    # colchón suave (acorde sostenido) muy bajo
    tt=np.arange(len(a))/sr;pad=(np.sin(2*np.pi*130.8*tt)+np.sin(2*np.pi*196*tt)*.7+np.sin(2*np.pi*261.6*tt)*.4)*.03*(1+.3*np.sin(2*np.pi*.2*tt))
    a=a+pad;a=np.clip(a,-1,1);w=wave.open(f'{nombre}.wav','wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes((a*32767).astype(np.int16).tobytes());w.close()
    subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate',str(FPS),'-i',f'f_{nombre}/%05d.png','-i',f'{nombre}.wav','-vf','fps=30,format=yuv420p','-c:v','libx264','-preset','veryfast','-crf','20','-c:a','aac','-b:a','160k','-shortest',f'{nombre}.mp4'],check=True)
    print(nombre,round(dur,1),'s')
for nm in sys.argv[1:]: asyncio.run(uno(nm))
