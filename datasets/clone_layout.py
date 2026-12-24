"""Explicit native component remapping, never global UUID string replacement."""
from copy import deepcopy
from uuid import UUID
import hashlib,json

def uid(x): return str(UUID(str(x)))
def clone_uuid(original,copy,namespace):
    return str(UUID(hashlib.md5((namespace+":"+str(copy)+":"+uid(original)).encode()).hexdigest()))
def json_text(value): return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)
def layout(rows,actor,app):
    actor=uid(actor);byid={uid(r["id"]):r for r in rows}
    selected=[r for r in rows if uid(r["id"])==actor or r.get("root_id") and uid(r["root_id"])==actor]
    ids={uid(r["id"]) for r in selected}
    assert actor in ids and len(ids)==len(selected)
    out=[]
    for source in sorted(selected,key=lambda r:int(r["seq"])):
        r=deepcopy(source);p=r["props"];paths=[]
        assert r["kind"] in ("NodeAnchor","EdgeAnchor")
        base={"id","root","persistent","access","__type__","__module__","archetype"}
        allowed=base | ({"version","edges"} if r["kind"]=="NodeAnchor" else {"source","target","is_undirected"})
        assert set(p)<=allowed,("unsupported serialized anchor schema",set(p)-allowed)
        assert (uid(p["root"]) if p.get("root") else None)==(uid(r["root_id"]) if r.get("root_id") else None)
        assert uid(p["id"])==uid(r["id"]) and p["persistent"] is True
        def add(path,value,*,business=False):
            if value is None:return
            v=uid(value)
            if not business:assert v in ids,("external component reference",path,v)
            assert type(value) is str and len(value) in (32,36)
            paths.append(dict(path=path,uuid=v,hex=len(value)==32,business=business))
        add(["id"],p["id"])
        add(["root"],p.get("root"))
        if r.get("root_id"):assert uid(r["root_id"]) in ids
        access=p.get("access") or {}
        assert set(access)<= {"all","roots","groups"}
        # Nonempty ACL maps need key remapping, not only JSON value updates.
        for name in ("roots","groups"):
            assert access.get(name,{}) in ({},{"anchors":{}}),("unsupported nonempty ACL",name)
        if r["kind"]=="EdgeAnchor":
            for col,prop in (("src","source"),("dst","target")):
                assert uid(r[col])==uid(p[prop]);add([prop],p[prop])
        else:
            assert not r.get("src") and not r.get("dst")
            for i,v in enumerate(p.get("edges",[])):add(["edges",str(i)],v)
        if app=="atlas_lineage":
            for name in ("guid","process_guid","dataset_guid"):
                value=p.get("archetype",{}).get(name)
                if value is not None:add(["archetype",name],value,business=True)
        r["remap_paths"]=paths;out.append(r)
    # All outgoing and incoming physical edges must remain inside each copy.
    assert all(uid(r["src"]) in ids and uid(r["dst"]) in ids for r in out if r["kind"]=="EdgeAnchor")
    assert all(uid(r["id"]) in ids for r in out)
    return out

def remap_row(row,copy,namespace):
    assert copy>0
    r=deepcopy(row)
    for key in ("id","root_id","src","dst"):
        if r.get(key):r[key]=clone_uuid(r[key],copy,namespace)
    for item in r.pop("remap_paths"):
        parts=item["path"];target=r["props"]
        for part in parts[:-1]:target=target[int(part)] if isinstance(target,list) else target[part]
        new=clone_uuid(item["uuid"],copy,namespace)
        if item["hex"]:new=UUID(new).hex
        if isinstance(target,list):target[int(parts[-1])]=new
        else:target[parts[-1]]=new
    r.pop("seq",None)
    return r
