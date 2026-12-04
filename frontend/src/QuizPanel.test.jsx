// @vitest-environment jsdom
import React,{act} from 'react';
import {createRoot} from 'react-dom/client';
import {beforeEach,afterEach,expect,it,vi} from 'vitest';
import QuizPanel from './QuizPanel';
import App from './App';
import fixture from './quiz-fixture.json';
let container,root;
const publicQuiz={...fixture,questions:fixture.questions.map(({id,question,options})=>({id,question,options}))};
const project={id:'verified-video',topic:'Photosynthesis',language:'English',grade:3,duration:30,status:'ready',render_mode:'3d',video_url:'/api/projects/verified-video/video',poster_url:'/poster',quiz_available:true,story:{title:'Plant food'}};
const flush=async()=>{await Promise.resolve();await Promise.resolve();await Promise.resolve()};
const mount=async(element)=>{await act(async()=>{root.render(element);await flush()})};
const click=async(element)=>{await act(async()=>{element.dispatchEvent(new MouseEvent('click',{bubbles:true}));await flush()})};
const button=(text)=>[...container.querySelectorAll('button')].find(b=>b.textContent.includes(text));
beforeEach(()=>{
 globalThis.IS_REACT_ACT_ENVIRONMENT=true;localStorage.clear();HTMLElement.prototype.scrollIntoView=vi.fn();
 container=document.createElement('div');document.body.append(container);root=createRoot(container);
 vi.stubGlobal('fetch',vi.fn(async(url,options)=>{
  const body=options?.body?JSON.parse(options.body):null;let data;
  if(url.endsWith('/health'))data={ollama:{online:true,model:'ready'}};
  else if(url.endsWith('/projects'))data=[project];
  else if(url.endsWith('/quiz/answer')){const q=fixture.questions[body.question_index];data={correct:q.answer_index===body.answer,answer_index:q.answer_index,explanation:q.explanation,evidence_quote:q.evidence_quote}}
  else if(url.endsWith('/quiz/submit'))data={score:body.answers.filter((a,i)=>a===fixture.questions[i].answer_index).length,total:5,feedback:fixture.questions.map((q,i)=>({correct:q.answer_index===body.answers[i],answer_index:q.answer_index,explanation:q.explanation,evidence_quote:q.evidence_quote}))};
  else data=publicQuiz;
  return {ok:true,json:async()=>data};
 }));
});
afterEach(async()=>{await act(async()=>root.unmount());container.remove();vi.unstubAllGlobals()});
it('checks all five answers, shows feedback and score, resumes a saved attempt, and retries',async()=>{
 await mount(<QuizPanel project={project} api="http://local/api" onBack={()=>{}}/>);
 expect(container.querySelectorAll('[role=radio]')).toHaveLength(4);
 for(let i=0;i<5;i++){
  expect(container.textContent).toContain(`QUESTION ${i+1} OF 5`);
  const chosen=i===0?(fixture.questions[i].answer_index+1)%4:fixture.questions[i].answer_index;
  await click(container.querySelectorAll('[role=radio]')[chosen]);await click(button('Check my answer'));
  expect(container.textContent).toContain(fixture.questions[i].evidence_quote);
  await click(button(i===4?'See my score':'Next question'));
 }
 expect(container.querySelector('.quiz-score').textContent).toBe('4/ 5');
 await act(async()=>root.unmount());root=createRoot(container);
 await mount(<QuizPanel project={project} api="http://local/api" onBack={()=>{}}/>);
 expect(container.querySelector('.quiz-score').textContent).toBe('4/ 5');
 await click(button('Try again'));
 expect(container.textContent).toContain('QUESTION 1 OF 5');expect(container.querySelector('[aria-checked=true]')).toBeNull();
});
it('keeps video first and opens the associated quiz on the ended event',async()=>{
 await mount(<App/>);expect(container.querySelector('#lesson-quiz')).toBeNull();
 expect(container.querySelector('#language')).toBeNull();
 await act(async()=>{container.querySelector('video').dispatchEvent(new Event('ended',{bubbles:true}));await flush()});
 expect(container.querySelector('#lesson-quiz')).not.toBeNull();expect(container.textContent).toContain(fixture.questions[0].question);
});
