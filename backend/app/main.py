from __future__ import annotations
import asyncio,json,os,shutil,sqlite3,uuid,logging,importlib.util,time
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from pathlib import Path
from fastapi import BackgroundTasks,FastAPI,HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse,StreamingResponse
from pydantic import BaseModel,Field
from .services.generation import ProjectInput,Story,Scene,generate_lesson,ollama_available,MODEL,TAMIL_MODEL
from .services.rendering import render_video
from .services.quiz import generate_quiz,lesson_version,public_quiz,check_answer
ROOT=Path(os.getenv('LUMINA_DATA_DIR',Path(__file__).parents[2]/'data')).resolve();ROOT.mkdir(parents=True,exist_ok=True)
DB=ROOT/'lumina.sqlite3';worker=asyncio.Lock();scheduled=set();quiz_scheduled=set();log=logging.getLogger('lumina')
def now():return datetime.now(timezone.utc).isoformat()
def conn():
    c=sqlite3.connect(DB,timeout=20);c.row_factory=sqlite3.Row;return c
def init_db():
    with conn() as c:
        c.execute('CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY,topic TEXT NOT NULL,grade INTEGER NOT NULL,language TEXT NOT NULL,style TEXT NOT NULL,duration INTEGER NOT NULL,narration INTEGER NOT NULL,status TEXT NOT NULL,source TEXT,story TEXT,scenes TEXT,error TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)')
        if 'progress' not in [r[1] for r in c.execute('PRAGMA table_info(projects)')]:c.execute('ALTER TABLE projects ADD COLUMN progress TEXT')
        for name,definition in [('render_mode',"TEXT DEFAULT '2d'"),('actual_duration','REAL'),('quiz_data','TEXT'),('quiz_version','TEXT'),('quiz_status',"TEXT DEFAULT 'unavailable'"),('quiz_error','TEXT'),('timings','TEXT')]:
            if name not in [r[1] for r in c.execute('PRAGMA table_info(projects)')]:c.execute(f'ALTER TABLE projects ADD COLUMN {name} {definition}')
        c.execute("UPDATE projects SET status='failed', error='Generation was interrupted by a server restart. Please retry.' WHERE status NOT IN ('draft','ready','failed')")
def video_path(pid):return ROOT/'videos'/str(uuid.UUID(pid))/'lesson.mp4'
def project(row):
    d=dict(row);d['narration']=bool(d['narration']);d['story']=json.loads(d['story']) if d['story'] else None;d['scenes']=json.loads(d['scenes']) if d['scenes'] else []
    d['timings']=json.loads(d['timings']) if d.get('timings') else {}
    private_quiz=d.pop('quiz_data',None)
    d['quiz_available']=bool(private_quiz and d['story'] and d['quiz_version']==lesson_version(d['story'],d['scenes']))
    available=d['status']=='ready' and video_path(d['id']).is_file()
    d['video_url']=f"/api/projects/{d['id']}/video" if available else None
    d['poster_url']=f"/api/projects/{d['id']}/poster" if available else None
    return d
def one(pid):
    try:uuid.UUID(pid)
    except ValueError:raise HTTPException(404,'Project not found')
    with conn() as c:r=c.execute('SELECT * FROM projects WHERE id=?',(pid,)).fetchone()
    if not r:raise HTTPException(404,'Project not found')
    return project(r)
def update(pid,**values):
    values['updated_at']=now();columns=', '.join(f'{k}=?' for k in values)
    with conn() as c:c.execute(f'UPDATE projects SET {columns} WHERE id=?',(*values.values(),pid))
@asynccontextmanager
async def lifespan(app):init_db();yield
app=FastAPI(title='Lumina Learn AI',version='0.2.0',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],allow_methods=['*'],allow_headers=['*'])
@app.get('/api/health')
async def health():
    online,state=await ollama_available()
    return {'status':'healthy','ollama':{'online':online,'model':state,'name':MODEL},'language_models':{'English':MODEL},'ffmpeg':bool(shutil.which('ffmpeg')),'narration':(ROOT/'voices'/'en_US-amy-medium.onnx').is_file(),'languages':{'English':(ROOT/'voices'/'en_US-amy-medium.onnx').is_file()},'storage':str(ROOT),'render_modes':['2d','3d'],'three_d_available':importlib.util.find_spec('panda3d') is not None}
@app.get('/api/models')
async def models():
    online,state=await ollama_available();return {'required':MODEL,'ollama_online':online,'availability':state}
