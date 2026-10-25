' Essai hors CATIA de ExportKnowledge.CATScript : un faux modele (memes noms de types que l'automatisation CATIA) est fourni a la macro,
' qui ecrit son JSON ; le test Python relit ce fichier. Usage : cscript //nologo mock_harness.vbs <dossier de sortie>


Class StrParam
    Public Name, Value, ReadOnly, Hidden, Comment, Values
    Public Function ValueAsString()
        ValueAsString = CStr(Value)
    End Function
End Class

Class RealParam
    Public Name, Value, ReadOnly, Hidden, Comment
    Public Function ValueAsString()
        ValueAsString = CStr(Value)
    End Function
End Class

Class Length
    Public Name, Value, ReadOnly, Hidden, Comment
    Public Function ValueAsString()
        ValueAsString = CStr(Value) & "mm"
    End Function
End Class

Class Coll
    Public Items
    Public Property Get Count()
        Count = UBound(Items) + 1
    End Property
    Public Function Item(k)
        Set Item = Items(k - 1)
    End Function
End Class

Class ParameterSet
    Public Name, DirectParameters, ParameterSets
End Class

Class Parameters
    Public RootParameterSet, Owned
    Public Function SubList(f, recursively)
        If f.Name = "Pad.1" Then
            Set SubList = Owned
        Else
            Set SubList = MakeColl(Array())
        End If
    End Function
End Class

Class Formula
    Public Name, Value, Comment, Parameter
End Class

Class Rule
    Public Name, Value, Comment
End Class

Class Check
    Public Name, Value, Comment
End Class

Class HSetOfRelations
    Public Name, Comment, Kids
    Public Property Get Count()
        Count = Kids.Count
    End Property
    Public Function Item(k)
        Set Item = Kids.Item(k)
    End Function
End Class

Class DesignTable
    Public Name, Comment, FilePath, Configurations, ActiveConfiguration
End Class

Class Config
    Public Name
End Class

Class Relations
    Public All
    Public Property Get Count()
        Count = All.Count
    End Property
    Public Function Item(k)
        Set Item = All.Item(k)
    End Function
End Class


Class Reference
    Public DisplayName, X, Y, Z
End Class

Class Measurable
    Public Target, Length, Area, Radius
    Public Sub GetPoint(a)
        a(0) = Target.X
        a(1) = Target.Y
        a(2) = Target.Z
    End Sub
    Public Sub GetCOG(a)
        a(0) = Target.X
        a(1) = Target.Y
        a(2) = Target.Z
    End Sub
    Public Sub GetDirection(a)
        a(0) = 1
        a(1) = 0
        a(2) = 0
    End Sub
End Class

Class SPAWorkbench
    Public Function GetMeasurable(ref)
        Dim m
        Set m = New Measurable
        Set m.Target = ref
        m.Length = 12.5
        Set GetMeasurable = m
    End Function
End Class

Class AxisSystem
    Public Name
    Public Sub GetOrigin(a)
        a(0) = 10
        a(1) = 20
        a(2) = 30
    End Sub
    Public Sub GetXAxis(a)
        a(0) = 1
        a(1) = 0
        a(2) = 0
    End Sub
    Public Sub GetYAxis(a)
        a(0) = 0
        a(1) = 1
        a(2) = 0
    End Sub
    Public Sub GetZAxis(a)
        a(0) = 0
        a(1) = 0
        a(2) = 1
    End Sub
End Class

Class ProductPosition
    Public Sub GetComponents(a)
        Dim i
        For i = 0 To 11
            a(i) = 0
        Next
        a(0) = 1
        a(4) = 1
        a(8) = 1
        a(9) = 100
        a(10) = 200
        a(11) = 300
    End Sub
End Class

Class Product
    Public Name, PartNumber, Products, ReferenceProduct, Position, Parent
End Class

Class ProductDocument
    Public Name, FullName, Product
End Class

