"""Five-question quizzes grounded in the exact, final video narration."""
from __future__ import annotations
import hashlib,json,random,re,unicodedata,logging
import httpx
from pydantic import BaseModel,Field
from .generation import MODEL,TAMIL_MODEL,grade_profile

class Question(BaseModel):
    question:str=Field(min_length=5,max_length=300)
    options:list[str]=Field(min_length=4,max_length=4)
    answer_index:int=Field(ge=0,le=3)
    explanation:str=Field(min_length=5,max_length=400)
    source_scene_id:str
    evidence_quote:str=Field(min_length=5,max_length=650)
class QuizDraft(BaseModel):
    questions:list[Question]=Field(min_length=5,max_length=5)

def normalized(text):return ' '.join(unicodedata.normalize('NFC',text).casefold().split()).strip(' .!?।')
def lesson_version(story,scenes):
    data={'grade':story['grade'],'language':story['language'],'title':story['title'],'narration':[(s['scene_id'],s['narration']) for s in scenes]}
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def theme_for(scenes):
    visuals={s.get('visual') for s in scenes}
    if visuals & {'orbit','space'}:return 'space'
    if visuals & {'cloud','rain','river'}:return 'water'
    if visuals & {'plant','sunlight','water','air'}:return 'garden'
    if visuals & {'electricity','magnet'}:return 'electric'
    return 'discovery'
def validate_quiz(draft,scenes,language):
    sources={s['scene_id']:s['narration'] for s in scenes};seen=set()
    for q in draft.questions:
        key=normalized(q.question)
        if key in seen:raise ValueError('Questions must be distinct.')
        seen.add(key)
        if q.source_scene_id not in sources:raise ValueError('Unknown source scene.')
        if normalized(q.evidence_quote) not in normalized(sources[q.source_scene_id]):raise ValueError('Evidence must be an exact excerpt from the selected scene narration.')
        if normalized(q.options[q.answer_index]) not in normalized(q.evidence_quote):raise ValueError('Correct answer must be copied exactly as a short phrase from the evidence quote.')
        if len({normalized(o) for o in q.options})!=4:raise ValueError('Four distinct options are required.')
        visible=[q.question,q.explanation,*q.options]
        if language=='Tamil' and any(not re.search(r'[\u0B80-\u0BFF]',t) for t in visible):raise ValueError('All Tamil question, option and explanation text must use Tamil script.')
        if language=='English' and any(re.search(r'[\u0B80-\u0BFF]',t) for t in visible):raise ValueError('English quiz must use English text.')
    return draft
def grounded_recall_quiz(story,scenes):
    """Build five source-bound learning checks without a slow second story model.
    Concepts come from the video's labels and words, never a canned topic quiz.
    """
    tamil=story['language']=='Tamil';candidates=[];seen=set()
    vocabulary=(['சூரிய ஒளி','வேர்கள்','நீர்','கார்பன் டை ஆக்சைடு','சர்க்கரை','ஆக்சிஜன்','இலைகள்','ஆவியாதல்','மழை','மேகங்கள்'] if tamil else ['sunlight','roots','water','carbon dioxide','sugar','oxygen','evaporation','condensation','precipitation','collection','gravity','energy','vapor','droplets','rain'])
    for scene in scenes:
        narration=scene['narration']
        terms=list(dict.fromkeys(scene.get('labels',[])+vocabulary))
        local=[]
        for term in terms:
            # Tamil endings stay attached to the source word; no broken graphemes.
            match=re.search(re.escape(term)+r'[^\s.,!?;:]*',narration,flags=re.I)
            if not match:continue
            phrase=match.group().strip('.,!?;:')
            key=normalized(phrase)
            if key in seen or len(phrase)<3:continue
            sentences=[part.strip() for part in re.split(r'(?<=[.!?])\s+',narration)]
            sentence=next((part for part in sentences if phrase.casefold() in part.casefold()),narration)
            sentence_index=sentences.index(sentence) if sentence in sentences else 0
            if re.match(r'^(It|They|This|These|That)\b',sentence) and sentence_index>0:sentence=sentences[sentence_index-1]+' '+sentence
            # Remove dialogue labels from the question, while retaining verbatim evidence.
            sentence=re.sub(r'^[^:]{1,35}:\s*','',sentence)
            if len(sentence)>210:continue
            question=re.sub(re.escape(phrase),'____',sentence,count=1,flags=re.I)
            if question==sentence:continue
            local.append({'phrase':phrase,'question':question,'source_scene_id':scene['scene_id'],'evidence_quote':narration,'concept_sentence':sentence});seen.add(key)
        candidates.append(local)
    # Cover each scene first, then add an additional distinct concept from the film.
    ordered=[items[0] for items in candidates if items]+[item for items in reversed(candidates) for item in items[1:]]
    if len(ordered)<5:return None
    selected=ordered[:5];pool=list(dict.fromkeys(item['phrase'] for item in ordered));version=lesson_version(story,scenes);rng=random.Random(version);questions=[]
    for i,item in enumerate(selected):
        answer=item['phrase'];distractors=[x for x in pool if normalized(x)!=normalized(answer) and normalized(x) not in normalized(answer) and normalized(answer) not in normalized(x)]
        if len(distractors)<3:return None
        rng.shuffle(distractors);options=[answer]+distractors[:3];rng.shuffle(options)
        prefix=('விடுபட்ட சொல்லைத் தேர்ந்தெடுங்கள்: ' if story['grade']<=3 else 'காணொளியின் கருத்தை நிறைவு செய்யுங்கள்: ') if tamil else ('Choose the missing word: ' if story['grade']<=3 else 'Complete the idea from your film: ')
        explanation=('காணொளியில் இந்த வாக்கியத்தைக் கேட்டோம். சரியான சொல்: '+answer+' இங்கே பொருந்துகிறது.') if tamil else ('The video explains: '+item['concept_sentence'])
        questions.append({'id':i+1,'question':prefix+item['question'],'options':options,'answer_index':options.index(answer),'explanation':explanation,'source_scene_id':item['source_scene_id'],'evidence_quote':item['evidence_quote']})
    validate_quiz(QuizDraft.model_validate({'questions':questions}),scenes,story['language'])
    return {'version':version,'language':story['language'],'grade':story['grade'],'theme':theme_for(scenes),'format':'grounded_recall','questions':questions}

