import os, hmac, hashlib, secrets, json, asyncio, logging, re
from pathlib import Path
import httpx
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Header, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, Float, Boolean, ForeignKey, Text, DateTime, or_, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session, relationship

# Read local configuration without overriding environment variables.
_env_file=Path(__file__).with_name('.env')
if _env_file.exists():
 for _line in _env_file.read_text(encoding='utf-8').splitlines():
  _line=_line.strip()
  if _line and not _line.startswith('#') and '=' in _line:
   _key,_value=_line.split('=',1); os.environ.setdefault(_key.strip(),_value.strip().strip(chr(34)).strip(chr(39)))
WA_TOKEN=os.getenv('WHATSAPP_ACCESS_TOKEN','')
WA_PHONE_ID=os.getenv('WHATSAPP_PHONE_NUMBER_ID','')
WA_VERSION=os.getenv('WHATSAPP_GRAPH_VERSION','')
WA_TEMPLATE=os.getenv('WHATSAPP_TEMPLATE_NAME','')
WA_LANGUAGE=os.getenv('WHATSAPP_TEMPLATE_LANGUAGE','en')
WA_RECIPIENT='917798788806'
def whatsapp_configured(): return bool(WA_TOKEN and WA_PHONE_ID.isdigit() and re.fullmatch(r'v\d+\.\d+',WA_VERSION) and WA_TEMPLATE)
PRODUCTION=os.getenv('APP_ENV','development').lower()=='production' or bool(os.getenv('VERCEL'))
DB_URL=os.getenv('DATABASE_URL','sqlite:///./eravatti.db'); SECRET=os.getenv('SECRET_KEY','local-dev-change-this-secret')
if DB_URL.startswith('postgres://'): DB_URL='postgresql+psycopg://'+DB_URL[len('postgres://'):]
elif DB_URL.startswith('postgresql://'): DB_URL='postgresql+psycopg://'+DB_URL[len('postgresql://'):]
if PRODUCTION:
 if len(SECRET)<32 or SECRET=='local-dev-change-this-secret': raise RuntimeError('Set a unique SECRET_KEY of at least 32 characters for production')
 if not os.getenv('DATABASE_URL'): raise RuntimeError('Set a persistent DATABASE_URL for production')
PRODUCT_IMAGES={
 'Aloe Vera Handmade Soap':'https://images.pexels.com/photos/7500234/pexels-photo-7500234.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Turmeric Handmade Soap':'https://images.pexels.com/photos/5775023/pexels-photo-5775023.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Rose Handmade Soap':'https://images.pexels.com/photos/6958981/pexels-photo-6958981.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Neem Handmade Soap':'https://images.pexels.com/photos/8014392/pexels-photo-8014392.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Charcoal Handmade Soap':'https://images.pexels.com/photos/14541080/pexels-photo-14541080.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Sandalwood Handmade Soap':'https://images.pexels.com/photos/9475426/pexels-photo-9475426.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Honey Handmade Soap':'https://images.pexels.com/photos/32565176/pexels-photo-32565176.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Lavender Handmade Soap':'https://images.pexels.com/photos/31517860/pexels-photo-31517860.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Coffee Handmade Soap':'https://images.pexels.com/photos/7500411/pexels-photo-7500411.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Milk Handmade Soap':'https://images.pexels.com/photos/14798487/pexels-photo-14798487.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Papaya Handmade Soap':'https://images.pexels.com/photos/15470397/pexels-photo-15470397.jpeg?auto=compress&cs=tinysrgb&w=900',
 'Coconut Handmade Soap':'https://images.pexels.com/photos/16556478/pexels-photo-16556478.jpeg?auto=compress&cs=tinysrgb&w=900',
}
LEGACY_PRODUCT_IMAGE='https://images.unsplash.com/photo-1600857544200-b2f666a9a2ec?auto=format&fit=crop&w=900&q=85'

engine=create_engine(DB_URL,connect_args={'check_same_thread':False} if DB_URL.startswith('sqlite') else {})
SessionLocal=sessionmaker(bind=engine,autoflush=False)
class Base(DeclarativeBase): pass
class User(Base):
 __tablename__='users'; id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(120)); email:Mapped[str]=mapped_column(String(200),unique=True,index=True); phone:Mapped[str]=mapped_column(String(20),default=''); pw:Mapped[str]=mapped_column(String(300)); role:Mapped[str]=mapped_column(String(20),default='customer')
class Product(Base):
 __tablename__='products'; id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(150)); category:Mapped[str]=mapped_column(String(80)); price:Mapped[float]=mapped_column(Float); description:Mapped[str]=mapped_column(Text); ingredients:Mapped[str]=mapped_column(Text); weight:Mapped[int]=mapped_column(Integer,default=100); stock:Mapped[int]=mapped_column(Integer,default=20); image:Mapped[str]=mapped_column(String(500)); rating:Mapped[float]=mapped_column(Float,default=4.8); active:Mapped[bool]=mapped_column(Boolean,default=True)
