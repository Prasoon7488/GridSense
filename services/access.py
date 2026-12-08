"""Local identity store shared by the four GridSense API processes."""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

READ = {"forecast", "anomaly", "knowledge", "operations"}
PERMISSIONS = READ | {"feedback", "triage", "approve"}
DEFAULTS = {"admin": sorted(PERMISSIONS), "viewer": sorted(READ), "inspector": ["anomaly","feedback"],
            "operator": sorted(PERMISSIONS), "analyst": ["forecast","anomaly","knowledge"]}
session_token = ContextVar("session_token", default="")
COOKIE = "gridsense_session"
router = APIRouter(prefix="/api/v1/auth")


@contextmanager
def store():
    path = Path(os.getenv("GRIDSENSE_AUTH_DB") or Path(__file__).resolve().parents[1]/".local"/"identity.sqlite3")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        db.close()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()


def create_account(db, name, password, role):
    salt = secrets.token_hex(16)
    db.execute("insert into users values (?,?,?,?,1)",(name,role,salt,password_hash(password,salt)))


def initialize(name, password):
    with store() as db:
        db.executescript("""
          create table if not exists roles(name text primary key, permissions text not null);
          create table if not exists users(name text primary key,role text not null references roles(name),
            salt text not null, hash text not null, enabled integer not null);
          create table if not exists sessions(id text primary key,user text not null references users(name), expires integer not null);
        """)
        db.execute("begin immediate")
        if db.execute("select 1 from users limit 1").fetchone():
            raise ValueError("Already initialized. Sign in as an administrator.")
        db.executemany("insert into roles values (?,?)",[(r,json.dumps(p)) for r,p in DEFAULTS.items()])
        create_account(db,name,password,"admin")


def permission(service, path, method):
    if path.startswith("/api/v1/auth/"):
        return "session" if path in ("/api/v1/auth/me","/api/v1/auth/logout") else "admin"
    if service=="anomaly" and method=="POST" and path.endswith("/feedback"): return "feedback"
    if service=="operations" and method=="POST":
        if path.endswith("/approve"): return "approve"
        if path.startswith("/api/v1/triage"): return "triage"
    return service


def protect(app, service):
    @app.middleware("http")
    async def authorize(request: Request, call_next):
        path = request.url.path.rstrip("/") or "/"
        public = request.method=="GET" and path in ("/health","/ready","/docs","/redoc","/openapi.json","/docs/oauth2-redirect")
        login = service=="operations" and path=="/api/v1/auth/login" and request.method=="POST"
        bearer = request.headers.get("authorization","")
        token = bearer[7:] if bearer.startswith("Bearer ") else request.cookies.get(COOKIE,"")
        same_origin = request.headers.get("origin") == str(request.base_url).rstrip("/")
        if not same_origin and (login or (token and not bearer.startswith("Bearer "))) and request.method not in ("GET","HEAD","OPTIONS") and request.headers.get("x-gridsense-client")!="console":
            return JSONResponse({"detail":"Missing client header"},403)
        if public or login: return await call_next(request)
        if not token: return JSONResponse({"detail":"Sign in required"},401)
        try:
            with store() as db:
                row = db.execute("""select u.name,u.role,r.permissions from sessions s join users u on u.name=s.user
                    join roles r on r.name=u.role where s.id=? and s.expires>? and u.enabled=1""",(digest(token),time.time())).fetchone()
        except sqlite3.Error:
            return JSONResponse({"detail":"Identity store unavailable"},503)
        if not row: return JSONResponse({"detail":"Session expired. Sign in again."},401)
        user = {"name":row["name"],"role":row["role"],"permissions":json.loads(row["permissions"])}
        needed = permission(service,path,request.method)
        if user["role"]!="admin" and needed!="session" and needed not in user["permissions"]:
            return JSONResponse({"detail":"Your role does not permit this action"},403)
        request.state.user=user
        reset=session_token.set(token)
        try: return await call_next(request)
        finally: session_token.reset(reset)


