import subprocess,json,sys,pathlib,asyncio,math
H=pathlib.Path(__file__).parent.resolve();O=H/'out';O.mkdir(exist_ok=True);FAKE='--fake-tts' in sys.argv
TEXT=['ملفك مليء بالمعلومات، والنموذج يراه فوضى؟','أداة ماركت إت داون من مايكروسوفت تحوّل ملفات بي دي إف وورد وإكسل وباوربوينت إلى صيغة ماركداون.','ثبّتها، ثم حوّل ملفك بأمر واحد.','والجدول يبقى جدولًا يسهل على النموذج قراءته.','الأداة مفتوحة المصدر، وبعض الميزات السحابية مدفوعة. أي ملف ستجرّبه أولًا؟']
CUT=[0,4,10,17,24,30]
def run(*a):subprocess.run(['ffmpeg','-y','-loglevel','error',*map(str,a)],check=True)
def probe(f):return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(f)]))
async def tts(t,f):
    import edge_tts
    await edge_tts.Communicate(t,'ar-SA-HamedNeural').save(str(f))
import wave,time
def pcm(f):
    with wave.open(str(f)) as w:return w.readframes(w.getnframes())
dur=[];speech=[];seg=[]
for i,t in enumerate(TEXT):
    mp3=O/f'{i}.mp3';raw=O/f'raw{i}.wav'
    if FAKE:run('-f','lavfi','-i',f'sine=frequency=300:duration={2+i*1.3}',mp3)
    else:
        for n in range(3):
            try:asyncio.run(tts(t,mp3));break
            except Exception as e:
                print('edge-tts attempt',n+1,'failed:',repr(e),flush=True)
                if n==2:raise
                time.sleep(10)
    run('-i',mp3,'-ar',48000,'-ac',1,'-c:a','pcm_s16le',raw)
    n=len(pcm(raw));sec=n/96000;d=math.ceil((sec+0.4)*30)/30
    run('-i',raw,'-af','apad','-t',d,'-c:a','pcm_s16le',O/f'{i}.wav')
    speech.append(sec);dur.append(d)
    seg.append({'n':i+1,'speech_s':round(sec,3),'slot_s':round(d,3),'all_samples_kept':pcm(O/f'{i}.wav')[:n]==pcm(raw)})
(O/'list.txt').write_text(''.join(f"file '{(O/f'{i}.wav').resolve()}'\n" for i in range(5)))
run('-f','concat','-safe',0,'-i',O/'list.txt',O/'voice.wav')
start=[sum(dur[:i]) for i in range(6)];total=start[5]
def anim(t):
    i=max(j for j in range(5) if start[j]<=t+1e-6);return CUT[i]+min((t-start[i])/dur[i],0.999)*(CUT[i+1]-CUT[i])
mp4=O/('TEST-fake-audio.mp4' if FAKE else 'markitdown.mp4')
ff=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','image2pipe','-framerate','30','-i','-','-i',str(O/'voice.wav'),'-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(mp4)],stdin=subprocess.PIPE)
from playwright.sync_api import sync_playwright
bad=[]
with sync_playwright() as p:
    b=p.chromium.launch();g=b.new_page(viewport={'width':1080,'height':1920});g.goto((H/'s.html').as_uri());g.evaluate('document.fonts.ready')
    for n in range(round(total*30)):
        g.evaluate(f'seek({anim(n/30)})');ff.stdin.write(g.screenshot(type='jpeg',quality=90))
    for i in range(5):
        g.evaluate(f'seek({CUT[i+1]-0.5})');g.screenshot(path=str(O/f'shot{i}.png'))
        bad+=g.evaluate("[...document.querySelectorAll('.s h,.w,.f')].filter(e=>e.offsetParent&&+getComputedStyle(e).opacity>0.01).filter(e=>{const r=e.getBoundingClientRect();return r.width>2&&(r.left<0||r.right>1080||r.top<0||r.bottom>1920)}).map(e=>e.textContent.slice(0,30))")
ff.stdin.close();assert ff.wait()==0
run(*sum([['-i',O/f'shot{i}.png'] for i in range(5)],[]),'-filter_complex','hstack=5,scale=1800:-1','-frames:v',1,O/'contact-sheet.jpg')
j=probe(mp4);v=next(s for s in j['streams'] if s['codec_type']=='video');a=[s for s in j['streams'] if s['codec_type']=='audio']
vol=subprocess.run(['ffmpeg','-i',str(mp4),'-af','volumedetect','-f','null','-'],capture_output=True,text=True).stderr
mean=float(vol.split('mean_volume:')[1].split()[0])
checks={'h264':v['codec_name']=='h264','1080x1920':(v['width'],v['height'])==(1080,1920),'30fps':v['r_frame_rate']=='30/1','audio':bool(a),'not_silent':mean>-45,'speech_not_cut':all(x['all_samples_kept'] for x in seg) and pcm(O/'voice.wav')==b''.join(pcm(O/f'{i}.wav') for i in range(5)),'video_covers_speech':float(v['duration'])>=start[4]+speech[4],'av_match':bool(a) and abs(float(a[0]['duration'])-float(v['duration']))<0.15,'in_frame':not bad}
(O/'qa.json').write_text(json.dumps({'checks':checks,'voice':'FAKE TONE' if FAKE else 'ar-SA-HamedNeural','duration':total,'video_s':float(v['duration']),'audio_s':float(a[0]['duration']) if a else 0,'last_speech_ends_s':round(start[4]+speech[4],3),'segments':seg,'mean_db':mean,'fake_audio':FAKE,'human_review':['النطق','وضوح العربية','الحركة']},ensure_ascii=False,indent=1))
ts=lambda x:f'00:{int(x//60):02}:{int(x%60):02},{int(x*1000%1000):03}'
(O/'subtitles.srt').write_text(''.join(f'{i+1}\n{ts(start[i])} --> {ts(start[i]+speech[i])}\n{t}\n\n' for i,t in enumerate(TEXT)))
(O/'post.txt').write_text('حوّل ملفاتك إلى نص منظم قبل أن تعطيها للذكاء الاصطناعي.\n#الذكاء_الاصطناعي #إنتاجية\n\nالمصدر: https://github.com/microsoft/markitdown\n\nنص التعليق:\n'+'\n'.join(TEXT))
print(checks,total);sys.exit(0 if all(checks.values()) else 1)
