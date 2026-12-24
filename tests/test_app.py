import os
os.environ['DEMO_MODE']='true'
os.environ['DATABASE_URL']='sqlite://'
os.environ['JWT_SECRET']='test-secret-only-not-for-production-123456789'
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine, text
from fastapi.testclient import TestClient
from app import main as m
m.engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)

def login(client,name):
    assert client.post('/api/register',json={'username':name,'password':'test-password'}).status_code==201
    assert client.post('/api/login',json={'username':name,'password':'test-password'}).status_code==200

def test_full_flow_and_isolation():
    with TestClient(m.app) as a, TestClient(m.app) as b:
        assert a.post('/api/essays',json={'topic':'测试题目'}).status_code==401
        login(a,'alice');login(b,'bob')
        assert a.post('/api/login',json={'username':'alice','password':'incorrect'}).status_code==401
        assert a.post('/api/register',json={'username':'ALICE','password':'test-password'}).status_code==409
        r=a.post('/api/essays',json={'topic':'工具与独立思考','words':900});assert r.status_code==201,r.text
        value=r.json();identifier=value['id']; assert value['mode']=='demo' and value['count']>800
        assert b.get('/api/essays').json()==[]
        for path,method in [('',b.get),('/favorite',b.patch),('/export',b.get),('',b.delete)]:
            assert method('/api/essays/'+identifier+path).status_code==404
        assert a.patch('/api/essays/'+identifier+'/favorite').json()['favorite']
        assert len(a.get('/api/essays?favorite=true').json())==1
        assert a.get('/api/essays?q=不存在').json()==[]
        assert a.get('/api/essays/'+identifier+'/export').content[:2]==b'PK'
        assert a.post('/api/essays',json={'topic':'短'}).status_code==422
        assert a.post('/api/logout',headers={'Origin':'https://evil.example'}).status_code==403
        assert a.delete('/api/essays/'+identifier).status_code==200
        assert a.get('/api/essays').json()==[]
        a.post('/api/logout');assert a.get('/api/me').status_code==401

def test_live_pipeline_with_mock(monkeypatch):
    monkeypatch.setenv('OPENAI_API_MODE','responses')
    from types import SimpleNamespace
    calls=[]
    class FakeResponses:
        def parse(self,**kw):
            calls.append(kw)
            return SimpleNamespace(output_parsed=m.Composition(title='测试标题',essay='这是正文。'*180,analysis='审题结论',outline=['提纲'],review=['建议']))
    monkeypatch.setattr(m,'DEMO',False)
    monkeypatch.setenv('OPENAI_API_KEY','fake-only')
    monkeypatch.setattr(m,'OpenAI',lambda **kw:SimpleNamespace(responses=FakeResponses()))
    result,mode=m.generate(m.Topic(topic='技术与人的主体性'))
    assert mode=='live' and len(calls)==2
    assert calls[0]['text_format'] is m.Composition
    assert '审校' in calls[1]['input'][-1]['content']

def test_chat_pipeline_and_invalid_output(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    import pytest
    calls=[]
    payload=m.Composition(title='国内接口测试',essay='正文内容。'*180,analysis='立意',outline=['提纲'],review=['审校'])
    def create(**kw):
        calls.append(kw)
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',message=SimpleNamespace(content=payload.model_dump_json()))])
    client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(m,'DEMO',False)
    monkeypatch.setenv('OPENAI_API_KEY','fake-only')
    monkeypatch.setenv('OPENAI_API_MODE','chat')
    monkeypatch.setenv('OPENAI_MODEL','Qwen/Qwen2.5-7B-Instruct')
    monkeypatch.setattr(m,'OpenAI',lambda **kw:client)
    result,mode=m.generate(m.Topic(topic='工具与独立思考'))
    assert mode=='live' and len(calls)==2
    assert calls[0]['response_format']=={'type':'json_object'}
    assert calls[0]['model']=='Qwen/Qwen2.5-7B-Instruct'
    assert 'schema' in calls[0]['messages'][0]['content']
    client.chat.completions.create=lambda **kw:SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',message=SimpleNamespace(content='{}'))])
    with pytest.raises(HTTPException) as err:
        m.model_completion(client,[{'role':'system','content':'test'}])
    assert err.value.status_code==502
    client.chat.completions.create=lambda **kw:SimpleNamespace(choices=[SimpleNamespace(finish_reason='length',message=SimpleNamespace(content=payload.model_dump_json()))])
    with pytest.raises(HTTPException):
        m.model_completion(client,[{'role':'system','content':'test'}])

def test_missing_key_and_lease_recovery(monkeypatch):
    with TestClient(m.app) as a:
        login(a,'charlie')
        monkeypatch.setattr(m,'DEMO',False);monkeypatch.delenv('OPENAI_API_KEY',raising=False)
        assert a.post('/api/essays',json={'topic':'独立思考的价值'}).status_code==503
        monkeypatch.setattr(m,'DEMO',True)
        assert a.post('/api/essays',json={'topic':'独立思考的价值'}).status_code==201
