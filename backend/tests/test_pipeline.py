import asyncio,json,sys
from pathlib import Path
from unittest.mock import AsyncMock
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]))
from app.services import generation as g
from app.services.rendering import frame

@pytest.mark.parametrize('duration',[30,60,90])
def test_local_lesson_contract_and_timing(monkeypatch,duration):
    lesson={'title':'The water journey','learning_objectives':['Explain evaporation','Explain condensation'],'characters':[], 'shots':[{'title':t,'narration':n,'visual':v,'labels':[t]} for t,n,v in [('Water rises','The Sun warms liquid water. It evaporates into invisible water vapor.','water'),('Clouds form','Water vapor cools and condenses into tiny liquid droplets, forming clouds.','cloud'),('Rain falls','Larger drops fall as rain and water collects in rivers.','rain')]]}
    seen={}
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'response':json.dumps(lesson)}
    class Client:
        def __init__(self,**kw):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,url,**kw):seen.update(kw['json']);return Response()
    monkeypatch.setattr(g,'ollama_available',AsyncMock(return_value=(True,'ready')))
    monkeypatch.setattr(g.httpx,'AsyncClient',Client)
    story,scenes=asyncio.run(g.generate_lesson(g.ProjectInput(topic='Water cycle',grade=6,duration=duration)))
    assert seen['think'] is False
    assert sum(s.duration_seconds for s in scenes)==pytest.approx(duration)
    assert all(s.narration.strip() for s in scenes)
    assert story.topic=='Water cycle' and story.grade==6
    assert 'evaporates' in story.narrative

def test_missing_model_has_no_canned_fallback(monkeypatch):
    monkeypatch.setattr(g,'ollama_available',AsyncMock(return_value=(True,'model_missing')))
    with pytest.raises(RuntimeError,match='model_missing'):
        asyncio.run(g.generate_lesson(g.ProjectInput(topic='Photosynthesis',grade=3)))

def test_cartoon_objects_animate_between_frames():
    scene={'title':'A plant makes food','visual':'plant','narration':'A plant uses sunlight, water and carbon dioxide to make sugar.','labels':['Sunlight','Water','Sugar']}
    a=frame(scene,1,10,0,3,3);b=frame(scene,2,10,0,3,3)
    assert a.size==(960,540)
    # The illustration area changes even while the same caption is displayed.
    assert a.crop((100,150,850,380)).tobytes()!=b.crop((100,150,850,380)).tobytes()

def test_api_validation_and_missing_video_are_explicit(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main,'ROOT',tmp_path)
    monkeypatch.setattr(main,'DB',tmp_path/'test.sqlite3')
    with TestClient(main.app) as client:
        response=client.post('/api/projects',json={'topic':'Photosynthesis','grade':3})
        assert response.status_code==201
        pid=response.json()['id']
        assert response.json()['video_url'] is None
        assert client.get(f'/api/projects/{pid}/video').status_code==409
        assert client.post('/api/projects',json={'topic':'Plants','grade':13}).status_code==422
        assert client.post('/api/projects',json={'topic':'Plants','grade':3,'language':'Tamil'}).status_code==422
        main.update(pid,status='rendering')
    # A server restart must surface an interrupted job rather than leave a spinner forever.
    with TestClient(main.app) as client:
        p=client.get(f'/api/projects/{pid}').json()
        assert p['status']=='failed' and 'restart' in p['error']

def test_3d_renderer_has_geometry_camera_lights_and_motion(tmp_path):
    from app.services.scene3d import Studio3D
    studio=Studio3D(480,270)
    try:
        scene={'visual':'plant','labels':['Sunlight','Water','Sugar']}
        a=studio.frame(scene,0,10,0)
        b=studio.frame(scene,2,10,0)
        studio.save(tmp_path)
        proof=json.loads((tmp_path/'render3d.json').read_text())
        assert proof['projection']=='perspective'
        assert proof['mesh_nodes']>20 and proof['triangle_count']>1000
        assert proof['animated_nodes']>10 and len(proof['lighting'])==3
        assert a.tobytes()!=b.tobytes()
        assert (tmp_path/'scene3d.bam').stat().st_size>1000
    finally:studio.close()

def test_narration_never_stretches_to_fill_requested_video(tmp_path,monkeypatch):
    import types,wave,struct
    from app.services.rendering import prepare_audio
    voices=tmp_path/'voices';voices.mkdir();(voices/'en_US-amy-medium.onnx').touch()
    folder=tmp_path/'video';folder.mkdir()
    class Voice:
        @classmethod
        def load(cls,*args):return cls()
        def synthesize_wav(self,text,out,**kw):
            out.setnchannels(1);out.setsampwidth(2);out.setframerate(22050);out.writeframes(b'\0\0'*22050)
    monkeypatch.setitem(sys.modules,'piper',types.SimpleNamespace(PiperVoice=Voice,SynthesisConfig=lambda **kw:kw))
    scene={'scene_id':'scene_01','narration':'A short natural sentence.','duration_seconds':60}
    audio,counts,timing=prepare_audio(folder,[scene],True,tmp_path,lambda x:None)
    assert counts[0]/24<1.8 # A one-second utterance must not become a 60-second drawl.
    assert timing[0]['tempo']==1 and .65<=timing[0]['pause_seconds']<.7
    with wave.open(str(audio[0]),'rb') as f:assert f.getnframes()/f.getframerate()<1.8

def test_spoken_text_excludes_production_notes_and_repeated_padding():
    text='Leafy: Sunlight gives me energy. (12 words, 0:00-0:08s) (12 words, 0:00-0:08s) Water enters my roots. Water enters my roots.'
    assert g.clean_spoken_text(text)=='Sunlight gives me energy. Water enters my roots.'