class Wish(Base):
 __tablename__='wishlist'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id')); product_id:Mapped[int]=mapped_column(ForeignKey('products.id'))
class Cart(Base):
 __tablename__='cart_items'; id:Mapped[int]=mapped_column(primary_key=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id')); product_id:Mapped[int]=mapped_column(ForeignKey('products.id')); qty:Mapped[int]=mapped_column(Integer,default=1)
class Order(Base):
 __tablename__='orders'; id:Mapped[int]=mapped_column(primary_key=True); code:Mapped[str]=mapped_column(String(30),unique=True); user_id:Mapped[int]=mapped_column(ForeignKey('users.id')); name:Mapped[str]=mapped_column(String(120)); email:Mapped[str]=mapped_column(String(200)); phone:Mapped[str]=mapped_column(String(20)); address:Mapped[str]=mapped_column(Text); house:Mapped[str]=mapped_column(String(160),default=''); street:Mapped[str]=mapped_column(String(200),default=''); city:Mapped[str]=mapped_column(String(120),default=''); state:Mapped[str]=mapped_column(String(120),default=''); pin:Mapped[str]=mapped_column(String(6),default=''); district:Mapped[str]=mapped_column(String(120),default=''); landmark:Mapped[str]=mapped_column(String(200),default=''); tracking_token:Mapped[Optional[str]]=mapped_column(String(100),unique=True,index=True,nullable=True); idempotency_key:Mapped[Optional[str]]=mapped_column(String(100),unique=True,nullable=True); subtotal:Mapped[float]=mapped_column(Float); delivery:Mapped[float]=mapped_column(Float); total:Mapped[float]=mapped_column(Float); status:Mapped[str]=mapped_column(String(30),default='Pending'); payment:Mapped[str]=mapped_column(String(30),default='Cash on Delivery'); admin_seen:Mapped[bool]=mapped_column(Boolean,default=False); created:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))
class Item(Base):
 __tablename__='order_items'; id:Mapped[int]=mapped_column(primary_key=True); order_id:Mapped[int]=mapped_column(ForeignKey('orders.id')); product_id:Mapped[int]=mapped_column(Integer); title:Mapped[str]=mapped_column(String(150)); price:Mapped[float]=mapped_column(Float); qty:Mapped[int]=mapped_column(Integer); image:Mapped[str]=mapped_column(String(500))
class Notification(Base):
 __tablename__='notifications'; id:Mapped[int]=mapped_column(primary_key=True); order_id:Mapped[int]=mapped_column(ForeignKey('orders.id'),unique=True,index=True); is_read:Mapped[bool]=mapped_column(Boolean,default=False); created:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))
class WhatsAppJob(Base):
 __tablename__='whatsapp_jobs'; id:Mapped[int]=mapped_column(primary_key=True); order_id:Mapped[int]=mapped_column(ForeignKey('orders.id'),unique=True,index=True); status:Mapped[str]=mapped_column(String(30),default='pending'); attempts:Mapped[int]=mapped_column(Integer,default=0); next_attempt:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc).replace(tzinfo=None)); provider_id:Mapped[str]=mapped_column(String(200),default=''); last_error:Mapped[str]=mapped_column(String(200),default='')
class NewsletterSubscriber(Base):
 __tablename__='newsletter_subscribers'; id:Mapped[int]=mapped_column(primary_key=True); email:Mapped[str]=mapped_column(String(200),unique=True,index=True); created:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))
class ContactMessage(Base):
 __tablename__='contact_messages'; id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(120)); email:Mapped[str]=mapped_column(String(200)); phone:Mapped[str]=mapped_column(String(20),default=''); message:Mapped[str]=mapped_column(Text); created:Mapped[datetime]=mapped_column(DateTime,default=lambda:datetime.now(timezone.utc))
def queue_whatsapp(s,order_id):
 job=WhatsAppJob(order_id=order_id,status='pending' if whatsapp_configured() else 'unconfigured')
 s.add(job)
 return job

def whatsapp_parameters(o,s):
 items=s.query(Item).filter_by(order_id=o.id).all()
 products='; '.join(f'{i.title} x {i.qty} (INR {i.price:g} each)' for i in items)
 values=[o.code,o.name,o.phone,o.address,products,f'INR {o.subtotal:g}',f'INR {o.delivery:g}',f'INR {o.total:g}']
 return [re.sub(r'\s+',' ',str(v)).strip()[:500] or '-' for v in values]