@app.get('/api/settings')
def settings():return {'default_grade':3,'default_language':'English','output_directory':str(ROOT),'render_concurrency':1,'tts':'Local Piper English Amy, natural tempo','languages':['English'],'quiz_questions':5,'render_modes':['2d','3d'],'three_d_available':importlib.util.find_spec('panda3d') is not None}
@app.post('/api/projects',status_code=201)
def create(request:ProjectInput):
    if request.language!='English':raise HTTPException(422,'English-only lessons are enabled for now.')
    pid=str(uuid.uuid4());stamp=now()
    with conn() as c:c.execute('INSERT INTO projects (id,topic,grade,language,style,duration,narration,status,created_at,updated_at,render_mode) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(pid,request.topic,request.grade,request.language,request.style,request.duration,int(request.narration_enabled),'draft',stamp,stamp,request.render_mode))
    return one(pid)
@app.get('/api/projects')
def list_projects():
    with conn() as c:rows=c.execute('SELECT * FROM projects ORDER BY created_at DESC').fetchall()
    return [project(r) for r in rows]
@app.get('/api/projects/{pid}')
def get_project(pid:str):return one(pid)
@app.delete('/api/projects/{pid}',status_code=204)
def delete(pid:str):
    p=one(pid)
    if p['language']!='English':raise HTTPException(422,'Tamil generation is paused. Create an English lesson instead.')
    if pid in scheduled:raise HTTPException(409,'Wait for generation to finish before deleting.')
    with conn() as c:c.execute('DELETE FROM projects WHERE id=?',(pid,))
async def pipeline(pid):
    quiz_task=None
    try:
        async with worker:
            started=time.perf_counter();p=one(pid)
            if p['language']!='English':raise RuntimeError('Tamil generation is paused. Create an English lesson instead.')
            update(pid,status='writing_story',error=None,progress='Writing and checking your English lesson with local AI',timings=None)
            request=ProjectInput(topic=p['topic'],grade=p['grade'],language='English',style=p['style'],duration=p['duration'],narration_enabled=p['narration'],render_mode=p['render_mode'])
            story,scenes=await generate_lesson(request,lambda message:update(pid,progress=message))
            story_seconds=time.perf_counter()-started;data=[s.model_dump() for s in scenes]
            update(pid,status='rendering',source='ollama',story=story.model_dump_json(),scenes=json.dumps(data),progress='Preparing '+p['render_mode'].upper()+' animation',quiz_status='preparing')
            async def prepare_quiz():
                quiz_start=time.perf_counter()
                try:
                    quiz=await generate_quiz(story.model_dump(),data)
                    elapsed=time.perf_counter()-quiz_start
                    update(pid,quiz_data=json.dumps(quiz,ensure_ascii=False),quiz_version=quiz['version'],quiz_status='ready',quiz_error=None)
                    return elapsed
                except Exception as exc:
                    log.exception('Quiz generation failed for %s',pid);update(pid,quiz_status='failed',quiz_error=str(exc)[:600]);return time.perf_counter()-quiz_start
            # The final spoken content is fixed now. Quiz creation runs alongside rendering.
            quiz_task=asyncio.create_task(prepare_quiz());render_start=time.perf_counter()
            rendered=await asyncio.to_thread(render_video,pid,data,p['grade'],p['duration'],p['narration'],ROOT,lambda message:update(pid,progress=message),p['render_mode'],'English')
            render_seconds=time.perf_counter()-render_start
            timings={'story_and_review_seconds':round(story_seconds,3),'render_and_voice_seconds':round(render_seconds,3),'video_ready_seconds':round(time.perf_counter()-started,3)}
            update(pid,status='ready',actual_duration=rendered['actual_duration'],scenes=json.dumps(rendered['scenes']),progress='Your video is ready',timings=json.dumps(timings))
            quiz_seconds=await quiz_task
            timings.update(quiz_seconds=round(quiz_seconds,4),total_seconds=round(time.perf_counter()-started,3));update(pid,timings=json.dumps(timings))
    except asyncio.CancelledError:
        if quiz_task:quiz_task.cancel()
        update(pid,status='failed',error='Generation was stopped. Retry when ready.',progress='Stopped');raise
    except Exception as exc:
        if quiz_task:quiz_task.cancel()
        log.exception('Generation failed for %s',pid);update(pid,status='failed',error=str(exc)[:1200],progress='Generation stopped')
    finally:scheduled.discard(pid)
@app.post('/api/projects/{pid}/generate',status_code=202)
async def generate(pid:str,tasks:BackgroundTasks):
    p=one(pid)
    if p['language']!='English':raise HTTPException(422,'Tamil generation is paused. Create an English lesson instead.')
    if pid in scheduled:raise HTTPException(409,'This lesson is already generating.')
    scheduled.add(pid);update(pid,status='queued',error=None,progress='Waiting for the local renderer',quiz_data=None,quiz_version=None,quiz_status='unavailable',quiz_error=None)
    tasks.add_task(pipeline,pid);return {'project_id':pid,'status':'queued'}
@app.get('/api/projects/{pid}/video')
def video(pid:str,download:bool=False):
    p=one(pid)
    if not p['video_url']:raise HTTPException(409,'Video is not ready. Generate this lesson first.')
    return FileResponse(video_path(pid),media_type='video/mp4',filename=f"lumina-grade-{p['grade']}-{pid[:8]}.mp4" if download else None)
@app.get('/api/projects/{pid}/poster')
def poster(pid:str):
    p=one(pid);path=video_path(pid).with_name('poster.jpg')
    if not p['video_url'] or not path.is_file():raise HTTPException(404,'Poster is not ready')
    return FileResponse(path,media_type='image/jpeg')
@app.get('/api/projects/{pid}/story')
def get_story(pid:str):
    p=one(pid)
    if not p['story']:raise HTTPException(409,'Story has not been generated')
    return p['story']
@app.put('/api/projects/{pid}/story')
def put_story(pid:str,story:Story):
    p=one(pid)
    if p['language']!='English':raise HTTPException(422,'Tamil generation is paused. Create an English lesson instead.')
    if pid in scheduled:raise HTTPException(409,'Generation is running')
    update(pid,story=story.model_dump_json(),status='draft',quiz_data=None,quiz_version=None,quiz_status='unavailable');return story
@app.get('/api/projects/{pid}/scenes')
def get_scenes(pid:str):return one(pid)['scenes']
@app.put('/api/projects/{pid}/scenes/{scene_id}')
def put_scene(pid:str,scene_id:str,scene:Scene):
    p=one(pid)
    if pid in scheduled:raise HTTPException(409,'Generation is running')
    scenes=p['scenes'];index=next((i for i,s in enumerate(scenes) if s['scene_id']==scene_id),None)
    if index is None:raise HTTPException(404,'Scene not found')
    scenes[index]=scene.model_dump();update(pid,scenes=json.dumps(scenes),status='draft',quiz_data=None,quiz_version=None,quiz_status='unavailable');return scenes[index]
@app.get('/api/projects/{pid}/events')
async def events(pid:str):
    one(pid)
    async def stream():
        previous=None
        while True:
            p=one(pid);state={k:p[k] for k in ['status','error','progress','video_url','poster_url']}
            if state!=previous:yield f'data: {json.dumps(state)}\n\n';previous=state
            if p['status'] in {'ready','failed'}:break
            await asyncio.sleep(.5)
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache'})


def saved_quiz(pid):
    p=one(pid)
    if not p['video_url']:raise HTTPException(409,'Generate the video before taking its quiz.')
    if not p['quiz_available']:raise HTTPException(409,p.get('quiz_error') or 'Quiz is not ready. Create it from this saved video.')
    with conn() as c:row=c.execute('SELECT quiz_data FROM projects WHERE id=?',(pid,)).fetchone()
    return json.loads(row['quiz_data'])
@app.get('/api/projects/{pid}/quiz')
def get_quiz(pid:str):return public_quiz(saved_quiz(pid))
async def build_saved_quiz(pid):
    try:
        async with worker:
            p=one(pid)
            if not p['video_url'] or not p['story']:raise RuntimeError('The saved video is not ready.')
            quiz=await generate_quiz(p['story'],p['scenes'])
            update(pid,quiz_data=json.dumps(quiz,ensure_ascii=False),quiz_version=quiz['version'],quiz_status='ready',quiz_error=None)
    except Exception as exc:update(pid,quiz_status='failed',quiz_error=str(exc)[:600])
    finally:quiz_scheduled.discard(pid)
@app.post('/api/projects/{pid}/quiz',status_code=202)
async def create_quiz(pid:str,tasks:BackgroundTasks):
    p=one(pid)
    if p['language']!='English':raise HTTPException(422,'Tamil quiz generation is paused.')
    if not p['video_url']:raise HTTPException(409,'Finish the video before creating a quiz.')
    if p['quiz_available']:return public_quiz(saved_quiz(pid))
    if pid in scheduled:return {'status':'preparing'}
    if pid not in quiz_scheduled:
        quiz_scheduled.add(pid);update(pid,quiz_status='preparing',quiz_error=None);tasks.add_task(build_saved_quiz,pid)
    return {'status':'preparing'}
class QuizAnswer(BaseModel):
    version:str
    question_index:int=Field(ge=0,le=4)
    answer:int=Field(ge=0,le=3)
class QuizSubmission(BaseModel):
    version:str
    answers:list[int]=Field(min_length=5,max_length=5)
@app.post('/api/projects/{pid}/quiz/answer')
def quiz_answer(pid:str,answer:QuizAnswer):
    quiz=saved_quiz(pid)
    if answer.version!=quiz['version']:raise HTTPException(409,'The lesson changed. Reload its quiz.')
    return check_answer(quiz,answer.question_index,answer.answer)
@app.post('/api/projects/{pid}/quiz/submit')
def quiz_submit(pid:str,submission:QuizSubmission):
    quiz=saved_quiz(pid)
    if submission.version!=quiz['version']:raise HTTPException(409,'The lesson changed. Reload its quiz.')
    if any(a not in range(4) for a in submission.answers):raise HTTPException(422,'Select one valid answer for each question.')
    feedback=[check_answer(quiz,i,a) for i,a in enumerate(submission.answers)]
    return {'score':sum(f['correct'] for f in feedback),'total':5,'feedback':feedback,'version':quiz['version']}
