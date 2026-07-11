# -*- coding: utf-8 -*-
"""Références géométriques déterministes et comparaison tolérancée."""
from __future__ import annotations
import hashlib,json
from datetime import datetime,timezone

def _utc():return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def _round(v):return round(float(v),9)
def _vector(v):return [_round(v.x),_round(v.y),_round(v.z)]
def shape_signature(shape):
    if shape is None or shape.isNull():raise ValueError("Shape nulle")
    bb=shape.BoundBox
    try:center=shape.CenterOfMass
    except Exception:center=None
    topology={"solids":len(shape.Solids),"shells":len(shape.Shells),"faces":len(shape.Faces),
              "wires":len(shape.Wires),"edges":len(shape.Edges),"vertices":len(shape.Vertexes)}
    brep_hash=""
    try:
        raw=shape.exportBrepToString()
        if isinstance(raw,str):raw=raw.encode("utf-8")
        brep_hash=hashlib.sha256(raw).hexdigest()
    except Exception:pass
    return {"schema":"automotive-geometry-signature-v1","shape_type":shape.ShapeType,
        "valid":bool(shape.isValid()),"topology":topology,"area_mm2":_round(shape.Area),
        "volume_mm3":_round(shape.Volume),"bbox_mm":{"x":_round(bb.XLength),"y":_round(bb.YLength),
        "z":_round(bb.ZLength),"min":[_round(bb.XMin),_round(bb.YMin),_round(bb.ZMin)],
        "max":[_round(bb.XMax),_round(bb.YMax),_round(bb.ZMax)]},
        "center_of_mass_mm":_vector(center) if center is not None else None,"brep_sha256":brep_hash}
def _reldiff(a,b):return abs(a-b)/max(abs(a),abs(b),1e-12)
def compare_signatures(reference,current,linear_tolerance_mm=.01,area_relative_tolerance=1e-5,
                       volume_relative_tolerance=1e-5,center_tolerance_mm=.01):
    issues=[];warnings=[];checks=[]
    def check(name,value,ref,tolerance,mode="absolute"):
        delta=abs(value-ref) if mode=="absolute" else _reldiff(value,ref)
        ok=delta<=tolerance;checks.append({"metric":name,"reference":ref,"current":value,
            "delta":delta,"tolerance":tolerance,"mode":mode,"status":"PASS" if ok else "FAIL"})
        if not ok:issues.append("%s hors tolérance"%name)
    if not current.get("valid"):issues.append("Shape courante invalide")
    if reference.get("shape_type")!=current.get("shape_type"):issues.append("Type de Shape modifié")
    if reference.get("topology")!=current.get("topology"):issues.append("Topologie modifiée")
    check("area_mm2",current["area_mm2"],reference["area_mm2"],area_relative_tolerance,"relative")
    check("volume_mm3",current["volume_mm3"],reference["volume_mm3"],volume_relative_tolerance,"relative")
    for axis in ("x","y","z"):
        check("bbox_%s_mm"%axis,current["bbox_mm"][axis],reference["bbox_mm"][axis],linear_tolerance_mm)
    rc,cc=reference.get("center_of_mass_mm"),current.get("center_of_mass_mm")
    if rc is not None and cc is not None:
        distance=sum((a-b)**2 for a,b in zip(rc,cc))**.5
        ok=distance<=center_tolerance_mm;checks.append({"metric":"center_of_mass_mm","delta":distance,
            "tolerance":center_tolerance_mm,"status":"PASS" if ok else "FAIL"})
        if not ok:issues.append("Centre de masse hors tolérance")
    # exportBrepToString() n'est pas une sérialisation canonique : selon la
    # version OCCT/FreeCAD, deux exports de la même Shape peuvent différer.
    # L'empreinte reste une trace utile, mais ne participe jamais au verdict.
    return {"status":"FAIL" if issues else ("WARN" if warnings else "PASS"),"issues":issues,
        "warnings":warnings,"checks":checks,"reference":reference,"current":current,"evaluated_utc":_utc()}
