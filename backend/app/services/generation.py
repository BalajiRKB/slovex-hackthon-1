"""Local structured story generation; model failures are explicit, never canned lessons."""
from __future__ import annotations
import json, re
from dataclasses import dataclass
from typing import Literal
import httpx
from pydantic import BaseModel, Field, field_validator
MODEL='qwen3:4b'
TAMIL_MODEL='qwen3:8b'
ACTIONS={'bounce','float','enter','fade','move','reveal','flow','zoom','pulse'}
BACKGROUNDS={'garden','sky','laboratory','diagram','space','ocean','classroom'}
@dataclass(frozen=True)
class GradeProfile:
    band:str; voice:str; detail:str; visual:str; words_per_minute:int

def grade_profile(grade:int)->GradeProfile:
    if not 1<=grade<=12: raise ValueError('Grade must be between 1 and 12')
    if grade<=3:return GradeProfile('early learner','short warm sentences','essential ideas with a curious character','friendly cartoon',140)
    if grade<=6:return GradeProfile('developing learner','everyday language','process names and cause and effect','cartoon diagrams',145)
    if grade<=9:return GradeProfile('middle school','precise language','mechanisms and simple formulas','labeled diagrams',150)
    return GradeProfile('advanced learner','technical readable language','mechanisms, equations and limitations','scientific diagrams',155)
class ProjectInput(BaseModel):
    topic:str=Field(min_length=3,max_length=180)
    grade:int=Field(ge=1,le=12)
    language:Literal['English','Tamil']='English'
    style:Literal['friendly_cartoon','educational_explainer','scientific_diagram']='friendly_cartoon'
    duration:Literal[30,60,90]=60
    narration_enabled:bool=True
    render_mode:Literal['2d','3d']='3d'
    @field_validator('topic')
    @classmethod
    def clean_topic(cls,v):
        v=re.sub(r'\s+',' ',v).strip()
        if len(v)<3 or any(c in v for c in '<>\\'):raise ValueError('Enter a clear educational topic')
        return v
class Character(BaseModel):
    id:str; name:str; type:str; personality:str
class Story(BaseModel):
    topic:str; grade:int; language:str; title:str
    learning_objectives:list[str]=Field(min_length=2,max_length=5)
    story_style:str; characters:list[Character]=Field(default_factory=list)
    story_summary:str; narrative:str=Field(min_length=30)
    key_concepts:list[str]=Field(min_length=2)
    estimated_duration_seconds:int=Field(ge=10,le=120)
class Action(BaseModel):
    target:str; type:str; start_seconds:float=0; duration_seconds:float=2
class Scene(BaseModel):
    scene_id:str; title:str; duration_seconds:float=Field(gt=0,le=90)
    background:str='diagram'; narration:str=Field(min_length=1)
    labels:list[str]=Field(default_factory=list)
    actions:list[Action]=Field(default_factory=list)
    visual:str='discovery'
class Shot(BaseModel):
    title:str=Field(max_length=60)
    narration:str=Field(min_length=15,max_length=650)
    visual:Literal['plant','sunlight','water','air','cloud','rain','river','space','orbit','electricity','magnet','cells','discovery']
    labels:list[str]=Field(min_length=1,max_length=3)
class Lesson(BaseModel):
    title:str
    learning_objectives:list[str]=Field(min_length=2,max_length=4)
    characters:list[Character]
    shots:list[Shot]=Field(min_length=3,max_length=5)
async def ollama_available(model=MODEL):
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r=await c.get('http://127.0.0.1:11434/api/tags');r.raise_for_status()
        return True,'ready' if any(m['name']==model for m in r.json().get('models',[])) else 'model_missing'
    except (httpx.HTTPError,ValueError):return False,'offline'