async def generate_quiz(story,scenes):
    recall=grounded_recall_quiz(story,scenes)
    if recall:return recall
    language=story['language'];version=lesson_version(story,scenes)
    source=[{'scene_id':s['scene_id'],'narration':s['narration']} for s in scenes]
    prompt=f'''Make exactly FIVE distinct multiple-choice questions for a Grade {story['grade']} learner after this video. Language: {language}. Profile: {grade_profile(story['grade'])}.
Use ONLY the facts explicitly stated in these final narration excerpts. Every question must have four short, distinct options with exactly one correct answer. The correct option MUST be copied as an EXACT short phrase/word from the selected source scene narration, including Tamil word endings. Select the exact source_scene_id; the server will attach its narration as evidence. Do not include an evidence_quote field in your JSON. Ask a natural question that this narration directly answers. Each explanation is one short sentence explaining the taught concept. Cover several scenes; five different learning checks, never five rewordings of one question. Use clear grade-appropriate wording. All question/option/explanation text must be {'Tamil Unicode script, no English or romanized Tamil' if language=='Tamil' else 'English'}. Internal source IDs stay unchanged. No facts from outside the supplied video, no word-count notes. Do not refer to the correct option by its letter in explanations. Return JSON only.
VIDEO: {json.dumps(source,ensure_ascii=False)}'''
    schema=QuizDraft.model_json_schema()
    # Evidence is bound by the server to the full final scene; the model only selects an ID.
    question_schema=schema['$defs']['Question']
    question_schema['properties'].pop('evidence_quote',None)
    question_schema['required'].remove('evidence_quote')
    question_schema['properties']['source_scene_id']['enum']=[s['scene_id'] for s in scenes]
    error=''
    for attempt in range(3):
        async with httpx.AsyncClient(timeout=240) as client:
            response=await client.post('http://127.0.0.1:11434/api/generate',json={'model':TAMIL_MODEL if language=='Tamil' else MODEL,'prompt':prompt+ ('\nPrevious validation failed: '+error+' Correct this while using the exact source text.' if error else ''),'format':schema,'stream':False,'think':False,'options':{'temperature':.2,'num_ctx':8192,'num_predict':3200}})
            response.raise_for_status()
        try:
            raw=json.loads(response.json()['response'])
            for question in raw.get('questions',[]):
                source_scene=next((s for s in scenes if s['scene_id']==question.get('source_scene_id')),None)
                question['evidence_quote']=source_scene['narration'] if source_scene else ''
            draft=validate_quiz(QuizDraft.model_validate(raw),scenes,language)
            # Deterministic shuffle prevents a predictable "always choose A" quiz.
            rng=random.Random(version);questions=[]
            for i,q in enumerate(draft.questions):
                correct=q.options[q.answer_index];options=q.options.copy();rng.shuffle(options)
                item=q.model_dump();item.update(id=i+1,options=options,answer_index=options.index(correct));questions.append(item)
            return {'version':version,'language':language,'grade':story['grade'],'theme':theme_for(scenes),'questions':questions}
        except (ValueError,KeyError) as exc:
            error=str(exc);logging.getLogger('lumina').warning('Quiz attempt %s failed validation: %s',attempt+1,error)
    raise RuntimeError('The local model could not produce five grounded questions. Please retry the quiz. '+error[:200])
def public_quiz(quiz):
    return {**{k:quiz[k] for k in ['version','language','grade','theme']},'total':5,'questions':[{'id':q['id'],'question':q['question'],'options':q['options']} for q in quiz['questions']]}
def check_answer(quiz,index,answer):
    q=quiz['questions'][index]
    return {'question_id':q['id'],'correct':answer==q['answer_index'],'answer_index':q['answer_index'],'explanation':q['explanation'],'evidence_quote':q['evidence_quote'],'source_scene_id':q['source_scene_id']}
