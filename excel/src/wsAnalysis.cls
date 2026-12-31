Option Explicit

' One click on a box excludes or includes the prefix.
Private Sub Worksheet_SelectionChange(ByVal Target As Range)
    If Target.CountLarge <> 1 Then Exit Sub
    If Target.Column <> 2 Or Target.Row < ANALYSIS_FIRST_ROW Then Exit Sub
    If Len(CStr(Me.Cells(Target.Row, 3).Value)) = 0 Then Exit Sub
    On Error GoTo Done
    Application.EnableEvents = False
    ToggleBox Target
    Target.Offset(0, 1).Select      ' so the same box can be clicked again
    UpdateStatus
Done:
    Application.EnableEvents = True
End Sub

' The rules may have changed on the Rules sheet.
Private Sub Worksheet_Activate()
    If HasSession() Then RefreshAnalysis
End Sub
