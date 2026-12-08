import { useEffect, useState, type FormEvent, type ReactNode } from "react";

import { Permissions } from "./permissions";

export type Principal = {name:string;role:string;permissions:string[]};
type Directory = {users:{name:string;role:string;enabled:number}[];roles:{name:string;permissions:string[]}[];permissions:string[]};

async function identity<T>(path:string, method="GET", body?:unknown):Promise<T> {
  const response=await fetch("/api/v1/auth/"+path,{method,
    headers:{"Content-Type":"application/json","X-GridSense-Client":"console"},
    body:body===undefined ? undefined : JSON.stringify(body)});
  const value=await response.json();
  if(!response.ok) throw Error(typeof value.detail==="string"?value.detail:"Invalid account details");
  return value;
}

export function Session({children}:{children:(user:Principal)=>ReactNode}){
  const [user,setUser]=useState<Principal|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  useEffect(()=>{
    identity<Principal>("me").then(setUser).catch(()=>{}).finally(()=>setLoading(false));
    const expired=()=>{window.location.reload();};
    window.addEventListener("session-expired",expired);
    return ()=>window.removeEventListener("session-expired",expired);
  },[]);
  async function login(e:FormEvent<HTMLFormElement>){
    e.preventDefault(); const fields=new FormData(e.currentTarget); setError("");
    try {await identity("login","POST",{name:fields.get("name"),password:fields.get("password")});setUser(await identity<Principal>("me"));}
    catch(err){setError(String(err));}
  }
  if(loading)return <main>Loading session…</main>;
  if(!user)return <main><h1>GridSense sign in</h1><form onSubmit={login}><label>Username<input name="name" autoComplete="username" required/></label>
    <label>Password<input type="password" name="password" autoComplete="current-password" required/></label><button>Sign in</button>
    {error && <p role="alert">{error}</p>}</form></main>;
  return <Permissions.Provider value={user.permissions}>{children(user)}<footer>{user.name} · {user.role} <button onClick={async()=>{
    try {await identity("logout","POST");window.location.reload();}catch(err){setError(String(err));}
  }}>Sign out</button>{error && <span role="alert">{error}</span>}</footer></Permissions.Provider>;
}

export function Administration(){
  const [directory,setDirectory]=useState<Directory|null>(null);
  const [message,setMessage]=useState("");
  const reload=async()=>setDirectory(await identity<Directory>("directory"));
  useEffect(()=>{reload().catch(err=>setMessage(String(err)));},[]);
  async function save(event:FormEvent<HTMLFormElement>,kind:"roles"|"users"|"assign"){
    event.preventDefault();const form=event.currentTarget, fields=new FormData(form);
    const name=String(fields.get("name"));
    const body=kind==="roles"?{name,permissions:fields.getAll("permissions")}:
      kind==="users"?{name,password:fields.get("password"),role:fields.get("role")}:{role:fields.get("role"),enabled:fields.has("enabled")};
    try{
      await identity(kind==="assign"?"users/"+encodeURIComponent(name):kind,kind==="assign"?"PUT":"POST",body);
      form.reset();await reload();setMessage("Saved.");
    }catch(err){setMessage(String(err));}
  }
  return <><p role="status">{message}</p>{directory && <>
    <section><h2>Roles</h2>{directory.roles.map(r=><p key={r.name}><strong>{r.name}</strong> · {r.name==="admin"?"Full administrative access":r.permissions.join(", ")}</p>)}
    <form onSubmit={e=>save(e,"roles")}><label>New role name<input name="name" pattern="[a-z][a-z0-9_-]{0,39}" required/></label>
    <fieldset><legend>Permissions</legend>{directory.permissions.map(p=><label key={p}><input type="checkbox" name="permissions" value={p}/>{p}</label>)}</fieldset><button>Create role</button></form></section>
    <section><h2>Users</h2><table><thead><tr><th>Name</th><th>Role</th><th>Status</th></tr></thead><tbody>{directory.users.map(u=><tr key={u.name}><td>{u.name}</td><td>{u.role}</td><td>{u.enabled?"Active":"Disabled"}</td></tr>)}</tbody></table>
    <form onSubmit={e=>save(e,"users")}><h3>Create user</h3><label>Username<input name="name" required/></label><label>Password<input type="password" name="password" autoComplete="new-password" minLength={12} required/></label>
    <label>Role<select name="role" defaultValue="viewer">{directory.roles.map(r=><option key={r.name}>{r.name}</option>)}</select></label><button>Create user</button></form>
    <form onSubmit={e=>save(e,"assign")}><h3>Change access</h3><label>User<select name="name">{directory.users.map(u=><option key={u.name}>{u.name}</option>)}</select></label>
    <label>Assign role<select name="role" defaultValue="viewer">{directory.roles.map(r=><option key={r.name}>{r.name}</option>)}</select></label>
    <label><input type="checkbox" name="enabled" defaultChecked/>Account enabled</label><button>Save access</button></form></section></>}</>;
}