Class Spline2D
    Public Name, StartPoint, EndPoint, Construction, Degree
    Public Sub GetPointAtParam(s, a)
        Dim t
        t = s / 23.7
        If t > 1 Then t = 1
        a(0) = StartPoint.X + t * (EndPoint.X - StartPoint.X)
        a(1) = StartPoint.Y + t * (EndPoint.Y - StartPoint.Y)
    End Sub
End Class

Class Curve2D
    Public Name, StartPoint, EndPoint, Construction, Degree, Poles
    Public Property Get ControlPointsCount()
        ControlPointsCount = UBound(Poles) + 1
    End Property
    Public Sub GetControlPoint(i, a)
        a(0) = Poles(i - 1)(0)
        a(1) = Poles(i - 1)(1)
        a(2) = 1
    End Sub
End Class

Class Point2D
    Public Name, X, Y, Construction
    Public Sub GetCoordinates(a)
        a(0) = X
        a(1) = Y
    End Sub
End Class

Class Line2D
    Public Name, StartPoint, EndPoint, Construction
End Class

Class Circle2D
    Public Name, CenterPoint, Radius, Construction, StartAngle, EndAngle, StartPoint, EndPoint
End Class

Class Constraint
    Public Name, Dimension, FirstElement, SecondElement, KindValue, ModeValue
    Public Property Get [Type]()
        [Type] = KindValue
    End Property
    Public Property Get Mode()
        Mode = ModeValue
    End Property
End Class

Class Sketch
    Public Name, Support, GeometricElements, Constraints, Activity
    Public Sub GetAbsoluteAxisData(a)
        a(0) = 100
        a(1) = 0
        a(2) = 50
        a(3) = 1
        a(4) = 0
        a(5) = 0
        a(6) = 0
        a(7) = 0
        a(8) = 1
    End Sub
End Class

Class Pad
    Public Name, Sketch, Activity, Comment
End Class

Class HybridShapePointCoord
    Public Name, Comment, Activity, X, Y, Z
    Public Sub GetCoordinates(a)
        a(0) = X
        a(1) = Y
        a(2) = Z
    End Sub
End Class

Class HybridShapeLinePtPt
    Public Name, Comment, Activity, Point1, Point2
End Class

Class HybridBody
    Public Name, HybridShapes, HybridSketches, HybridBodies
End Class

Class Body
    Public Name, Shapes, Sketches, HybridBodies
End Class

Class Part
    Public Parameters, Relations, HybridBodies, Bodies, AxisSystems
    Public Function CreateReferenceFromObject(o)
        Set CreateReferenceFromObject = o
    End Function
End Class

Class PartDocument
    Public Name, FullName, Part
    Public Function GetWorkbench(n)
        Set GetWorkbench = New SPAWorkbench
    End Function
End Class

Class SystemConfiguration
    Public Version, Release, ServicePack
End Class

Class CatiaApp
    Public ActiveDocument, SystemConfiguration
End Class

Function MakeColl(arr)
    Dim c
    Set c = New Coll
    c.Items = arr
    Set MakeColl = c
End Function

Function MakeStr(n, v)
    Dim p
    Set p = New StrParam
    p.Name = n
    p.Value = v
    p.ReadOnly = False
    p.Hidden = False
    p.Comment = ""
    Set MakeStr = p
End Function

Dim fso, text, macro, outDir, doc, thePart, params, root, sub1, rels, f1, rule1, chk, setRel, p, rp, ln, kids, conf

Set fso = CreateObject("Scripting.FileSystemObject")
outDir = WScript.Arguments(0)

' --- faux modele d'apres l'arbre des captures ---------------------------------------------------------------------------
Set sub1 = New ParameterSet
sub1.Name = "Dimensions_mannequin"
Set rp = New RealParam
rp.Name = "DV_Oeil_Tete"
rp.Value = 114
rp.ReadOnly = False
rp.Hidden = False
rp.Comment = "distance verticale"
Set ln = New Length
ln.Name = "placement_origine"
ln.Value = 6000
ln.ReadOnly = False
ln.Hidden = False
ln.Comment = ""
Set sub1.DirectParameters = MakeColl(Array(rp, ln))
Set sub1.ParameterSets = MakeColl(Array())

