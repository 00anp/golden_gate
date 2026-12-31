Option Explicit

' Always starts clean, on the Process sheet.
Private Sub Workbook_Open()
    On Error Resume Next
    ClearSession
    UpdateStatus
    wsProcess.Activate
    Me.Saved = True
End Sub

' Account data from the input file is never left in this workbook.
Private Sub Workbook_BeforeClose(Cancel As Boolean)
    On Error Resume Next
    If HasSession() Then
        ClearSession
        UpdateStatus
    End If
End Sub