async def whatsapp_worker():
 while True:
  try:
   if whatsapp_configured():
    with SessionLocal() as s:
     now=datetime.now(timezone.utc).replace(tzinfo=None)
     job=s.query(WhatsAppJob).filter(WhatsAppJob.status=='pending',WhatsAppJob.next_attempt<=now).order_by(WhatsAppJob.id).first()
     if job:
      order=s.get(Order,job.order_id)
      if not order: job.status='failed'; job.last_error='Order missing'; s.commit(); continue
      body={'messaging_product':'whatsapp','to':WA_RECIPIENT,'type':'template','template':{'name':WA_TEMPLATE,'language':{'code':WA_LANGUAGE},'components':[{'type':'body','parameters':[{'type':'text','text':v} for v in whatsapp_parameters(order,s)]}]}}
      job.attempts+=1
      # Commit the attempt before the network call. Run one API worker for SQLite.
      job.next_attempt=now+timedelta(minutes=2); s.commit()
      try:
       async with httpx.AsyncClient(timeout=20) as client:
        response=await client.post(f'https://graph.facebook.com/{WA_VERSION}/{WA_PHONE_ID}/messages',headers={'Authorization':'Bearer '+WA_TOKEN},json=body)
       data=response.json()
       if response.is_success and data.get('messages'):
        job.status='submitted'; job.provider_id=str(data['messages'][0].get('id','')); job.last_error=''
       else:
        error=data.get('error',{}); job.last_error='Meta error '+str(error.get('code',response.status_code))
        if 400<=response.status_code<500 and response.status_code!=429: job.status='failed'
        else: job.next_attempt=now+timedelta(seconds=min(3600,30*2**min(job.attempts,7)))
      except (httpx.HTTPError,ValueError):
       job.last_error='Network or response error'; job.next_attempt=now+timedelta(seconds=min(3600,30*2**min(job.attempts,7)))
      s.commit()
      continue
  except Exception:
   logging.getLogger(__name__).exception('WhatsApp worker failed')
  await asyncio.sleep(5)

def db():
 s=SessionLocal()
 try: yield s
 finally: s.close()
def pw_hash(p):
 salt=secrets.token_hex(16); return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),240000).hex()
def pw_ok(p,x):
 try: salt,d=x.split(':'); return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),240000).hex(),d)
 except: return False
def token(u):
 import base64
 raw=json.dumps({'id':u.id,'exp':int((datetime.now(timezone.utc)+timedelta(days=7)).timestamp())}).encode(); a=base64.urlsafe_b64encode(raw).decode().rstrip('='); sig=hmac.new(SECRET.encode(),a.encode(),hashlib.sha256).hexdigest(); return a+'.'+sig
def token_data(raw):
 import base64
 try:
  a,sig=raw.replace('Bearer ','').split('.'); expected=hmac.new(SECRET.encode(),a.encode(),hashlib.sha256).hexdigest()
  if not hmac.compare_digest(sig,expected): return None
  data=json.loads(base64.urlsafe_b64decode(a+'='*(-len(a)%4)))
  return data if data.get('exp',0)>datetime.now(timezone.utc).timestamp() else None
 except: return None
def current(authorization:Optional[str]=Header(None),s:Session=Depends(db)):
 data=token_data(authorization or '')
 if not data: raise HTTPException(401,'Please sign in')
 u=s.get(User,data.get('id'))
 if not u: raise HTTPException(401,'Please sign in')
 return u
def admin(u:User=Depends(current)):
 if u.role!='admin': raise HTTPException(403,'Admin access required')
 return u
class AdminSocketManager:
 def __init__(self): self.active=set()
 async def connect(self,ws:WebSocket): self.active.add(ws)
 def disconnect(self,ws:WebSocket): self.active.discard(ws)
 async def broadcast(self,event):
  stale=[]
  for ws in list(self.active):
   try: await ws.send_json(event)
   except Exception: stale.append(ws)
  for ws in stale: self.disconnect(ws)
manager=AdminSocketManager()
app=FastAPI(title='Eravatti Handmade Soap API',version='1.0')
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5500','http://127.0.0.1:5500','http://localhost:5173'],allow_credentials=True,allow_methods=['*'],allow_headers=['*'])
@app.websocket('/ws/admin')
async def admin_socket(ws:WebSocket):
 await ws.accept()
 try:
  auth=await asyncio.wait_for(ws.receive_json(),timeout=5)
  data=token_data(auth.get('token','')) if auth.get('type')=='auth' else None
  with SessionLocal() as s:
   u=s.get(User,data.get('id')) if data else None
   if not u or u.role!='admin': await ws.close(code=1008); return
  await manager.connect(ws)
  await ws.send_json({'type':'connected'})
  while True:
   message=await ws.receive_text()
   if message=='ping': await ws.send_json({'type':'pong'})
 except (WebSocketDisconnect,asyncio.TimeoutError): pass
 finally: manager.disconnect(ws)
