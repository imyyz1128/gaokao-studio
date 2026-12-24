import os, json, secrets, hashlib, hmac, re, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from io import BytesIO
from typing import Literal
from contextlib import asynccontextmanager
import jwt
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends, Response, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from openai import OpenAI, OpenAIError
from .prompts import SYSTEM_PROMPT, STYLE_EXAMPLES, PROMPT_VERSION

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env')
DEMO = os.getenv('DEMO_MODE', 'false').lower() == 'true'
SECRET = os.getenv('JWT_SECRET')
if not SECRET or len(SECRET) < 32:
    if os.getenv('VERCEL') or not DEMO:
        raise RuntimeError('Set JWT_SECRET to at least 32 random characters')
    SECRET = secrets.token_hex(32)
URL = os.getenv('DATABASE_URL', 'sqlite:///./studio.db')
if os.getenv('VERCEL') and URL.startswith('sqlite'):
    raise RuntimeError('Vercel requires persistent PostgreSQL DATABASE_URL')
if URL.startswith(('postgres://', 'postgresql://')):
    URL = 'postgresql+psycopg://' + URL.split('://', 1)[1]
engine = create_engine(URL, **({'connect_args': {'check_same_thread': False}} if URL.startswith('sqlite') else {'poolclass': NullPool, 'connect_args': {'prepare_threshold': None}}))

def init_db():
    with engine.begin() as c:
        c.execute(text('CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL)'))
        c.execute(text('CREATE TABLE IF NOT EXISTS essays (id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), topic TEXT NOT NULL, payload TEXT NOT NULL, favorite INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL)'))
        c.execute(text('CREATE INDEX IF NOT EXISTS essays_owner ON essays(owner)'))
        c.execute(text('CREATE TABLE IF NOT EXISTS generation_slots (owner TEXT PRIMARY KEY REFERENCES users(id), until_at TEXT NOT NULL)'))

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(title='文衡 高考作文工作台', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=ROOT/'static'), name='static')

class Credentials(BaseModel):
    username: str = Field(pattern=r'^[A-Za-z0-9_]{3,24}$')
    password: str = Field(min_length=8, max_length=128)

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000).hex()

def current_user(request: Request):
    try:
        value = jwt.decode(request.cookies.get('session', ''), SECRET, algorithms=['HS256'])
        with engine.connect() as c:
            row = c.execute(text('SELECT id, username FROM users WHERE id=:id'), {'id': value['sub']}).mappings().first()
        if not row: raise ValueError()
        return dict(row)
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, '请先登录')

@app.middleware('http')
async def headers(request, call_next):
    if request.method in ('POST','PATCH','DELETE') and request.headers.get('origin'):
        if request.headers['origin'] != str(request.base_url).rstrip('/'):
            return Response('Origin rejected', status_code=403)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'"
    if request.url.path.startswith('/api'): response.headers['Cache-Control'] = 'no-store'
    return response

@app.get('/')
def home(): return FileResponse(ROOT/'static/index.html')

@app.get('/api/health')
def health(): return {'status':'ok', 'mode': 'demo' if DEMO else 'live', 'prompt_version':PROMPT_VERSION}

@app.post('/api/register', status_code=201)
def register(body: Credentials):
    from sqlalchemy.exc import IntegrityError
    try:
        with engine.begin() as c:
            c.execute(text('INSERT INTO users VALUES (:id,:username,:password)'), {'id':str(uuid.uuid4()), 'username':body.username.lower(),'password':password_hash(body.password)})
    except IntegrityError: raise HTTPException(409, '用户名已存在')
    return {'message':'注册成功，请登录'}

@app.post('/api/login')
def login(body: Credentials, response: Response):
    with engine.connect() as c:
        row = c.execute(text('SELECT * FROM users WHERE username=:u'), {'u':body.username.lower()}).mappings().first()
    stored = row['password'] if row else password_hash('dummy-password')
    if not hmac.compare_digest(stored, password_hash(body.password, stored.split(':')[0])) or not row:
        raise HTTPException(401, '用户名或密码错误')
    token = jwt.encode({'sub':row['id'],'exp':datetime.now(timezone.utc)+timedelta(hours=12)}, SECRET, algorithm='HS256')
    response.set_cookie('session', token, httponly=True, secure=bool(os.getenv('VERCEL')), samesite='strict', max_age=43200)
    return {'username':row['username']}

