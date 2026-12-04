"""Deterministic 2D cartoon renderer. No cloud services or generated executable code."""
from __future__ import annotations
import math, shutil, subprocess, wave, re
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
W,H,FPS=960,540,24
FONT='/System/Library/Fonts/Supplemental/Arial.ttf'
BOLD='/System/Library/Fonts/Supplemental/Arial Bold.ttf'
INK='#182b42';GREEN='#36ad78';GOLD='#ffc95a';BLUE='#559fe4'
@lru_cache(maxsize=30)
def font(n,bold=False,tamil=False):
    return ImageFont.truetype('/System/Library/Fonts/Supplemental/Tamil Sangam MN.ttc',n,index=1 if bold else 0) if tamil else ImageFont.truetype(BOLD if bold else FONT,n)
def run(args):
    r=subprocess.run(args,capture_output=True,text=True,timeout=240)
    if r.returncode:raise RuntimeError('Local rendering command failed: '+r.stderr[-900:])
    return r.stdout

@lru_cache(maxsize=1024)
def text_lines(text,width,size,bold=False):
    f=font(size,bold,bool(re.search(r'[\u0B80-\u0BFF]',text)));lines=[];line=''
    for word in text.split():
        candidate=(line+' '+word).strip()
        if f.getlength(candidate)>width and line:lines.append(line);line=word
        else:line=candidate
    if line:lines.append(line)
    return tuple(lines)

def wrapped(draw,text,xy,width,size=22,fill=INK,bold=False,max_lines=3):
    f=font(size,bold,bool(re.search(r'[\u0B80-\u0BFF]',text)))
    for i,line in enumerate(text_lines(text,width,size,bold)[:max_lines]):draw.text((xy[0],xy[1]+i*(size+8)),line,font=f,fill=fill)

@lru_cache(maxsize=256)
def caption_chunks(text):
    chunks=[];current=''
    for word in text.split():
        candidate=(current+' '+word).strip()
        if current and len(text_lines(candidate,860,22))>2:chunks.append(current);current=word
        else:current=candidate
    if current:chunks.append(current)
    return tuple(chunks) or ('',)

def caption_at(text,t,spoken):
    chunks=caption_chunks(text);word=max(0,t)/max(spoken,.01)*len(text.split());cumulative=0
    for chunk in chunks:
        cumulative+=len(chunk.split())
        if word<cumulative:return chunk
    return chunks[-1]

def face(d,x,y,r=24):
    for xx in [x-r*.3,x+r*.3]:d.ellipse((xx-3,y-3,xx+3,y+4),fill=INK)
    d.arc((x-9,y+2,x+9,y+13),0,180,fill=INK,width=2)
def sun(d,x,y,t,r=47):
    for i in range(10):
        a=i*math.pi/5+t*.3
        d.line((x+math.cos(a)*(r+8),y+math.sin(a)*(r+8),x+math.cos(a)*(r+20),y+math.sin(a)*(r+20)),fill=GOLD,width=5)
    d.ellipse((x-r,y-r,x+r,y+r),fill=GOLD);face(d,x,y,r)
def cloud(d,x,y,s=1):
    for dx,dy,r in [(-40,8,34),(0,-10,45),(40,9,32)]:d.ellipse((x+(dx-r)*s,y+(dy-r)*s,x+(dx+r)*s,y+(dy+r)*s),fill='white')
    d.rounded_rectangle((x-65*s,y,x+65*s,y+39*s),radius=20,fill='white')
def plant(d,x,y,t,growth=1):
    h=112*growth;top=y-h
    d.line((x,y,x,top),fill='#25785a',width=10)
    drift=math.sin(t*1.8)*6
    d.ellipse((x-82+drift,top+22,x+3+drift,top+65),fill=GREEN)
    d.ellipse((x-3+drift,top-8,x+84+drift,top+36),fill='#57c590')
    face(d,x+38+drift,top+8,20)
    d.polygon([(x-47,y),(x+47,y),(x+31,y+53),(x-31,y+53)],fill='#d58d66')
def drop(d,x,y,r=13):
    d.polygon([(x,y-r*2),(x-r,y),(x+r,y)],fill=BLUE)
    d.ellipse((x-r,y-r*.6,x+r,y+r),fill=BLUE)
