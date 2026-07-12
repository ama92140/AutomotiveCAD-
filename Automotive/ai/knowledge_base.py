# -*- coding: utf-8 -*-
"""Mini-RAG documentaire local, déterministe et uniquement en lecture."""
from __future__ import annotations
import hashlib,re
TOKEN=re.compile(r"[A-Za-zÀ-ÿ0-9_-]{2,}")
def _tokens(text):return {t.lower() for t in TOKEN.findall(str(text))}
class LocalKnowledgeBase:
    def __init__(self,documents=None):self._documents={};[self.add(**doc) for doc in (documents or [])]
    def add(self,doc_id,title,text,source,version="1"):
        if not all(str(v).strip() for v in (doc_id,title,text,source)):raise ValueError("Document RAG incomplet")
        if doc_id in self._documents:raise ValueError("Identifiant documentaire déjà indexé")
        raw=str(text);self._documents[doc_id]={"id":doc_id,"title":title,"text":raw,"source":source,"version":version,
            "sha256":hashlib.sha256(raw.encode("utf-8")).hexdigest(),"tokens":_tokens(title+" "+raw)}
    def search(self,query,limit=5):
        terms=_tokens(query)
        if not terms:raise ValueError("Requête documentaire vide")
        scored=[]
        for doc in self._documents.values():
            overlap=terms&doc["tokens"]
            if overlap:scored.append((len(overlap)/len(terms),len(overlap),doc))
        scored.sort(key=lambda x:(-x[0],-x[1],x[2]["id"]))
        return [{"id":d["id"],"title":d["title"],"source":d["source"],"version":d["version"],"sha256":d["sha256"],
            "score":round(score,6),"matched_terms":sorted(terms&d["tokens"]),"excerpt":d["text"][:240]} for score,_count,d in scored[:max(1,int(limit))]]
    def answer_context(self,query,limit=5):
        citations=self.search(query,limit)
        return {"query":str(query),"citations":citations,"status":"SOURCED" if citations else "NO_SOURCE",
            "disclaimer":"Contexte documentaire local ; vérifier la source originale avant décision métier."}
