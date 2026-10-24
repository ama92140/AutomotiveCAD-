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
    Public RootParameterSet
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

Class Relations
    Public All
    Public Property Get Count()
        Count = All.Count
    End Property
    Public Function Item(k)
        Set Item = All.Item(k)
    End Function
End Class

Class Part
    Public Parameters, Relations
End Class

Class PartDocument
    Public Name, FullName, Part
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
Set rels = New Relations
Set rels.All = MakeColl(Array(f1, setRel))

Set thePart = New Part
Set thePart.Parameters = params
Set thePart.Relations = rels
Set doc = New PartDocument
doc.Name = "mannequin_test.CATPart"
doc.FullName = outDir & "\mannequin_test.CATPart"
Set doc.Part = thePart
Set conf = New SystemConfiguration
conf.Version = 5
conf.Release = 21
conf.ServicePack = 3
Dim CATIA
Set CATIA = New CatiaApp
Set CATIA.ActiveDocument = doc
Set CATIA.SystemConfiguration = conf

' --- la macro ---------------------------------------------------------------------------------------------------------
text = fso.OpenTextFile(WScript.Arguments(1), 1, False, 0).ReadAll
text = Mid(text, InStr(text, vbLf) + 1)            ' retire la ligne Language="VBSCRIPT"
ExecuteGlobal text
gQuiet = True
CATMain
WScript.Echo "ok"