class AuthIn(BaseModel): name:str=''; email:EmailStr; password:str=Field(min_length=8); phone:str=''
class CartIn(BaseModel): product_id:int; quantity:int=Field(default=1,ge=1)
class Checkout(BaseModel): name:str=Field(min_length=2); phone:str=Field(pattern=r'^\d{10}$'); email:EmailStr; house:str; street:str; city:str; state:str; pin:str=Field(pattern=r'^\d{6}$'); landmark:str=''
class GuestLine(BaseModel): product_id:int; quantity:int=Field(ge=1,le=100)
class GuestCheckout(BaseModel): name:str=Field(min_length=2,max_length=120); phone:str=Field(pattern=r'^\d{10}$'); email:Optional[EmailStr]=None; house:str=Field(min_length=1,max_length=160); street:str=Field(min_length=1,max_length=200); landmark:str=''; city:str=Field(min_length=1,max_length=120); district:str=Field(min_length=1,max_length=120); state:str=Field(min_length=1,max_length=120); pin:str=Field(pattern=r'^\d{6}$'); items:list[GuestLine]=Field(min_length=1); request_key:str=Field(min_length=20,max_length=100)
class ProductIn(BaseModel): name:str; category:str; price:float=Field(gt=0); description:str; ingredients:str=''; weight:int=Field(default=100,gt=0); stock:int=Field(default=0,ge=0); image:str
class ContactIn(BaseModel): name:str=Field(min_length=2,max_length=120); email:EmailStr; phone:str=Field(default='',max_length=20); message:str=Field(min_length=10,max_length=3000)
@app.on_event('startup')
def startup():
 Base.metadata.create_all(engine)
 if engine.dialect.name=='sqlite':
  cols={c['name'] for c in inspect(engine).get_columns('orders')}
  migrations={'house':"VARCHAR(160) NOT NULL DEFAULT ''",'street':"VARCHAR(200) NOT NULL DEFAULT ''",'city':"VARCHAR(120) NOT NULL DEFAULT ''",'state':"VARCHAR(120) NOT NULL DEFAULT ''",'pin':"VARCHAR(6) NOT NULL DEFAULT ''",'district':"VARCHAR(120) NOT NULL DEFAULT ''",'tracking_token':'VARCHAR(100)','idempotency_key':'VARCHAR(100)','landmark':"VARCHAR(200) NOT NULL DEFAULT ''",'admin_seen':'BOOLEAN NOT NULL DEFAULT 0'}
  with engine.begin() as conn:
   for col,typ in migrations.items():
    if col not in cols: conn.execute(text(f'ALTER TABLE orders ADD COLUMN {col} {typ}'))
   conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS ix_orders_tracking_token ON orders (tracking_token)'))
   conn.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS ix_orders_idempotency_key ON orders (idempotency_key)'))
 with SessionLocal() as s:
  if not s.query(Product).count():
   names=[('Aloe Vera','Aloe'),('Turmeric','Turmeric'),('Rose','Rose'),('Neem','Neem'),('Charcoal','Charcoal'),('Sandalwood','Sandalwood'),('Honey','Honey'),('Lavender','Lavender'),('Coffee','Coffee'),('Milk','Milk'),('Papaya','Papaya'),('Coconut','Coconut')]
   for i,(n,cat) in enumerate(names): s.add(Product(name=n+' Handmade Soap',category=cat,price=[149,139,159,129,169,179,159,169,149,139,149,139][i],description=f'Small-batch {n.lower()} soap, thoughtfully made for a gentle everyday ritual.',ingredients=f'{n}, coconut oil, shea butter, olive oil, lye',weight=100,stock=24,image=PRODUCT_IMAGES.get(n+' Handmade Soap',LEGACY_PRODUCT_IMAGE),rating=4.7+(i%3)*.1))
  for p in s.query(Product).all():
   if p.image==LEGACY_PRODUCT_IMAGE: p.image=PRODUCT_IMAGES.get(p.name,p.image)
  if PRODUCTION:
   admins=s.query(User).filter_by(role='admin').all()
   if any(pw_ok('SoapAdmin123!',u.pw) for u in admins): raise RuntimeError('Remove the development admin password before production startup')
   if not admins:
    email=os.getenv('ADMIN_EMAIL',''); password=os.getenv('ADMIN_PASSWORD','')
    if not email or len(password)<16 or password=='SoapAdmin123!': raise RuntimeError('Set ADMIN_EMAIL and a unique ADMIN_PASSWORD of at least 16 characters for initial setup')
    s.add(User(name='Eravatti Admin',email=email,pw=pw_hash(password),role='admin'))
  elif not s.query(User).filter_by(email='admin@eravatti.in').first(): s.add(User(name='Eravatti Admin',email='admin@eravatti.in',pw=pw_hash('SoapAdmin123!'),role='admin'))
  s.commit()
@app.get('/api/health')
def health(): return {'ok':True}
class NewsletterIn(BaseModel): email:EmailStr
@app.post('/api/newsletter')
def subscribe(x:NewsletterIn,s:Session=Depends(db)):
 email=str(x.email).lower()
 if not s.query(NewsletterSubscriber).filter_by(email=email).first():
  from sqlalchemy.exc import IntegrityError
  s.add(NewsletterSubscriber(email=email))
  try: s.commit()
  except IntegrityError: s.rollback()
 return {'message':'You are subscribed to the newsletter.'}
@app.post('/api/contact')
def send_contact(x:ContactIn,s:Session=Depends(db)):
 item=ContactMessage(name=x.name.strip(),email=x.email,phone=x.phone.strip(),message=x.message.strip()); s.add(item); s.commit(); return {'ok':True,'message':'Your message has been saved. The Eravatti team can follow up using the contact details shown on this page.'}
