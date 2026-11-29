"""Compact, immutable classification decisions and content-addressed contexts.

The review algorithm still receives the v1 normalized objects. Storage changes
must not change their digest, provenance, or evidence compatibility semantics.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import tempfile
import os

DIRECTORY = 'curation/classification-reviews'
MARKER = DIRECTORY + '/index.json'
CONTEXTS = 'data/classification-contexts'
KINDS = ('resource', 'software', 'jobs')
HEX = re.compile(r'^[a-f0-9]{64}$')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value, immutable=False):
    path=Path(path)
    if path.exists():
        old=read(path)
        if old==value:return
        if immutable:raise ValueError('Immutable classification object changed: '+str(path))
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(value,f,ensure_ascii=False,sort_keys=True,indent=2);f.write('\n')
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def context_path(root, kind, checksum):
    if kind not in KINDS or not isinstance(checksum,str) or not HEX.fullmatch(checksum):
        raise ValueError('Invalid classification context identity')
    return Path(root)/CONTEXTS/kind/(checksum+'.json')


def save_context(root,kind,context):
    if not isinstance(context,dict) or any(not isinstance(k,str) or not isinstance(v,str) or not HEX.fullmatch(v) for k,v in context.items()):
        raise ValueError('Invalid vocabulary context')
    checksum=digest(context)
    write(context_path(root,kind,checksum),context,immutable=True)
    return checksum


def resolve_context(root,value,kind=None):
    kind=kind or value.get('kind')
    if 'vocabularyContext' in value:return value['vocabularyContext']
    checksum=value['vocabularyContextHash']
    context=read(context_path(root,kind,checksum))
    if digest(context)!=checksum:raise ValueError('Classification context checksum mismatch')
    return context


def evidence(root,path,kind=None):
    value=read(Path(root)/path)
    value['vocabularyContext']=resolve_context(root,value,kind)
    value.pop('vocabularyContextHash',None)
    return value


def compact_evidence(root,path,kind=None):
    value=read(Path(root)/path);kind=kind or value['kind']
    context=resolve_context(root,value,kind)
    value['vocabularyContextHash']=save_context(root,kind,context)
    value.pop('vocabularyContext',None)
    write(Path(root)/path,value)


def review_path(root,review):
    if review['kind'] not in KINDS:raise ValueError('Invalid review kind')
    return Path(root)/DIRECTORY/review['kind']/(digest(review['id'])+'.json')


def encode(root,review,assignment_nodes):
    result=dict(review)
    checksum=save_context(root,result['kind'],result.pop('vocabularyContext'))
    return {'storageVersion':1,'review':result,'vocabularyContextHash':checksum,'assignmentNodes':assignment_nodes}


def decode(root,payload):
    if set(payload)!={'storageVersion','review','vocabularyContextHash','assignmentNodes'} or payload['storageVersion']!=1:
        raise ValueError('Unsupported classification storage format')
    result=dict(payload['review'])
    result['vocabularyContext']=resolve_context(root,payload,result['kind'])
    if result.get('digest')!=digest({k:v for k,v in result.items() if k not in ('id','digest')}):
        raise ValueError('Classification review checksum mismatch')
    targets=[a['target'] for a in result['assignments']]
    if set(payload['assignmentNodes'])!=set(targets):raise ValueError('Incomplete assignment identities')
    return result


def payloads(root):
    marker=read(Path(root)/MARKER)
    if marker!={'storageVersion':1}:raise ValueError('Unsupported classification store')
    for path in sorted((Path(root)/DIRECTORY).glob('*/*.json')):
        payload=read(path);review=decode(root,payload)
        if path!=review_path(root,review):raise ValueError('Classification review identity/path mismatch')
        yield payload,review


def load(root):
    return sorted((review for _,review in payloads(root)),key=lambda x:x['id'])


def write_reviews(root,reviews,nodes):
    # Validate the complete batch and immutable identities before writing it.
    stored={};node_owners={}
    if (Path(root)/MARKER).exists():
        for payload,review in payloads(root):
            stored[review['id']]=(payload,review)
            node_owners[review['id']]=review['id']
            for node in payload['assignmentNodes'].values():node_owners[node]=review['id']
    pending=[]
    for review in reviews:
        if review['id'] in node_owners and node_owners[review['id']]!=review['id']:
            raise ValueError('Immutable result or assignment node reused')
        node_owners[review['id']]=review['id']
        if review['id'] in stored:
            payload,old=stored[review['id']]
            if old!=review or payload['assignmentNodes']!=nodes[review['id']]:
                raise ValueError('Immutable result or assignment node reused')
        for node in nodes[review['id']].values():
            if node==review['id']:raise ValueError('Review and assignment identities must differ')
            if node in node_owners and node_owners[node]!=review['id']:
                raise ValueError('Immutable assignment node reused')
            node_owners[node]=review['id']
        pending.append((review,nodes[review['id']]))
    for review,assignment_nodes in pending:
        write(review_path(root,review),encode(root,review,assignment_nodes),immutable=True)
    write(Path(root)/MARKER,{'storageVersion':1},immutable=True)