class Login(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    password: str = Field(min_length=1,max_length=256)


class Account(Login):
    password: str = Field(min_length=12,max_length=256)
    role: str


class Assignment(BaseModel):
    role: str
    enabled: bool = True


class Role(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")
    permissions: set[str]


@router.post("/login")
def login(credentials: Login, response: Response):
    try:
        with store() as db:
            row=db.execute("select * from users where name=?",(credentials.name.strip(),)).fetchone()
            hashed=password_hash(credentials.password,row["salt"] if row else "00"*16)
            if not row or not hmac.compare_digest(hashed,row["hash"]) or not row["enabled"]:
                raise HTTPException(401,"Invalid credentials")
            token=secrets.token_urlsafe(32)
            db.execute("delete from sessions where expires<=?",(time.time(),))
            db.execute("insert into sessions values (?,?,?)",(digest(token),row["name"],time.time()+3600))
    except sqlite3.OperationalError:
        raise HTTPException(503,"Identity store unavailable. Initialize it from the server terminal.") from None
    response.set_cookie(COOKIE,token,max_age=3600,httponly=True,samesite="strict",secure=os.getenv("GRIDSENSE_HTTPS")=="1")
    return {"status":"signed_in"}


@router.get("/me")
def me(request:Request): return request.state.user


@router.post("/logout")
def logout(response:Response):
    with store() as db: db.execute("delete from sessions where id=?",(digest(session_token.get()),))
    response.delete_cookie(COOKIE)
    return {"status":"signed_out"}


@router.get("/directory")
def directory():
    with store() as db:
        return {"users":[dict(r) for r in db.execute("select name,role,enabled from users order by name")],
                "roles":[{"name":r["name"],"permissions":json.loads(r["permissions"])} for r in db.execute("select * from roles order by name")],
                "permissions":sorted(PERMISSIONS)}


@router.post("/roles",status_code=201)
def add_role(role:Role):
    if role.permissions-PERMISSIONS: raise HTTPException(422,"Unknown permission")
    with store() as db:
        try: db.execute("insert into roles values (?,?)",(role.name,json.dumps(sorted(role.permissions))))
        except sqlite3.IntegrityError: raise HTTPException(409,"Role already exists") from None
    return {"name":role.name}


@router.post("/users",status_code=201)
def add_user(user:Account):
    name=user.name.strip()
    if not name: raise HTTPException(422,"Name required")
    with store() as db:
        if not db.execute("select 1 from roles where name=?",(user.role,)).fetchone(): raise HTTPException(422,"Unknown role")
        try: create_account(db,name,user.password,user.role)
        except sqlite3.IntegrityError: raise HTTPException(409,"Username already exists") from None
    return {"name":name}


@router.put("/users/{name}")
def assign(name:str, change:Assignment):
    with store() as db:
        db.execute("begin immediate")
        row=db.execute("select role,enabled from users where name=?",(name,)).fetchone()
        if not row: raise HTTPException(404,"Unknown user")
        if not db.execute("select 1 from roles where name=?",(change.role,)).fetchone(): raise HTTPException(422,"Unknown role")
        if row["role"]=="admin" and row["enabled"] and (change.role!="admin" or not change.enabled):
            if db.execute("select count(*) from users where enabled=1 and role='admin'").fetchone()[0]==1:
                raise HTTPException(409,"Keep at least one active administrator")
        db.execute("update users set role=?,enabled=? where name=?",(change.role,change.enabled,name))
        db.execute("delete from sessions where user=?",(name,))
    return {"name":name}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("name")
    name=parser.parse_args().name.strip()
    password=getpass.getpass("New administrator password (12+ characters): ")
    if not name or len(name)>80 or not 12<=len(password)<=256: parser.error("Invalid username or password length")
    initialize(name,password)
    print("Administrator created.")