@app.post('/api/auth/register')
def register(x:AuthIn,s:Session=Depends(db)):
 if len(x.phone) and not (x.phone.isdigit() and len(x.phone)==10): raise HTTPException(422,'Phone must be 10 digits')
 if s.query(User).filter_by(email=x.email).first(): raise HTTPException(409,'Email already registered')
 u=User(name=x.name.strip(),email=x.email,phone=x.phone,pw=pw_hash(x.password)); s.add(u); s.commit(); s.refresh(u); return {'token':token(u),'user':{'id':u.id,'name':u.name,'email':u.email,'role':u.role}}
@app.post('/api/auth/login')
def login(x:AuthIn,s:Session=Depends(db)):
 u=s.query(User).filter_by(email=x.email).first()
 if not u or not pw_ok(x.password,u.pw): raise HTTPException(401,'Email or password is incorrect')
 return {'token':token(u),'user':{'id':u.id,'name':u.name,'email':u.email,'role':u.role}}
@app.post('/api/admin/login')
def admin_login(x:AuthIn,s:Session=Depends(db)):
 u=s.query(User).filter_by(email=x.email).first()
 if not u or u.role!='admin' or not pw_ok(x.password,u.pw): raise HTTPException(401,'Invalid admin credentials')
 return {'token':token(u),'user':{'id':u.id,'name':u.name,'email':u.email,'role':u.role}}
@app.get('/api/auth/me')
def me(u:User=Depends(current)): return {'id':u.id,'name':u.name,'email':u.email,'role':u.role}
@app.get('/api/products')
def products(s:Session=Depends(db)): return [pdict(p) for p in s.query(Product).filter_by(active=True).all()]
def pdict(p): return {'id':p.id,'name':p.name,'category':p.category,'price':p.price,'description':p.description,'ingredients':p.ingredients,'weight':p.weight,'stock':p.stock,'image':p.image,'rating':p.rating}
@app.get('/api/products/{pid}')
def product(pid:int,s:Session=Depends(db)):
 p=s.get(Product,pid)
 if not p or not p.active: raise HTTPException(404,'Product not found')
 return pdict(p)
@app.get('/api/wishlist')
def wishlist(u:User=Depends(current),s:Session=Depends(db)): return [pdict(s.get(Product,w.product_id)) for w in s.query(Wish).filter_by(user_id=u.id).all() if s.get(Product,w.product_id)]
@app.post('/api/wishlist/{pid}')
def wish(pid:int,u:User=Depends(current),s:Session=Depends(db)):
 if not s.get(Product,pid): raise HTTPException(404,'Product not found')
 w=s.query(Wish).filter_by(user_id=u.id,product_id=pid).first()
 if w: s.delete(w)
 else: s.add(Wish(user_id=u.id,product_id=pid))
 s.commit(); return {'liked':not bool(w)}
@app.get('/api/cart')
def cart(u:User=Depends(current),s:Session=Depends(db)):
 rows=[]
 for c in s.query(Cart).filter_by(user_id=u.id).all():
  p=s.get(Product,c.product_id)
  if p: rows.append({**pdict(p),'quantity':c.qty})
 sub=sum(x['price']*x['quantity'] for x in rows); ship=0 if sub>=799 or sub==0 else 60
 return {'items':rows,'subtotal':sub,'delivery':ship,'total':sub+ship}
@app.post('/api/cart')
def add_cart(x:CartIn,u:User=Depends(current),s:Session=Depends(db)):
 p=s.get(Product,x.product_id)
 if not p or not p.active: raise HTTPException(404,'Product not found')
 c=s.query(Cart).filter_by(user_id=u.id,product_id=p.id).first(); qty=(c.qty if c else 0)+x.quantity
 if qty>p.stock: raise HTTPException(400,'Quantity exceeds available stock')
 if c: c.qty=qty
 else: s.add(Cart(user_id=u.id,product_id=p.id,qty=qty))
 s.commit(); return {'ok':True}
@app.patch('/api/cart/{pid}')
def update_cart(pid:int,x:CartIn,u:User=Depends(current),s:Session=Depends(db)):
 c=s.query(Cart).filter_by(user_id=u.id,product_id=pid).first(); p=s.get(Product,pid)
 if not c or not p: raise HTTPException(404,'Cart item not found')
 if x.quantity>p.stock: raise HTTPException(400,'Quantity exceeds available stock')
 c.qty=x.quantity; s.commit(); return {'ok':True}
@app.delete('/api/cart/{pid}')
def del_cart(pid:int,u:User=Depends(current),s:Session=Depends(db)):
 s.query(Cart).filter_by(user_id=u.id,product_id=pid).delete(); s.commit(); return {'ok':True}
