Option Explicit

' One click on a box marks or clears the row.
Private Sub Worksheet_SelectionChange(ByVal Target As Range)
    If Target.CountLarge <> 1 Then Exit Sub
    If Target.Column <> 2 Or Target.Row < REVIEW_FIRST_ROW Then Exit Sub
    If Len(CStr(Me.Cells(Target.Row, 3).Value)) = 0 Then Exit Sub
    On Error GoTo Done
    Application.EnableEvents = False
    ToggleBox Target
    Target.Offset(0, 1).Select      ' so the same box can be clicked again
    UpdateStatus
Done:
    Application.EnableEvents = True
End Sub