def arrow(d,a,b,color=GREEN):
    d.line((*a,*b),fill=color,width=5);angle=math.atan2(b[1]-a[1],b[0]-a[0]);x,y=b
    d.polygon([(x,y),(x-15*math.cos(angle-.5),y-15*math.sin(angle-.5)),(x-15*math.cos(angle+.5),y-15*math.sin(angle+.5))],fill=color)
def frame(scene,t,total,index,count,grade):
    visual=scene['visual'];space=visual in {'space','orbit'}
    image=Image.new('RGB',(W,H),'#152940' if space else '#e7f5f5');d=ImageDraw.Draw(image)
    d.rounded_rectangle((24,22,170,53),radius=15,fill='#ffffff' if not space else '#2b455f')
    d.text((37,29),(f'லுமினா / வகுப்பு {grade}' if scene.get('language')=='Tamil' else f'LUMINA / GRADE {grade}'),font=font(14,True,scene.get('language')=='Tamil'),fill=INK if not space else 'white')
    d.text((W-147,31),(f'{index+1} / {count}' if scene.get('language')=='Tamil' else f'{index+1} / {count} SCENES'),font=font(13,True),fill='#536b7e' if not space else '#c6e6f5')
    wrapped(d,scene['title'],(40,70),870,29,'white' if space else INK,True,2)
    # Each visual has continuously animated topic objects, not a slideshow.
    if space:
        for i in range(40):
            x=(i*137+43)%W;y=145+(i*71)%235;r=1+(i%2)
            d.ellipse((x,y,x+r,y+r),fill='#a1bed4')
        sun(d,470,265,t,42)
        for k,(rx,ry,r,col) in enumerate([(130,60,17,BLUE),(215,94,26,GREEN),(315,125,34,'#e7a469')]):
            d.ellipse((470-rx,265-ry,470+rx,265+ry),outline='#456178',width=2)
            a=t*(.55-k*.12)+k*2;x=470+rx*math.cos(a);y=265+ry*math.sin(a)
            d.ellipse((x-r,y-r,x+r,y+r),fill=col);face(d,x,y,r)
    elif visual in {'plant','sunlight','water','air'}:
        d.ellipse((-100,342,1080,625),fill='#b4e3bd');plant(d,485,330,t,.85+.2*t/max(total,1));sun(d,200,195+math.sin(t)*7,t)
        cloud(d,765,175,.8)
        if visual in {'water','plant'}:
            for i in range(6):
                x=320+i*20;y=240+(t*42+i*29)%105;drop(d,x,y,7)
            arrow(d,(330,350),(430,340),BLUE)
        if visual in {'sunlight','plant'}:
            for i in range(4):
                phase=(t*.4+i*.25)%1;x=255+phase*170;y=200+phase*60
                d.ellipse((x-4,y-4,x+4,y+4),fill=GOLD)
            arrow(d,(265,206),(411,253),'#d5a430')
        if visual in {'air','plant'}:
            for i,label in enumerate(['CO₂','O₂']):
                x=630+math.sin(t+i)*26;y=265+i*53
                d.rounded_rectangle((x-35,y-19,x+35,y+19),radius=18,fill='white');d.text((x-21,y-12),label,font=font(19,True),fill=INK)
            arrow(d,(660,250),(565,260),BLUE);arrow(d,(557,306),(648,320),GREEN)
    elif visual in {'cloud','rain','river'}:
        d.polygon([(0,350),(200,205),(400,353),(600,250),(960,360),(960,420),(0,420)],fill='#9ac6b1')
        d.polygon([(380,310),(480,310),(650,420),(300,420)],fill=BLUE)
        sun(d,160,190,t,36);cloud(d,500+math.sin(t*.6)*18,195);cloud(d,740,235,.7)
        for i in range(12):
            x=430+(i*41)%180;y=240+(t*60+i*19)%115
            if visual!='river':drop(d,x,y,5)
        for i in range(5):
            y=350-(t*33+i*31)%120;x=255+math.sin(t+i)*15
            d.arc((x,y,x+19,y+22),0,230,fill='#73b9d5',width=3)
        arrow(d,(280,305),(337,228),BLUE)
    elif visual in {'electricity','magnet'}:
        d.rounded_rectangle((180,230,280,340),radius=16,fill='#456478');d.rectangle((211,214,249,230),fill=GOLD)
        d.text((213,260),'+',font=font(35,True),fill='white')
        d.line([(280,250),(660,250),(660,355),(230,355),(230,340)],fill='#527581',width=7)
        for i in range(9):
            phase=(t*.17+i/9)%1;x=290+phase*340
            d.ellipse((x-7,243,x+7,257),fill=GOLD)
        d.ellipse((606,181,714,289),fill=GOLD);face(d,660,230)
        d.rectangle((636,280,684,308),fill='#527581')
        if visual=='magnet':
            d.arc((365,265,495,375),0,180,fill='#e7847a',width=22)
    elif visual=='cells':
        for i,(x,y) in enumerate([(280,270),(480,240),(680,295)]):
            r=62+math.sin(t+i)*5
            d.ellipse((x-r,y-r,x+r,y+r),fill='#b7dfc6',outline=GREEN,width=5)
            d.ellipse((x-20,y-20,x+20,y+20),fill='#8a81bf');face(d,x,y)
            for k in range(4):
                a=k*1.57+t*.3;xx=x+40*math.cos(a);yy=y+40*math.sin(a)
                d.ellipse((xx-6,yy-4,xx+6,yy+4),fill=GREEN)
    else:
        # General concepts get an animated, labeled causal diagram and curious guide.
        for i,label in enumerate(scene['labels'][:3]):
            x=200+i*280;y=265+math.sin(t*1.5+i)*12
            d.ellipse((x-65,y-65,x+65,y+65),fill=[GOLD,'#a7d9ef','#a6dcb8'][i]);face(d,x,y,40)
            if i<min(2,len(scene['labels'])-1):arrow(d,(x+80,265),(x+190,265))
    # Topic-specific labels and timed readable captions are burned into the exported video.
    labels=scene['labels'][:3]
    for i,label in enumerate(labels):
        x=40+i*306
        d.rounded_rectangle((x,390,x+286,424),radius=14,fill='#ffffff' if not space else '#2b455f')
        wrapped(d,label,(x+12,397),264,17,INK if not space else 'white',True,1)
    caption=caption_at(scene['narration'],t,max(.01,total-.65))
    d.rounded_rectangle((24,440,936,516),radius=18,fill='#182b42')
    wrapped(d,caption,(44,452),865,22,'white',False,2)
    d.rounded_rectangle((24,530,936,535),radius=2,fill='#bad0d8')
    progress=(index+t/total)/count
    d.rounded_rectangle((24,530,24+int(912*progress),535),radius=2,fill=GREEN)
    return image