@app.post('/api/orders')
async def place(x:Checkout,u:User=Depends(current),s:Session=Depends(db)):
 rows=s.query(Cart).filter_by(user_id=u.id).all()
 if not rows: raise HTTPException(400,'Your cart is empty')
 products_=[]
 for c in rows:
  p=s.get(Product,c.product_id)
  if not p or c.qty>p.stock: raise HTTPException(409,'Stock changed. Please review your cart.')
  products_.append((p,c.qty))
 sub=sum(p.price*q for p,q in products_); ship=0 if sub>=799 else 60; addr=', '.join(z for z in [x.house,x.street,x.landmark,x.city,x.state,x.pin] if z)
 o=Order(code='ERA-'+secrets.token_hex(4).upper(),user_id=u.id,name=x.name,email=x.email,phone=x.phone,address=addr,house=x.house,street=x.street,city=x.city,state=x.state,pin=x.pin,landmark=x.landmark,subtotal=sub,delivery=ship,total=sub+ship,admin_seen=False)
 s.add(o); s.flush()
 for p,q in products_: s.add(Item(order_id=o.id,product_id=p.id,title=p.name,price=p.price,qty=q,image=p.image)); p.stock-=q
 s.query(Cart).filter_by(user_id=u.id).delete(); notice=Notification(order_id=o.id,is_read=False); s.add(notice); job=queue_whatsapp(s,o.id); s.commit(); s.refresh(notice); payload=notification_dict(notice,s); await manager.broadcast({'type':'new_order','notification':payload}); return {**order_dict(o,s),'whatsapp_status':job.status}
def order_dict(o,s): return {'id':o.id,'code':o.code,'name':o.name,'email':o.email,'phone':o.phone,'address':o.address,'house':o.house,'street':o.street,'city':o.city,'state':o.state,'pin':o.pin,'district':getattr(o,'district',''),'landmark':o.landmark,'subtotal':o.subtotal,'delivery':o.delivery,'total':o.total,'status':o.status,'payment':o.payment,'created':o.created.isoformat(),'items':[{'id':i.id,'product_id':i.product_id,'name':i.title,'price':i.price,'quantity':i.qty,'image':i.image} for i in s.query(Item).filter_by(order_id=o.id).all()]}
@app.post('/api/guest/orders')
async def place_guest(x:GuestCheckout,s:Session=Depends(db)):
 prior=s.query(Order).filter_by(idempotency_key=x.request_key).first()
 if prior: return {**order_dict(prior,s),'tracking_token':prior.tracking_token}
 quantities={}
 for line in x.items: quantities[line.product_id]=quantities.get(line.product_id,0)+line.quantity
 selected=[]
 for pid,qty in quantities.items():
  p=s.get(Product,pid)
  if not p or not p.active: raise HTTPException(404,'A selected soap is no longer available')
  if qty>p.stock: raise HTTPException(409,f'Only {p.stock} of {p.name} are currently available')
  selected.append((p,qty))
 subtotal=sum(p.price*q for p,q in selected); delivery=0 if subtotal>=799 else 60
 address=', '.join(z for z in [x.house,x.street,x.landmark,x.city,x.district,x.state,x.pin] if z)
 synthetic_email='guest-'+secrets.token_hex(16)+'@guest.invalid'
 guest=User(name=x.name,email=synthetic_email,phone=x.phone,pw=pw_hash(secrets.token_urlsafe(32)),role='guest'); s.add(guest); s.flush()
 track=secrets.token_urlsafe(32)
 o=Order(code='ERA-'+secrets.token_hex(4).upper(),user_id=guest.id,name=x.name.strip(),email=str(x.email or ''),phone=x.phone,address=address,house=x.house,street=x.street,city=x.city,state=x.state,pin=x.pin,district=x.district,landmark=x.landmark,subtotal=subtotal,delivery=delivery,total=subtotal+delivery,status='Pending',payment='Cash on Delivery',admin_seen=False,tracking_token=track,idempotency_key=x.request_key)
 s.add(o); s.flush()
 for p,q in selected: s.add(Item(order_id=o.id,product_id=p.id,title=p.name,price=p.price,qty=q,image=p.image)); p.stock-=q
 notice=Notification(order_id=o.id,is_read=False); s.add(notice); job=queue_whatsapp(s,o.id); s.commit(); s.refresh(notice)
 payload=notification_dict(notice,s); await manager.broadcast({'type':'new_order','notification':payload})
 return {**order_dict(o,s),'tracking_token':track,'whatsapp_status':job.status}
@app.get('/api/track/{tracking_token}')
def track_guest(tracking_token:str,s:Session=Depends(db)):
 o=s.query(Order).filter_by(tracking_token=tracking_token).first()
 if not o: raise HTTPException(404,'Tracking link is invalid or expired')
 return order_dict(o,s)
@app.post('/api/track/{tracking_token}/cancel')
def cancel_guest(tracking_token:str,s:Session=Depends(db)):
 o=s.query(Order).filter_by(tracking_token=tracking_token).first()
 if not o: raise HTTPException(404,'Tracking link is invalid or expired')
 if o.status not in ['Pending','Confirmed']: raise HTTPException(400,'This order can no longer be cancelled')
 for i in s.query(Item).filter_by(order_id=o.id).all():
  p=s.get(Product,i.product_id)
  if p: p.stock+=i.qty
 o.status='Cancelled'; s.commit(); return {'ok':True}