def clean_spoken_text(text):
    # Structured-output models sometimes pad a field with production notes.
    text=re.sub(r'\([^)]*(?:\bwords?\b|\bseconds?\b|\d+:\d+)[^)]*\)','',text,flags=re.I)
    text=re.sub(r'\[[^\]]*(?:\bwords?\b|\bseconds?\b|\d+:\d+)[^\]]*\]','',text,flags=re.I)
    text=re.sub(r'^[A-Z][A-Za-z ]{1,18}:\s*','',text).strip()
    text=re.sub(r'(^|(?<=[.!?])\s+)[\u0B80-\u0BFF ]{2,30}:\s*',r'\1',text)
    parts=re.split(r'(?<=[.!?])\s+',re.sub(r'\s+',' ',text));result=[]
    for part in parts:
        if not result or part!=result[-1]:result.append(part)
    return ' '.join(result).strip()

async def generate_lesson(request:ProjectInput,progress=lambda message:None):
    model=TAMIL_MODEL if request.language=='Tamil' else MODEL
    online,state=await ollama_available(model)
    if not online or state!='ready':raise RuntimeError(f'Local model {model} is {state}. Start Ollama and install this model, then retry.')
    rate=95 if request.language=='Tamil' else grade_profile(request.grade).words_per_minute
    words=round((request.duration-3)*rate/60)
    language_rule=('Write ALL titles, objectives, labels and spoken narration in natural Tamil using Tamil Unicode script, never transliterated Latin Tamil. Use simple familiar Tamil appropriate for the grade. Topic may be written in English; translate it. Only internal visual enum values and character IDs stay English.' if request.language=='Tamil' else 'Write ALL learner-facing titles, objectives, labels and narration in English.')
    schema=Lesson.model_json_schema()
    schema['properties']['shots'].update(minItems=4,maxItems=4)
    schema['$defs']['Shot']['properties']['narration']['minLength']=max(45,round(words*5/4))
    science=''
    if 'photosynth' in request.topic.lower():science='State that leaves use light energy from the Sun to turn water from roots and carbon dioxide from air into sugar; oxygen is released. Carbon dioxide enters leaves from surrounding air. Roots absorb water; leaves do not supply the incoming air. Light is energy, not food. The curious character must be a plant or a child observing a plant, not a child making sugar inside their body.'
    elif 'water cycle' in request.topic.lower():science='Water vapor is invisible gas. Clouds are tiny liquid droplets or ice crystals, not vapor. Droplets/ice grow and fall when gravity overcomes the upward air; do not say clouds get heavy. Include evaporation, condensation, precipitation and collection.'
    elif any(x in request.topic.lower() for x in ['orbit','planet','solar system']):science='The Sun\'s gravity curves a planet\'s path inward while its sideways velocity carries it forward. Earth\'s gravity keeps us on the ground. In an inertial frame there is no outward force balancing solar gravity; motion does not push back. Explain tangential motion simply, without confusing Earth and Sun gravity.'
    if request.language=='Tamil':
        language_rule+=' Use these exact Tamil science terms where applicable: photosynthesis=ஒளிச்சேர்க்கை; sunlight=சூரிய ஒளி; water=நீர்; carbon dioxide=கார்பன் டை ஆக்சைடு; sugar=சர்க்கரை; oxygen=ஆக்சிஜன்; roots=வேர்கள்; leaves=இலைகள்; evaporation=ஆவியாதல்; condensation=நீர்த்துளிகளாக மாறுதல்; rain=மழை. These are vocabulary references, not words to recite as a glossary.'
        if 'photosynth' in request.topic.lower():science+=' Tamil factual reference: தாவரங்கள் சூரிய ஒளியின் ஆற்றலைப் பயன்படுத்துகின்றன. வேர்கள் மண்ணிலிருந்து நீரை உறிஞ்சுகின்றன. இலைகள் காற்றிலிருந்து கார்பன் டை ஆக்சைடை எடுத்துக்கொள்கின்றன. இவற்றைக் கொண்டு தாவரங்கள் சர்க்கரையைத் தயாரிக்கின்றன. ஆக்சிஜன் காற்றில் வெளியிடப்படுகிறது. இந்தச் செயலே ஒளிச்சேர்க்கை.'
    prompt=f'''Write an accurate educational cartoon lesson as JSON. Topic: {request.topic!r}. Grade {request.grade}. Profile: {grade_profile(request.grade)}. Language: {request.language}. Visual style: {request.style}.
Use exactly 4 sequential shots with 2-3 spoken sentences each, a friendly curious character and a coherent mini story explaining this specific topic. Total spoken narration should be about {words} words across all shots for {request.duration} seconds. Meet the word budget closely. Explain the scientific process explicitly. Use warm, conversational speech with contractions, short questions and friendly reactions. Teach the real process with positive explanations. Avoid meta commentary, generic introductions, factual errors, and curriculum claims. For photosynthesis distinguish sunlight energy, water, carbon dioxide, sugar and oxygen. Match scientific detail and vocabulary to grade. Each shot selects the closest available visual and 1-3 short topic-specific labels (max 24 characters each). Narration must be one conversational narrator, without speaker name prefixes, stage directions, or quoted dialogue. Science requirements: {science} LANGUAGE REQUIREMENT: {language_rule} Return only the requested schema.'''
    try:
        async with httpx.AsyncClient(timeout=240) as c:
            r=await c.post('http://127.0.0.1:11434/api/generate',json={'model':model,'prompt':prompt,'format':schema,'stream':False,'think':False,'options':{'temperature':0.25,'num_ctx':8192,'num_predict':2600}});r.raise_for_status()
        lesson=Lesson.model_validate_json(r.json()['response'])
        for shot in lesson.shots:shot.narration=clean_spoken_text(shot.narration)
        count=sum(len(s.narration.split()) for s in lesson.shots)
        if count<words*.7 or count>words*1.4 or any('magic' in s.narration.lower() for s in lesson.shots):
            async with httpx.AsyncClient(timeout=240) as c:
                r=await c.post('http://127.0.0.1:11434/api/generate',json={'model':model,'prompt':prompt+'\nRewrite this draft to meet the narration word budget using direct conversational explanations. Each shot must explicitly teach part of the real process. Draft: '+lesson.model_dump_json(),'format':schema,'stream':False,'think':False,'options':{'temperature':0.2,'num_ctx':8192,'num_predict':2600}});r.raise_for_status()
            lesson=Lesson.model_validate_json(r.json()['response'])
        progress('Reviewing facts and spoken phrasing with local AI')
        review_schema=json.loads(json.dumps(schema))
        review_schema['$defs']['Shot']['properties']['narration']['minLength']=15
        # A second local pass checks facts and spoken phrasing before any rendering.
        async with httpx.AsyncClient(timeout=240) as c:
            review='You are reviewing an educational cartoon for factual accuracy and natural single-narrator speech. Return the corrected lesson in exactly the same JSON schema. Preserve the draft narrations and conversational style; make only necessary factual or wording corrections. Keep the topic and grade, aiming for '+str(words)+' spoken words total. Every narration field must contain only words to speak verbatim; omit production notes, timestamps, parenthetical word counts and repeated padding. Correct ambiguous scientific claims and remove speaker prefixes, repeated introductions and magic/metacommentary. Use concrete cause and effect. Grade '+str(request.grade)+'. Topic '+request.topic+'. Required facts: '+science+' Language requirement: '+language_rule+'\nDraft: '+lesson.model_dump_json()
            r=await c.post('http://127.0.0.1:11434/api/generate',json={'model':model,'prompt':review,'format':review_schema,'stream':False,'think':False,'options':{'temperature':0.15,'num_ctx':8192,'num_predict':2600}});r.raise_for_status()
            lesson=Lesson.model_validate_json(r.json()['response'])
        for shot in lesson.shots:
            shot.title=re.sub(r'^Shot \d+:\s*','',shot.title)
            shot.narration=clean_spoken_text(shot.narration)
            if len(shot.narration)<15:raise ValueError('The model returned an empty or unusable spoken scene.')
            if 'photosynth' in request.topic.lower():
                shot.narration=re.sub(r'Air comes from (?:the|my) leaves\.', 'Carbon dioxide from the air enters my leaves.',shot.narration,flags=re.I)
                shot.title=shot.title.replace('Magic','Making')
        if any(x in request.topic.lower() for x in ['orbit','planet','solar system']):
            text=' '.join(s.narration for s in lesson.shots).lower()
            if 'motion pushes back' in text or 'sun pulls us down' in text:raise ValueError('The orbital lesson did not pass the science review.')
    except (httpx.HTTPError,KeyError,ValueError) as e:raise RuntimeError('Local AI could not produce a valid lesson. Check Ollama and retry.') from e
    texts=[lesson.title]+[t for shot in lesson.shots for t in [shot.title,shot.narration,*shot.labels]]
    if request.language=='Tamil' and 'photosynth' in request.topic.lower() and any(term in ' '.join(texts) for term in ['புரட்சி','கார்பன் டைகார்பன்','விளக்கத்தின் மூலம்']):raise RuntimeError('Tamil science terminology did not pass review. Please retry.')
    if request.language=='Tamil' and any(not re.search(r'[\u0B80-\u0BFF]',t) for t in texts):raise RuntimeError('The local model did not return Tamil text for every video field. Retry generation.')
    if request.language=='English' and any(re.search(r'[\u0B80-\u0BFF]',t) for t in texts):raise RuntimeError('The local model returned mixed-language text. Retry generation.')
    narrative=' '.join(s.narration.strip() for s in lesson.shots)
    story=Story(topic=request.topic,grade=request.grade,language=request.language,title=lesson.title,learning_objectives=lesson.learning_objectives,story_style=request.style,characters=lesson.characters,story_summary=lesson.title,narrative=narrative,key_concepts=list(dict.fromkeys(x for s in lesson.shots for x in s.labels)),estimated_duration_seconds=request.duration)
    weights=[len(s.narration.split()) for s in lesson.shots];total=sum(weights);elapsed=0;scenes=[]
    for i,s in enumerate(lesson.shots):
        duration=round(request.duration*weights[i]/total,3) if i<len(weights)-1 else round(request.duration-elapsed,3)
        elapsed+=duration
        visual=s.visual
        # Keep the cartoon vocabulary consistent with the lesson domain.
        key=(' '.join(s.labels)+' '+s.title).lower()
        if request.language=='Tamil':
            key+=' '+('water' if 'நீர்' in key or 'தண்ணீர்' in key else '')+' '+('sunlight' if 'சூரிய' in key or 'ஒளி' in key else '')+' '+('oxygen' if 'ஆக்சிஜன்' in key or 'ஆக்ஸிஜன்' in key else '')+' '+('carbon' if 'கார்பன்' in key else '')+' '+('sugar' if 'சர்க்கரை' in key else '')
        if 'photosynth' in request.topic.lower():
            visual='air' if any(x in key for x in ['oxygen','carbon','air']) else 'water' if 'water' in key else 'sunlight' if any(x in key for x in ['light','sun']) else 'plant'
        elif any(x in request.topic.lower() for x in ['water cycle','rain form']):
            visual='rain' if any(x in key for x in ['rain','precip']) else 'cloud' if any(x in key for x in ['cloud','condens']) else 'river' if any(x in key for x in ['collect','river','runoff']) else 'river'
        elif any(x in request.topic.lower() for x in ['electric','circuit']):visual='electricity'
        elif any(x in request.topic.lower() for x in ['planet','orbit','solar system']):visual='orbit'
        scenes.append(Scene(scene_id=f'scene_{i+1:02}',title=s.title,duration_seconds=duration,background='space' if visual in {'space','orbit'} else 'garden',narration=s.narration.strip(),labels=s.labels,visual=visual))
    return story,scenes