@app.post('/api/logout')
def logout(response: Response):
    response.delete_cookie('session'); return {'ok':True}

@app.get('/api/me')
def me(user=Depends(current_user)): return user

class Topic(BaseModel):
    topic: str = Field(min_length=4, max_length=6000)
    genre: Literal['议论文','记叙文','演讲稿','书信'] = '议论文'
    words: int = Field(default=900, ge=800, le=1500)
    emphasis: str = Field(default='', max_length=500)

class Composition(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    essay: str = Field(min_length=100, max_length=6000)
    analysis: str
    outline: list[str]
    review: list[str]

def char_count(essay): return len(re.sub(r'\s', '', essay))

def model_completion(client, messages):
    model = os.getenv('OPENAI_MODEL', 'Qwen/Qwen2.5-7B-Instruct')
    protocol = os.getenv('OPENAI_API_MODE', 'chat')
    if protocol == 'responses':
        response = client.responses.parse(model=model, input=messages, text_format=Composition, max_output_tokens=6500)
        if not response.output_parsed:
            raise HTTPException(502, '模型没有返回完整结果，请修改题目重试')
        return response.output_parsed
    if protocol != 'chat':
        raise HTTPException(503, 'OPENAI_API_MODE 只能为 chat 或 responses')
    schema = json.dumps(Composition.model_json_schema(), ensure_ascii=False)
    request_messages = [dict(item) for item in messages]
    request_messages[0]['content'] += '\n只输出一个 JSON 对象，不要 Markdown 代码围栏。必须符合以下 schema：\n' + schema
    response = client.chat.completions.create(
        model=model, messages=request_messages, max_tokens=4096,
        response_format={'type': 'json_object'},
    )
    if not response.choices or response.choices[0].finish_reason != 'stop':
        raise HTTPException(502, '模型输出被截断或未正常完成，请稍后重试')
    content = response.choices[0].message.content
    if not content:
        raise HTTPException(502, '模型返回空内容，请稍后重试')
    try:
        return Composition.model_validate_json(content)
    except ValidationError:
        raise HTTPException(502, '模型返回的 JSON 不符合作文结构，请重试')

def generate(body):
    if DEMO:
        result = json.loads((ROOT/'data/demo.json').read_text(encoding='utf-8'))
        result['analysis'] = '离线演示：以下为固定的“工具与独立思考”示例，不是对输入题目的生成结果。配置 API Key 并关闭 DEMO_MODE 后可按题写作。'
        return result, 'demo'
    if not os.getenv('OPENAI_API_KEY'): raise HTTPException(503, '尚未配置 OPENAI_API_KEY')
    try:
        client = OpenAI(timeout=95, max_retries=0, base_url=os.getenv('OPENAI_BASE_URL') or 'https://api.siliconflow.cn/v1')
        messages = [{'role':'system','content':SYSTEM_PROMPT+'\n'+STYLE_EXAMPLES}, {'role':'user','content':json.dumps(body.model_dump(),ensure_ascii=False)}]
        draft = model_completion(client, messages)
        messages += [{'role':'assistant','content':draft.model_dump_json()}, {'role':'user','content':f'请审校并修订上面的初稿，修复偏题和事实问题，输出完整最终版本。初稿正文字符数为{char_count(draft.essay)}，目标为{body.words}，允许范围{int(body.words*.9)}至{int(body.words*1.15)}。review写明具体改进与局限。'}]
        final = model_completion(client, messages)
        return final.model_dump(), 'live'
    except OpenAIError: raise HTTPException(502,'模型服务请求失败，请检查配置、额度或稍后重试')

@app.post('/api/essays', status_code=201)
def create_essay(body: Topic, user=Depends(current_user)):
    # Database lease works across serverless instances; expiry recovers crashed calls.
    now = datetime.now(timezone.utc)
    with engine.begin() as c:
        c.execute(text('INSERT INTO generation_slots(owner,until_at) VALUES (:o,:t) ON CONFLICT(owner) DO NOTHING'),{'o':user['id'],'t':now.isoformat()})
        claimed = c.execute(text('UPDATE generation_slots SET until_at=:t WHERE owner=:o AND until_at<=:n'),{'t':(now+timedelta(minutes=5)).isoformat(),'o':user['id'],'n':now.isoformat()})
        if claimed.rowcount != 1: raise HTTPException(429,'已有生成请求，请稍后再试')
    try:
        payload, mode = generate(body)
        payload.update(mode=mode, count=char_count(payload['essay']), prompt_version=PROMPT_VERSION)
        payload['length_ok'] = body.words*.9 <= payload['count'] <= body.words*1.15
        identifier = str(uuid.uuid4())
        with engine.begin() as c:
            c.execute(text('INSERT INTO essays(id,owner,topic,payload,created) VALUES (:id,:owner,:topic,:payload,:created)'),{'id':identifier,'owner':user['id'],'topic':body.topic,'payload':json.dumps(payload,ensure_ascii=False),'created':now.isoformat()})
        return {'id':identifier, 'topic':body.topic, 'favorite':False, **payload}
    finally:
        with engine.begin() as c: c.execute(text('UPDATE generation_slots SET until_at=:t WHERE owner=:o'),{'t':datetime.now(timezone.utc).isoformat(),'o':user['id']})

def owned(identifier,user):
    with engine.connect() as c:
        row=c.execute(text('SELECT * FROM essays WHERE id=:id AND owner=:o'),{'id':identifier,'o':user['id']}).mappings().first()
    if not row: raise HTTPException(404,'作文不存在')
    return dict(row)

@app.get('/api/essays')
def history(q: str='', favorite: bool=False, user=Depends(current_user)):
    with engine.connect() as c:
        rows = c.execute(text('SELECT * FROM essays WHERE owner=:o ORDER BY created DESC LIMIT 200'),{'o':user['id']}).mappings().all()
    return [{'id':r['id'],'topic':r['topic'],'favorite':bool(r['favorite']),'created':r['created'],**json.loads(r['payload'])} for r in rows if q.lower() in (r['topic']+r['payload']).lower() and (not favorite or r['favorite'])]

@app.get('/api/essays/{identifier}')
def detail(identifier:str,user=Depends(current_user)):
    row=owned(identifier,user); return {'id':row['id'],'topic':row['topic'],'favorite':bool(row['favorite']),**json.loads(row['payload'])}

@app.patch('/api/essays/{identifier}/favorite')
def favorite(identifier:str,user=Depends(current_user)):
    owned(identifier,user)
    with engine.begin() as c: c.execute(text('UPDATE essays SET favorite=1-favorite WHERE id=:id AND owner=:o'),{'id':identifier,'o':user['id']})
    return detail(identifier,user)

@app.delete('/api/essays/{identifier}')
def delete(identifier:str,user=Depends(current_user)):
    owned(identifier,user)
    with engine.begin() as c: c.execute(text('DELETE FROM essays WHERE id=:id AND owner=:o'),{'id':identifier,'o':user['id']})
    return {'ok':True}

@app.get('/api/essays/{identifier}/export')
def export(identifier:str,user=Depends(current_user)):
    from docx import Document
    row=owned(identifier,user); payload=json.loads(row['payload'])
    d=Document(); d.add_heading(payload['title'],0)
    if payload['mode']=='demo': d.add_paragraph('离线演示固定示例')
    for para in payload['essay'].split('\n'): d.add_paragraph(para)
    d.add_heading('审题与评析',1); d.add_paragraph(payload['analysis'])
    for item in payload['review']: d.add_paragraph(item)
    out=BytesIO();d.save(out)
    return Response(out.getvalue(),media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',headers={'Content-Disposition':'attachment; filename="essay.docx"'})