@app.get('/api/orders')
def myorders(u:User=Depends(current),s:Session=Depends(db)): return [order_dict(o,s) for o in s.query(Order).filter_by(user_id=u.id).order_by(Order.created.desc()).all()]
@app.get('/api/orders/{oid}')
def order_detail(oid:int,u:User=Depends(current),s:Session=Depends(db)):
 o=s.get(Order,oid)
 if not o or o.user_id!=u.id: raise HTTPException(404,'Order not found')
 return order_dict(o,s)
@app.post('/api/orders/{oid}/cancel')
def cancel(oid:int,u:User=Depends(current),s:Session=Depends(db)):
 o=s.get(Order,oid)
 if not o or o.user_id!=u.id: raise HTTPException(404,'Order not found')
 if o.status not in ['Pending','Confirmed']: raise HTTPException(400,'This order can no longer be cancelled')

 for i in s.query(Item).filter_by(order_id=o.id).all():
  p=s.get(Product,i.product_id)
  if p: p.stock+=i.qty
 o.status='Cancelled'; s.commit(); return {'ok':True}
@app.get('/api/admin/stats')
def stats(_:User=Depends(admin),s:Session=Depends(db)):
 orders=s.query(Order).all(); active=[o for o in orders if o.status!='Cancelled']
 return {'products':s.query(Product).filter_by(active=True).count(),'customers':s.query(User).filter_by(role='customer').count(),'orders':len(orders),'revenue':sum(o.total for o in active),'pending':sum(o.status=='Pending' for o in orders),'confirmed':sum(o.status=='Confirmed' for o in orders),'processing':sum(o.status=='Processing' for o in orders),'shipped':sum(o.status=='Shipped' for o in orders),'delivered':sum(o.status=='Delivered' for o in orders),'cancelled':sum(o.status=='Cancelled' for o in orders)}
@app.get('/api/admin/orders')
def allorders(search:str='',status:str='',date_from:str='',date_to:str='',_:User=Depends(admin),s:Session=Depends(db)):
 q=s.query(Order)
 if search:
  term=f'%{search.strip()}%'; q=q.filter(or_(Order.code.ilike(term),Order.name.ilike(term),Order.phone.ilike(term)))
 if status and status!='All': q=q.filter(Order.status==status)
 if date_from: q=q.filter(Order.created>=datetime.fromisoformat(date_from).replace(tzinfo=timezone(timedelta(hours=5,minutes=30))).astimezone(timezone.utc))
 if date_to: q=q.filter(Order.created<(datetime.fromisoformat(date_to)+timedelta(days=1)).replace(tzinfo=timezone(timedelta(hours=5,minutes=30))).astimezone(timezone.utc))
 return [order_dict(o,s) for o in q.order_by(Order.created.desc()).all()]
@app.get('/api/admin/orders/{oid}')
def admin_order_detail(oid:int,_:User=Depends(admin),s:Session=Depends(db)):
 o=s.get(Order,oid)
 if not o: raise HTTPException(404,'Order not found')
 return order_dict(o,s)
def notification_dict(n,s):
 o=s.get(Order,n.order_id)
 if not o: return {'id':n.id,'order_id':n.order_id,'read':n.is_read,'created':n.created.isoformat(),'customer':'','code':'','total':0,'items':[]}
 return {'id':n.id,'order_id':o.id,'code':o.code,'customer':o.name,'total':o.total,'created':n.created.isoformat(),'read':n.is_read,'items':[{'name':i.title,'quantity':i.qty,'image':i.image,'price':i.price} for i in s.query(Item).filter_by(order_id=o.id).all()]}
@app.get('/api/admin/notifications')
def admin_notifications(_:User=Depends(admin),s:Session=Depends(db)):
 rows=s.query(Notification).order_by(Notification.created.desc()).all(); unread=s.query(Notification).filter_by(is_read=False).count()
 return {'count':unread,'notifications':[notification_dict(n,s) for n in rows]}
@app.post('/api/admin/notifications/order/{oid}/read')
def mark_order_notification_read(oid:int,_:User=Depends(admin),s:Session=Depends(db)):
 n=s.query(Notification).filter_by(order_id=oid).first()
 if not n: return {'ok':True,'notification':False}
 n.is_read=True; s.commit(); return {'ok':True,'notification':True}
@app.post('/api/admin/notifications/{nid}/read')
def mark_notification_read(nid:int,_:User=Depends(admin),s:Session=Depends(db)):
 n=s.get(Notification,nid)
 if not n: raise HTTPException(404,'Notification not found')
 n.is_read=True; s.commit(); return {'ok':True}
@app.post('/api/admin/notifications/read-all')
def mark_all_notifications_read(_:User=Depends(admin),s:Session=Depends(db)):
 s.query(Notification).filter_by(is_read=False).update({'is_read':True}); s.commit(); return {'ok':True}