def prepare_audio(folder,scenes,narration,root,progress,language="English"):
    """Preserve conversational delivery; never slow speech to fill a requested slot."""
    audio=[];timings=[];counts=[]
    if narration:
        voice_name='ta_IN-google-medium' if language=='Tamil' else 'en_US-amy-medium'
        voice_path=root/'voices'/(voice_name+'.onnx')
        if not voice_path.is_file():raise RuntimeError(f'Local {language} voice is missing. Run .venv/bin/python -m piper.download_voices --download-dir data/voices {voice_name}, then retry.')
        import onnxruntime
        onnxruntime.disable_telemetry_events()
        from piper import PiperVoice,SynthesisConfig
        voice=PiperVoice.load(str(voice_path))
    for i,s in enumerate(scenes):
        if narration:
            progress(f'Voicing scene {i+1} of {len(scenes)} at natural pace')
            raw=folder/f'voice_raw_{i}.wav';wav=folder/f'voice_{i}.wav'
            with wave.open(str(raw),'wb') as out:voice.synthesize_wav(s['narration'],out,syn_config=SynthesisConfig(speaker_id=0 if language=='Tamil' else None,length_scale=1.0 if language=='Tamil' else .95,sentence_silence=.10))
            with wave.open(str(raw),'rb') as f:spoken=f.getnframes()/f.getframerate()
            if spoken<=0:raise RuntimeError('Local voice produced empty audio; retry generation.')
            # A modest synthetic pitch/formant lift makes the stock voice more youthful.
            # Tempo remains exactly 1: no dragged syllables, no imitation of a real child.
            target=spoken+.65
            count=math.ceil(target*FPS);target=count/FPS
            pitch=1.06 if language=='Tamil' else 1.12
            filters=f'rubberband=tempo=1:pitch={pitch}:formant=shifted,apad=whole_dur={target},atrim=duration={target}'
            run(['ffmpeg','-y','-v','error','-i',str(raw),'-af',filters,'-ar','44100','-ac','1',str(wav)]);audio.append(wav)
            timings.append({'scene_id':s['scene_id'],'spoken_seconds':round(spoken,3),'pause_seconds':round(target-spoken,3),'words':len(s['narration'].split()),'tempo':1.0,'pitch_ratio':pitch,'language':language,'voice_model':voice_name})
        else:count=round(s['duration_seconds']*FPS)
        counts.append(count);s['duration_seconds']=round(count/FPS,6)
    return audio,counts,timings

