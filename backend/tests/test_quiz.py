import json,sys,copy
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parents[1]))
from app.services.quiz import QuizDraft,validate_quiz,public_quiz,lesson_version,check_answer
from app.services.rendering import caption_chunks,text_lines,font
SCENES=[{'scene_id':'scene_01','narration':'Plants use sunlight and water to make sugar. Oxygen is released into the air.','visual':'plant'}]
STORY={'grade':3,'language':'English','title':'Plant food'}
def quiz_fixture():
    questions=[]
    for i,word in enumerate(['sunlight','water','sugar','Oxygen','air']):
        questions.append({'id':i+1,'question':f'Which taught item is number {i+1}?','options':[word,'stone','sand','metal'],'answer_index':0,'explanation':'The video explains this plant process.','source_scene_id':'scene_01','evidence_quote':SCENES[0]['narration']})
    return {'version':lesson_version(STORY,SCENES),'grade':3,'language':'English','theme':'garden','questions':questions}
def test_exact_five_and_evidence_grounding():
    q=quiz_fixture();validate_quiz(QuizDraft.model_validate(q),SCENES,'English')
    invalid=copy.deepcopy(q);invalid['questions'][0]['evidence_quote']='The moon makes plant food.'
    with pytest.raises(ValueError,match='exact excerpt'):validate_quiz(QuizDraft.model_validate(invalid),SCENES,'English')
    for count in [4,6]:
        invalid=copy.deepcopy(q);invalid['questions']=(invalid['questions']*2)[:count]
        with pytest.raises(ValueError):QuizDraft.model_validate(invalid)
def test_answer_key_is_not_exposed_and_version_tracks_video():
    q=quiz_fixture();p=public_quiz(q)
    assert p['total']==5 and len(p['questions'])==5
    assert all('answer_index' not in x and 'explanation' not in x for x in p['questions'])
    assert check_answer(q,0,0)['correct'] and not check_answer(q,0,1)['correct']
    changed=copy.deepcopy(SCENES);changed[0]['narration']='A different video lesson.'
    assert lesson_version(STORY,changed)!=q['version']
def test_tamil_caption_chunks_fit_two_lines_without_losing_text():
    text='தாவரங்கள் சூரிய ஒளியைப் பயன்படுத்தி உணவு தயாரிக்கின்றன. வேர்கள் மண்ணிலிருந்து நீரை உறிஞ்சுகின்றன. இலைகள் காற்றிலிருந்து கார்பன் டை ஆக்சைடை எடுத்துக்கொள்கின்றன.'
    chunks=caption_chunks(text)
    assert ' '.join(chunks)==text
    assert all(len(text_lines(c,860,22))<=2 for c in chunks)
    assert font(22,False,True).getname()[0]=='Tamil Sangam MN'
def test_quiz_api_scoring_saved_reopen_and_stale_video(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main,'ROOT',tmp_path);monkeypatch.setattr(main,'DB',tmp_path/'quiz.sqlite3')
    with TestClient(main.app) as client:
        pid=client.post('/api/projects',json={'topic':'Plant food','grade':3}).json()['id']
        video=main.video_path(pid);video.parent.mkdir(parents=True);video.write_bytes(b'test-only-video')
        q=quiz_fixture();main.update(pid,status='ready',story=json.dumps(STORY),scenes=json.dumps(SCENES),quiz_data=json.dumps(q),quiz_version=q['version'],quiz_status='ready')
        assert client.get(f'/api/projects/{pid}/quiz').json()['total']==5
        assert 'quiz_data' not in client.get(f'/api/projects/{pid}').json()
        response=client.post(f'/api/projects/{pid}/quiz/submit',json={'version':q['version'],'answers':[0,0,1,0,0]})
        assert response.json()['score']==4 and response.json()['total']==5
        assert client.post(f'/api/projects/{pid}/quiz/submit',json={'version':'old-video','answers':[0]*5}).status_code==409
    with TestClient(main.app) as client:
        assert client.get(f'/api/projects/{pid}/quiz').json()['version']==q['version']
        changed=copy.deepcopy(SCENES);changed[0]['narration']='Changed video content.';main.update(pid,scenes=json.dumps(changed))
        assert not client.get(f'/api/projects/{pid}').json()['quiz_available']
        assert client.get(f'/api/projects/{pid}/quiz').status_code==409

def test_grounded_recall_is_five_distinct_questions_across_final_scenes():
    from app.services.quiz import grounded_recall_quiz
    scenes=[{'scene_id':'scene_01','narration':'Sunlight provides energy for plants.','labels':['Sunlight','energy'],'visual':'sunlight'}, {'scene_id':'scene_02','narration':'Roots take up water from soil.','labels':['Roots','water'],'visual':'water'}, {'scene_id':'scene_03','narration':'Leaves take carbon dioxide from air.','labels':['Leaves','carbon dioxide'],'visual':'air'}, {'scene_id':'scene_04','narration':'Plants make sugar and release oxygen.','labels':['sugar','oxygen'],'visual':'plant'}]
    quiz=grounded_recall_quiz(STORY,scenes)
    assert len(quiz['questions'])==5 and quiz['theme']=='garden'
    assert len({q['source_scene_id'] for q in quiz['questions']})==4
    assert any(q['options'][q['answer_index']]=='oxygen' for q in quiz['questions'])
    validate_quiz(QuizDraft.model_validate(quiz),scenes,'English')

def test_tamil_generation_is_paused_but_files_remain_readable(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main,'ROOT',tmp_path);monkeypatch.setattr(main,'DB',tmp_path/'english-only.sqlite3')
    with TestClient(main.app) as client:
        assert client.post('/api/projects',json={'topic':'Photosynthesis','grade':3,'language':'Tamil'}).status_code==422
        assert client.get('/api/settings').json()['languages']==['English']