@app.post('/api/admin/notifications/seen')
def admin_notifications_seen(_:User=Depends(admin),s:Session=Depends(db)):
 s.query(Notification).filter_by(is_read=False).update({'is_read':True}); s.query(Order).filter_by(admin_seen=False).update({'admin_seen':True}); s.commit(); return {'ok':True}
@app.delete('/api/admin/notifications')
def clear_notifications(_:User=Depends(admin),s:Session=Depends(db)):
 s.query(Notification).delete(synchronize_session=False); s.commit(); return {'ok':True}
@app.get('/api/admin/reports')
def admin_reports(date_from:str='',date_to:str='',_:User=Depends(admin),s:Session=Depends(db)):
 q=s.query(Order)
 if date_from: q=q.filter(Order.created>=datetime.fromisoformat(date_from).replace(tzinfo=timezone(timedelta(hours=5,minutes=30))).astimezone(timezone.utc))
 if date_to: q=q.filter(Order.created<(datetime.fromisoformat(date_to)+timedelta(days=1)).replace(tzinfo=timezone(timedelta(hours=5,minutes=30))).astimezone(timezone.utc))
 rows=q.all(); valid=[o for o in rows if o.status!='Cancelled']
 return {'orders':len(rows),'cancelled':len(rows)-len(valid),'sales':sum(o.subtotal for o in valid),'delivery':sum(o.delivery for o in valid),'revenue':sum(o.total for o in valid)}
@app.patch('/api/admin/orders/{oid}')
def setstatus(oid:int,x:dict,_:User=Depends(admin),s:Session=Depends(db)):
 o=s.get(Order,oid); status=x.get('status')
 if not o: raise HTTPException(404,'Order not found')
 if status not in ['Pending','Confirmed','Processing','Shipped','Delivered','Cancelled']: raise HTTPException(422,'Invalid status')

 if status=='Cancelled' and o.status!='Cancelled':
  for i in s.query(Item).filter_by(order_id=o.id).all():
   p=s.get(Product,i.product_id)
   if p: p.stock+=i.qty
 elif o.status=='Cancelled' and status!='Cancelled':
  for i in s.query(Item).filter_by(order_id=o.id).all():
   p=s.get(Product,i.product_id)
   if not p or p.stock<i.qty: raise HTTPException(409,'Insufficient stock to reopen this cancelled order')
  for i in s.query(Item).filter_by(order_id=o.id).all(): s.get(Product,i.product_id).stock-=i.qty
 o.status=status; s.commit(); return {'ok':True}
@app.post('/api/admin/products')
def create_product(x:ProductIn,_:User=Depends(admin),s:Session=Depends(db)):
 p=Product(**x.model_dump(),rating=4.8); s.add(p); s.commit(); s.refresh(p); return pdict(p)
@app.put('/api/admin/products/{pid}')
def edit_product(pid:int,x:ProductIn,_:User=Depends(admin),s:Session=Depends(db)):
 p=s.get(Product,pid)
 if not p: raise HTTPException(404,'Product not found')
 for k,v in x.model_dump().items(): setattr(p,k,v)
 s.commit(); return pdict(p)
@app.delete('/api/admin/products/{pid}')
def delete_product(pid:int,_:User=Depends(admin),s:Session=Depends(db)):
 p=s.get(Product,pid)
 if not p: raise HTTPException(404,'Product not found')
 p.active=False; s.commit(); return {'ok':True}
@app.get('/api/admin/customers')
def customers(_:User=Depends(admin),s:Session=Depends(db)): return [{'id':u.id,'name':u.name,'email':u.email,'phone':u.phone} for u in s.query(User).filter_by(role='customer').all()]
@app.get('/api/admin/contact-messages')
def contact_messages(_:User=Depends(admin),s:Session=Depends(db)): return [{'id':m.id,'name':m.name,'email':m.email,'phone':m.phone,'message':m.message,'created':m.created.isoformat()} for m in s.query(ContactMessage).order_by(ContactMessage.created.desc()).all()]



_whatsapp_task=None
@app.on_event('startup')
async def start_whatsapp_worker():
 global _whatsapp_task
 if whatsapp_configured(): _whatsapp_task=asyncio.create_task(whatsapp_worker())
@app.on_event('shutdown')
async def stop_whatsapp_worker():
 if _whatsapp_task:
  _whatsapp_task.cancel()
  try: await _whatsapp_task
  except asyncio.CancelledError: pass
@app.get('/api/admin/whatsapp-jobs')
def whatsapp_jobs(_:User=Depends(admin),s:Session=Depends(db)):
 return {'configured':whatsapp_configured(),'jobs':[{'order_id':j.order_id,'status':j.status,'attempts':j.attempts,'error':j.last_error} for j in s.query(WhatsAppJob).order_by(WhatsAppJob.id.desc()).limit(100)]}

# Serve the storefront from the same origin in hosted deployments.
_frontend=Path(__file__).resolve().parent.parent/'frontend'
if _frontend.is_dir(): app.mount('/',StaticFiles(directory=str(_frontend),html=True),name='storefront')
