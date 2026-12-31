Option Explicit

' Double-click a box to switch it. A single click is not enough here, so a
' rule is never changed by accident.
Private Sub Worksheet_BeforeDoubleClick(ByVal Target As Range, Cancel As Boolean)
    If Target.Row < RULES_FIRST_ROW Then Exit Sub
    If Target.Column <> 2 And (Target.Column < 9 Or Target.Column > 13) Then Exit Sub
    If Len(CStr(Me.Cells(Target.Row, 2).Value)) = 0 Then Exit Sub
    Cancel = True
    ToggleBox Target.Cells(1, 1)
End Sub

Private Sub Worksheet_Change(ByVal Target As Range)
    If Target.Address(False, False) = CELL_SEARCH Then FilterRules
End Sub