Set root = New ParameterSet
root.Name = "Parametres"
Set p = MakeStr("type_de_mannequin", "H50")
p.Values = Array("H50", "H95", "H05", "F05", "SAE")
Set root.DirectParameters = MakeColl(Array(MakeStr("Numero_piece", "noname"), p, MakeStr("Cinematique", "Libre_Talon_cheville"), MakeStr("Controle_des_mains", "automatique"), MakeStr("Extrusion", "vrai")))
Set root.ParameterSets = MakeColl(Array(sub1))
Set params = New Parameters
Set params.RootParameterSet = root

Set f1 = New Formula
f1.Name = "Formule.1"
f1.Value = "DV_Oeil_Tete = 114mm" & vbLf & "avec saut de ligne et ""guillemets"""
f1.Comment = "formule de test"
Set f1.Parameter = rp
Set rule1 = New Rule
rule1.Name = "Regle.1"
rule1.Value = "if type_de_mannequin == ""H95""" & vbLf & "{" & vbLf & "}"
Set chk = New Check
chk.Name = "Controle_geometrie"
chk.Value = "DV_Oeil_Tete > 0mm"
Set setRel = New HSetOfRelations
setRel.Name = "Relations_de_confort"
setRel.Comment = ""
Set setRel.Kids = MakeColl(Array(rule1, chk))
Dim dt, cfgA, cfgB
Set cfgA = New Config
cfgA.Name = "H50"
Set cfgB = New Config
cfgB.Name = "H95"
Set dt = New DesignTable
dt.Name = "Dimensions_mannequin"
dt.Comment = ""
dt.FilePath = "C:\data\Dimensions_mannequin.xls"
Set dt.Configurations = MakeColl(Array(cfgA, cfgB))
dt.ActiveConfiguration = "H95"
Set rels = New Relations
Set rels.All = MakeColl(Array(f1, setRel, dt))


' --- arbre de construction : ensemble "constructions" > "H50" (ligne, point) ; corps "PartBody" (esquisse + extrusion) -----------
Dim hbRoot, hbSub, hbs, pt1, ln1, bodyMain, sk1, pad1, ref1, p0, p1, c1, cst1, dimLen, lenParam
Set pt1 = New HybridShapePointCoord
pt1.Name = "PT_HX"
pt1.Comment = "point H"
pt1.Activity = True
pt1.X = 12
pt1.Y = 0
pt1.Z = -34.5
Set ln1 = New HybridShapeLinePtPt
ln1.Name = "Ligne_buste"
ln1.Comment = ""
ln1.Activity = True
Set ref1 = New Reference
ref1.DisplayName = "Point.1"
Set ln1.Point1 = ref1

Set hbSub = New HybridBody
hbSub.Name = "H50"
Set hbSub.HybridShapes = MakeColl(Array(pt1, ln1))
Set hbSub.HybridSketches = MakeColl(Array())
Set hbSub.HybridBodies = MakeColl(Array())
Set hbRoot = New HybridBody
hbRoot.Name = "constructions"
Set hbRoot.HybridShapes = MakeColl(Array())
Set hbRoot.HybridSketches = MakeColl(Array())
Set hbRoot.HybridBodies = MakeColl(Array(hbSub))