def overlay_3d(image,scene,t,total,index,count,grade):
    d=ImageDraw.Draw(image)
    d.rounded_rectangle((24,19,205,50),radius=13,fill='#ffffff')
    d.text((37,26),(f'லுமினா 3D / வகுப்பு {grade}' if scene.get('language')=='Tamil' else f'LUMINA 3D / GRADE {grade}'),font=font(14,True,scene.get('language')=='Tamil'),fill=INK)
    wrapped(d,scene['title'],(26,62),880,26,INK,True,1)
    for i,label in enumerate(scene['labels'][:3]):
        x=24+i*309;d.rounded_rectangle((x,391,x+292,425),radius=12,fill='#ffffff');wrapped(d,label,(x+12,399),268,16,INK,True,1)
    caption=caption_at(scene['narration'],t,max(.01,total-.65))
    d.rounded_rectangle((24,443,936,519),radius=17,fill=INK);wrapped(d,caption,(43,454),868,22,'white',False,2)
    d.rounded_rectangle((24,530,936,535),radius=2,fill='#bad0d8');d.rounded_rectangle((24,530,24+int(912*(index+t/total)/count),535),radius=2,fill=GREEN)
    return image

def render_video(pid,scenes,grade,duration,narration,root,progress=lambda x:None,render_mode='3d',language='English'):
    if not shutil.which('ffmpeg'):raise RuntimeError('FFmpeg is required to render video. Install ffmpeg and retry.')
    folder=root/'videos'/pid;folder.mkdir(parents=True,exist_ok=True)
    silent=folder/'animation.mp4';result=folder/'lesson.mp4'
    for s in scenes:s['language']=language
    audio,counts,timings=prepare_audio(folder,scenes,narration,root,progress,language)
    actual_duration=sum(counts)/FPS
    import json
    (folder/'narration-timing.json').write_text(json.dumps({'voice':'Local Piper Tamil' if language=='Tamil' else 'Piper Amy + generic youthful synthetic pitch treatment','language':language,'tempo':1.0,'requested_duration':duration,'actual_duration':actual_duration,'scenes':timings},indent=2))
    studio=None
    if render_mode=='3d':
        from .scene3d import Studio3D
        studio=Studio3D(W,H)
    args=['ffmpeg','-y','-v','error','-f','rawvideo','-vcodec','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-movflags','+faststart',str(silent)]
    poster=None
    with (folder/'render.log').open('w') as log:
        proc=subprocess.Popen(args,stdin=subprocess.PIPE,stderr=log)
        try:
            for i,(s,n) in enumerate(zip(scenes,counts)):
                progress(f'Rendering {render_mode.upper()} scene {i+1} of {len(scenes)}')
                for f in range(n):
                    t=f/FPS
                    image=overlay_3d(studio.frame(s,t,n/FPS,i),s,t,n/FPS,i,len(scenes),grade) if studio else frame(s,t,n/FPS,i,len(scenes),grade)
                    if poster is None and f==min(24,n-1):poster=image.copy()
                    proc.stdin.write(image.tobytes())
                if studio:studio.save(folder)
            proc.stdin.close()
            if proc.wait(timeout=180):raise RuntimeError('Video encoding failed. See local render log.')
        except BaseException:
            proc.kill();proc.wait();raise
        finally:
            if studio:studio.close()
    if audio:
        listing=folder/'audio.txt';listing.write_text(''.join(f"file '{p.name}'\n" for p in audio))
        combined=folder/'narration.wav';run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',str(listing),'-c:a','pcm_s16le',str(combined)])
        progress('Finishing your video')
        run(['ffmpeg','-y','-v','error','-i',str(silent),'-i',str(combined),'-c:v','copy','-c:a','aac','-b:a','128k','-t',str(actual_duration),'-movflags','+faststart',str(result)])
    else:shutil.copyfile(silent,result)
    if poster:poster.save(folder/'poster.jpg')
    return {'actual_duration':round(actual_duration,3),'render_mode':render_mode,'scenes':scenes}