def _add(obj,ptype,name,group,doc):
    if name not in obj.PropertiesList:obj.addProperty(ptype,name,group,doc)
def make_geometry_reference(doc,target,name="GeometryReference",revision="A",description=""):
    signature=shape_signature(target.Shape);obj=doc.addObject("App::FeaturePython",name)
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyLink","SourceObject"),
        ("App::PropertyString","ReferenceRevision"),("App::PropertyString","Description"),
        ("App::PropertyString","SignatureJSON"),("App::PropertyString","SignatureSHA256"),
        ("App::PropertyString","CreatedUTC")):_add(obj,ptype,prop,"Regression",prop)
    raw=json.dumps(signature,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    obj.AutomotiveType="GeometryReference";obj.SourceObject=target;obj.ReferenceRevision=revision
    obj.Description=description;obj.SignatureJSON=json.dumps(signature,sort_keys=True,ensure_ascii=False)
    obj.SignatureSHA256=hashlib.sha256(raw.encode("utf-8")).hexdigest();obj.CreatedUTC=_utc()
    obj.Label="Référence géométrique %s rev %s"%(target.Label,revision);return obj
def evaluate_reference(reference,linear_tolerance_mm=.01,area_relative_tolerance=1e-5,
                       volume_relative_tolerance=1e-5,center_tolerance_mm=.01):
    try:baseline=json.loads(str(reference.SignatureJSON))
    except Exception as exc:raise ValueError("Signature de référence corrompue") from exc
    current=shape_signature(reference.SourceObject.Shape)
    return compare_signatures(baseline,current,linear_tolerance_mm,area_relative_tolerance,
                              volume_relative_tolerance,center_tolerance_mm)
def result_from_report(report):return json.loads(str(report.ResultJSON))
def make_regression_report(doc,reference,result):
    obj=doc.addObject("App::FeaturePython","GeometryRegressionReport")
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyLink","Reference"),
        ("App::PropertyLink","SourceObject"),("App::PropertyString","RegressionStatus"),
        ("App::PropertyString","ResultJSON"),("App::PropertyString","EvaluatedUTC")):
        _add(obj,ptype,prop,"Regression",prop)
    obj.AutomotiveType="GeometryRegressionReport";obj.Reference=reference;obj.SourceObject=reference.SourceObject
    obj.RegressionStatus=result["status"];obj.ResultJSON=json.dumps(result,sort_keys=True,ensure_ascii=False)
    obj.EvaluatedUTC=result["evaluated_utc"];obj.Label="Régression %s — %s"%(reference.SourceObject.Label,result["status"]);return obj
def make_regression_suite(doc,name="GeometryRegressionSuite",label="Suite géométrique"):
    obj=doc.addObject("App::FeaturePython",name)
    for ptype,prop in (("App::PropertyString","AutomotiveType"),("App::PropertyLinkList","References"),
        ("App::PropertyString","LastRunJSON"),("App::PropertyString","SuiteStatus")):
        _add(obj,ptype,prop,"Regression",prop)
    obj.AutomotiveType="GeometryRegressionSuite";obj.References=[];obj.LastRunJSON="";obj.SuiteStatus="NOT_RUN";obj.Label=label;return obj
def add_reference_to_suite(suite,reference):
    if reference not in suite.References:suite.References=list(suite.References)+[reference]
    return suite
def run_suite(suite,**tolerances):
    results=[]
    for ref in suite.References:
        result=evaluate_reference(ref,**tolerances);results.append({"reference":ref.Name,"source":ref.SourceObject.Name,"result":result})
    statuses=[r["result"]["status"] for r in results]
    status="FAIL" if "FAIL" in statuses else ("WARN" if "WARN" in statuses else ("PASS" if results else "INCOMPLETE"))
    report={"status":status,"count":len(results),"results":results,"evaluated_utc":_utc()}
    suite.SuiteStatus=status;suite.LastRunJSON=json.dumps(report,sort_keys=True,ensure_ascii=False);return report