Set p0 = New Point2D
p0.Name = "Point.1"
p0.X = 0
p0.Y = 0
p0.Construction = False
Set p1 = New Point2D
p1.Name = "Point.2"
p1.X = 10.5
p1.Y = 20
p1.Construction = False
Set c1 = New Line2D
c1.Name = "Ligne.1"
Set c1.StartPoint = p0
Set c1.EndPoint = p1
c1.Construction = True
Dim arc1, nb1, ax1
Set arc1 = New Circle2D
arc1.Name = "Arc.1"
Set arc1.CenterPoint = p0
arc1.Radius = 5
arc1.Construction = False
arc1.StartAngle = 0
arc1.EndAngle = 1.5707963
Set arc1.StartPoint = p1
Set arc1.EndPoint = p0
Set nb1 = New Curve2D
nb1.Name = "Nurbs.1"
Set nb1.StartPoint = p0
Set nb1.EndPoint = p1
nb1.Construction = False
nb1.Degree = 3
nb1.Poles = Array(Array(0, 0), Array(3, 8), Array(7, 12), Array(10.5, 20))
Set lenParam = New Length
lenParam.Name = "Longueur"
lenParam.Value = 20
Set cst1 = New Constraint
cst1.Name = "Contrainte.1"
cst1.KindValue = 1
cst1.ModeValue = 0
Set cst1.Dimension = lenParam
Set cst1.FirstElement = ref1
Set sk1 = New Sketch
sk1.Name = "Esquisse.1"
Set sk1.Support = ref1
Dim sp1
Set sp1 = New Spline2D
sp1.Name = "Spline.1"
Set sp1.StartPoint = p0
Set sp1.EndPoint = p1
sp1.Construction = False
sp1.Degree = 3
Set sk1.GeometricElements = MakeColl(Array(p0, p1, c1, arc1, nb1, sp1))
Set sk1.Constraints = MakeColl(Array(cst1))
sk1.Activity = True
Set pad1 = New Pad
pad1.Name = "Pad.1"
Set pad1.Sketch = sk1
pad1.Activity = True
pad1.Comment = ""
Set bodyMain = New Body
bodyMain.Name = "PartBody"
Set bodyMain.Shapes = MakeColl(Array(pad1))
Set bodyMain.Sketches = MakeColl(Array(sk1))
Set bodyMain.HybridBodies = MakeColl(Array())

Set thePart = New Part
Set thePart.Parameters = params
Set thePart.Relations = rels
Set thePart.HybridBodies = MakeColl(Array(hbRoot))
Set thePart.Bodies = MakeColl(Array(bodyMain))
Set ax1 = New AxisSystem
ax1.Name = "Repere.1"
Set thePart.AxisSystems = MakeColl(Array(ax1))
Set params.Owned = MakeColl(Array(lenParam))
Set doc = New PartDocument
doc.Name = "mannequin_test.CATPart"
doc.FullName = outDir & "\mannequin_test.CATPart"
Set doc.Part = thePart
Set conf = New SystemConfiguration
conf.Version = 5
conf.Release = 21
conf.ServicePack = 3
Dim CATIA, prodDoc, rootProd, childProd, refProd
Set CATIA = New CatiaApp
Set CATIA.ActiveDocument = doc
If WScript.Arguments.Count > 2 Then
    ' mode CATProduct : un produit racine, une instance de la piece ci-dessus
    Set refProd = New Product
    Set refProd.Parent = doc
    Set childProd = New Product
    childProd.Name = "mannequin.1"
    childProd.PartNumber = "M000308168"
    Set childProd.Products = MakeColl(Array())
    Set childProd.ReferenceProduct = refProd
    Set childProd.Position = New ProductPosition
    Set rootProd = New Product
    rootProd.Name = "Assemblage"
    Set rootProd.Products = MakeColl(Array(childProd))
    Set prodDoc = New ProductDocument
    prodDoc.Name = "assemblage.CATProduct"
    prodDoc.FullName = outDir & "\assemblage.CATProduct"
    Set prodDoc.Product = rootProd
    Set CATIA.ActiveDocument = prodDoc
End If
Set CATIA.SystemConfiguration = conf

' --- la macro ---------------------------------------------------------------------------------------------------------
text = fso.OpenTextFile(WScript.Arguments(1), 1, False, 0).ReadAll
text = Mid(text, InStr(text, vbLf) + 1)            ' retire la ligne Language="VBSCRIPT"
ExecuteGlobal text
gQuiet = True
CATMain
WScript.Echo "ok"
