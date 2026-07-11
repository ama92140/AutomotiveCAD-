# -*- coding: utf-8 -*-
"""Analyse headless de continuité et qualité des surfaces (étape 26)."""
from __future__ import annotations
import html,json,math,os
from datetime import datetime,timezone

def _utc():return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def _points(edge,samples):
    try:return list(edge.discretize(Number=max(3,int(samples))))
    except Exception:return list(edge.discretize(max(3,int(samples))))
def _distance(a,b):return float((a-b).Length)
def _align(a,b):
    direct=_distance(a[0],b[0])+_distance(a[-1],b[-1]);reverse=_distance(a[0],b[-1])+_distance(a[-1],b[0])
    return list(reversed(b)) if reverse<direct else b
def _edge_pair(face_a,face_b,samples):
    best=None
    for i,ea in enumerate(face_a.Edges,1):
        pa=_points(ea,samples)
        for j,eb in enumerate(face_b.Edges,1):
            pb=_align(pa,_points(eb,samples));count=min(len(pa),len(pb))
            if count<2:continue
            distances=[_distance(pa[k],pb[k]) for k in range(count)]
            score=sum(distances)/count
            if best is None or score<best[0]:best=(score,i,j,pa[:count],pb[:count])
    if best is None:raise ValueError("Aucun bord analysable entre les faces")
    return best
def _normal_curvature(face,point):
    try:
        uv=face.Surface.parameter(point);normal=face.normalAt(uv[0],uv[1]);normal.normalize()
    except Exception:return None,None
    curvature=None
    try:
        values=face.curvatureAt(uv[0],uv[1]);curvature=sorted(abs(float(v)) for v in values)
    except Exception:pass
    return normal,curvature
def _angle_deg(a,b):
    dot=max(-1.0,min(1.0,abs(float(a.dot(b)))))
    return math.degrees(math.acos(dot))

def analyze_face_continuity(face_a,face_b,samples=21,gap_tolerance_mm=.05,
                            angle_tolerance_deg=1.0,curvature_tolerance_inv_mm=.01):
    score,edge_a,edge_b,points_a,points_b=_edge_pair(face_a,face_b,samples)
    gaps=[_distance(a,b) for a,b in zip(points_a,points_b)];angles=[];curvatures=[];missing=[]
    for index,(a,b) in enumerate(zip(points_a,points_b)):
        na,ca=_normal_curvature(face_a,a);nb,cb=_normal_curvature(face_b,b)
        if na is None or nb is None:missing.append("normal@%d"%index)
        else:angles.append(_angle_deg(na,nb))
        if ca is None or cb is None:missing.append("curvature@%d"%index)
        else:curvatures.append(max(abs(x-y) for x,y in zip(ca,cb)))
    gap_max=max(gaps) if gaps else float("inf");angle_max=max(angles) if angles else None
    curvature_max=max(curvatures) if curvatures else None
    g0=gap_max<=gap_tolerance_mm
    g1=g0 and angle_max is not None and angle_max<=angle_tolerance_deg
    g2=g1 and curvature_max is not None and curvature_max<=curvature_tolerance_inv_mm
    achieved="G2" if g2 else ("G1" if g1 else ("G0" if g0 else "NONE"))
    return {"status":"PASS" if achieved!="NONE" else "FAIL","achieved":achieved,
        "edge_a":edge_a,"edge_b":edge_b,"samples":len(gaps),
        "gap_mm":{"mean":sum(gaps)/len(gaps) if gaps else None,"max":gap_max},
        "normal_angle_deg":{"mean":sum(angles)/len(angles) if angles else None,"max":angle_max},
        "curvature_delta_inv_mm":{"mean":sum(curvatures)/len(curvatures) if curvatures else None,"max":curvature_max},
        "tolerances":{"gap_mm":gap_tolerance_mm,"angle_deg":angle_tolerance_deg,
                      "curvature_inv_mm":curvature_tolerance_inv_mm},
        "missing_data":sorted(set(missing)),"evaluated_utc":_utc()}

def audit_shape_quality(shape,small_edge_mm=.1,tiny_face_mm2=.01):
    if shape is None or shape.isNull():return {"status":"FAIL","issues":["Shape nulle"],"metrics":{}}
    issues=[];warnings=[]
    valid=bool(shape.isValid())
    if not valid:issues.append("B-Rep invalide")
    small=[i for i,e in enumerate(shape.Edges,1) if float(e.Length)<small_edge_mm]
    tiny=[i for i,f in enumerate(shape.Faces,1) if float(f.Area)<tiny_face_mm2]
    if small:warnings.append("%d petite(s) arête(s)"%len(small))
    if tiny:warnings.append("%d face(s) minuscule(s)"%len(tiny))
    return {"status":"FAIL" if issues else ("WARN" if warnings else "PASS"),"issues":issues,"warnings":warnings,
        "metrics":{"shape_type":shape.ShapeType,"solids":len(shape.Solids),"shells":len(shape.Shells),
                   "faces":len(shape.Faces),"edges":len(shape.Edges),"area_mm2":float(shape.Area),
                   "volume_mm3":float(shape.Volume),"closed":bool(shape.isClosed()),
                   "small_edges":small,"tiny_faces":tiny},
        "thresholds":{"small_edge_mm":small_edge_mm,"tiny_face_mm2":tiny_face_mm2},"evaluated_utc":_utc()}

def make_quality_report(doc,obj_a,sub_a,obj_b,sub_b,result):
    report=doc.addObject("App::FeaturePython","SurfaceQualityReport")
    def add(ptype,name):
        if name not in report.PropertiesList:report.addProperty(ptype,name,"Quality",name)
    for ptype,name in (("App::PropertyString","AutomotiveType"),("App::PropertyLink","ObjectA"),
        ("App::PropertyString","SubElementA"),("App::PropertyLink","ObjectB"),
        ("App::PropertyString","SubElementB"),("App::PropertyString","QualityStatus"),
        ("App::PropertyString","ContinuityAchieved"),("App::PropertyString","ResultJSON")):
        add(ptype,name)
    report.AutomotiveType="SurfaceQualityReport";report.ObjectA=obj_a;report.SubElementA=sub_a
    report.ObjectB=obj_b;report.SubElementB=sub_b;report.QualityStatus=result["status"]
    report.ContinuityAchieved=result["achieved"];report.ResultJSON=json.dumps(result,sort_keys=True,ensure_ascii=False)
    report.Label="Continuité %s — %s"%(result["achieved"],result["status"]);return report
def result_from_report(obj):
    if str(getattr(obj,"AutomotiveType",""))!="SurfaceQualityReport":raise ValueError("Rapport qualité surface requis")
    try:return json.loads(str(obj.ResultJSON))
    except Exception as exc:raise ValueError("Résultat qualité corrompu") from exc
def write_reports(result,folder):
    os.makedirs(folder,exist_ok=True);stamp=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    jp=os.path.join(folder,"surface_quality_%s.json"%stamp);hp=os.path.join(folder,"surface_quality_%s.html"%stamp)
    with open(jp,"w",encoding="utf-8") as stream:json.dump(result,stream,indent=2,sort_keys=True,ensure_ascii=False)
    content="<html><meta charset='utf-8'><h1>Qualité surface</h1><p>Statut: %s — Continuité: %s</p><pre>%s</pre></html>"%(html.escape(result["status"]),html.escape(result.get("achieved","n/a")),html.escape(json.dumps(result,indent=2,ensure_ascii=False)))
    with open(hp,"w",encoding="utf-8") as stream:stream.write(content)
    return {"json":jp,"html":hp}
