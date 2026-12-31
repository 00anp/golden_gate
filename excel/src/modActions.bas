Option Explicit
' What each button does. This is the only module that shows messages.

Private Const APP_NAME As String = "Razo LLC"

' --- Navigation -------------------------------------------------------------

Public Sub GoProcess()
    ShowSheet wsProcess
End Sub

Public Sub GoReview()
    ShowSheet wsReview
End Sub

Public Sub GoAnalysis()
    ShowSheet wsAnalysis
End Sub

Public Sub GoRules()
    ShowSheet wsRules
End Sub

Public Sub GoTiers()
    ShowSheet wsTiers
End Sub

Public Sub GoSettings()
    ShowSheet wsSettings
End Sub

Public Sub GoHistory()
    ShowSheet wsHistory
End Sub

Public Sub GoHelp()
    ShowSheet wsHelp
End Sub

Private Sub ShowSheet(ByVal ws As Worksheet)
    ws.Activate
End Sub

' --- Process sheet ----------------------------------------------------------

Public Sub ChooseInputFile()
    Dim path As Variant
    On Error GoTo Failed
    path = Application.GetOpenFilename("Excel files (*.xlsx), *.xlsx", , "Choose the collections export")
    If VarType(path) = vbBoolean Then Exit Sub
    BeginWork "Reading the file..."
    LoadInput CStr(path)
    EndWork
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

' Reads the file and fills the Review and Analysis sheets.
Public Sub LoadInput(ByVal path As String)
    Dim data As Variant
    Dim threshold As Double
    threshold = ReadThreshold()
    data = ReadExport(path)
    If LastDataRow(data) < 2 Then Err.Raise ERR_USER, , "The input file has no data rows."
    ClearSession
    ShowReview data, threshold, "|"
    ShowAnalysis data
    wsProcess.Range(CELL_INPUT).Value = path
    wsProcess.Range(CELL_FILE_STAMP).Value = FileStamp(path)
    wsProcess.Range(RANGE_RESULT).ClearContents
    UpdateStatus
End Sub

Public Sub ChooseOutputFolder()
    Dim picker As Object
    On Error GoTo Failed
    Set picker = Application.FileDialog(4)      ' folder picker
    picker.Title = "Choose where to save the company files"
    If picker.Show = -1 Then wsProcess.Range(CELL_OUTPUT).Value = picker.SelectedItems(1)
    UpdateStatus
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

Public Sub ProcessFiles()
    Dim password As String
    Dim removed As Long
    On Error GoTo Failed
    CheckReady
    ShowMatchingRules
    removed = CountChecked(wsReview, REVIEW_FIRST_ROW)
    If CountWithoutRule() > 0 Then
        If MsgBox(CountWithoutRule() & " prefixes have no rule. Their Lump Sum % will be the same as SIF %." & vbCrLf & vbCrLf & _
                  "Continue?", vbQuestion + vbYesNo, APP_NAME) <> vbYes Then Exit Sub
    End If
    password = InputBox("Password for the company files." & vbCrLf & vbCrLf & _
                        "It is not saved in this workbook. SFTP companies get no password." & vbCrLf & _
                        "Rows marked for removal: " & removed, APP_NAME)
    If StrPtr(password) = 0 Then Exit Sub       ' Cancel
    BeginWork "Processing..."
    RunProcess password
    EndWork
    MsgBox wsProcess.Range("D20").Value & " files created in:" & vbCrLf & wsProcess.Range(CELL_RESULT_FOLDER).Value & _
           WarningText(), vbInformation, APP_NAME
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

Private Function WarningText() As String
    If Len(wsProcess.Range("D25").Value) > 0 Then WarningText = vbCrLf & vbCrLf & "Warning: " & wsProcess.Range("D25").Value
End Function

Private Sub CheckReady()
    Dim path As String
    Dim folder As String
    path = CStr(wsProcess.Range(CELL_INPUT).Value)
    folder = CStr(wsProcess.Range(CELL_OUTPUT).Value)
    If Len(path) = 0 Then Err.Raise ERR_USER, , "Choose the input file first (step 1)."
    If Len(folder) = 0 Then Err.Raise ERR_USER, , "Choose the output folder first (step 2)."
    If Len(Dir$(folder, vbDirectory)) = 0 Then Err.Raise ERR_USER, , "The output folder was not found: " & folder
    CheckUnchanged
End Sub

' The marks use row numbers, so the file must be the one that was reviewed.
Private Sub CheckUnchanged()
    Dim path As String
    path = CStr(wsProcess.Range(CELL_INPUT).Value)
    If Len(Dir$(path)) = 0 Then Err.Raise ERR_USER, , "The input file was not found: " & path
    If FileStamp(path) <> CStr(wsProcess.Range(CELL_FILE_STAMP).Value) Then
        Err.Raise ERR_USER, , "The input file changed after it was loaded. Choose it again and repeat the review."
    End If
End Sub

' Processes the loaded file with the marks on the Review and Analysis sheets.
Public Sub RunProcess(ByVal password As String)
    Dim data As Variant
    Dim keep() As Boolean
    Dim rules() As SettlementRule
    Dim tiers() As PaymentTier
    Dim ruleCount As Long
    Dim tierCount As Long
    Dim removed As Long
    Dim sftpList As String
    Dim path As String
    Dim result As RunResult

    CheckReady
    path = CStr(wsProcess.Range(CELL_INPUT).Value)
    ruleCount = ReadRules(rules)
    tierCount = ReadTiers(tiers)
    sftpList = ReadSftpList()
    data = ReadExport(path)
    removed = BuildKeep(data, MarkedRows(), ExcludedPrefixes(), keep)
    If Len(password) = 0 Then
        If NeedsPassword(data, keep, sftpList) Then Err.Raise ERR_USER, , "Enter a password. At least one company in this file needs it."
    End If
    result = RunPipeline(data, keep, rules, ruleCount, tiers, tierCount, ReadCutoff(), sftpList, password, _
                         CStr(wsProcess.Range(CELL_OUTPUT).Value))
    result.RowsRemoved = removed
    ClearSession
    ShowResult result
    AddHistory result, Mid$(path, InStrRev(path, Application.PathSeparator) + 1)
    UpdateStatus
    SaveQuietly
End Sub

Public Sub OpenOutputFolder()
    Dim folder As String
    On Error GoTo Failed
    folder = CStr(wsProcess.Range(CELL_RESULT_FOLDER).Value)
    If Len(folder) = 0 Then folder = CStr(wsProcess.Range(CELL_OUTPUT).Value)
    If Len(folder) = 0 Then Err.Raise ERR_USER, , "There is no output folder yet."
    ThisWorkbook.FollowHyperlink folder
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

Public Sub StartNewFile()
    On Error GoTo Failed
    BeginWork ""
    ClearSession
    wsProcess.Range(RANGE_RESULT).ClearContents
    UpdateStatus
    EndWork
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

' Removes the account data copied from the input file.
Public Sub ClearSession()
    ShowAllRows wsReview
    ClearTable wsReview, REVIEW_FIRST_ROW, 10
    ClearTable wsAnalysis, ANALYSIS_FIRST_ROW, 6
    wsProcess.Range(CELL_INPUT).ClearContents
    wsProcess.Range(CELL_FILE_STAMP).ClearContents
End Sub

Public Function HasSession() As Boolean
    HasSession = (Len(CStr(wsProcess.Range(CELL_FILE_STAMP).Value)) > 0)
End Function

Private Function FileStamp(ByVal path As String) As String
    FileStamp = "v" & CStr(FileDateTime(path)) & "_" & FileLen(path)
End Function

Private Sub SaveQuietly()
    On Error Resume Next
    If Not ThisWorkbook.ReadOnly And Len(ThisWorkbook.Path) > 0 Then ThisWorkbook.Save
    On Error GoTo 0
End Sub

' --- Review sheet -----------------------------------------------------------

Public Sub ApplyThreshold()
    Dim data As Variant
    Dim marks As String
    On Error GoTo Failed
    If Not HasSession() Then Err.Raise ERR_USER, , "Choose the input file first, on the Process sheet."
    BeginWork "Checking balances..."
    CheckUnchanged
    marks = MarkedRows()
    data = ReadExport(CStr(wsProcess.Range(CELL_INPUT).Value))
    ShowAllRows wsReview
    ShowReview data, ReadThreshold(), marks
    UpdateStatus
    EndWork
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

Public Sub MarkPdcPcc()
    ChangeMarks REASON_PDC, True
End Sub

Public Sub MarkPrmPpa()
    ChangeMarks REASON_PRM, True
End Sub

Public Sub MarkLowBalance()
    ChangeMarks REASON_LOW, True
End Sub

Public Sub MarkAllRows()
    ChangeMarks "", True
End Sub

Public Sub ClearMarks()
    ChangeMarks "", False
End Sub

Private Sub ChangeMarks(ByVal reason As String, ByVal checked As Boolean)
    On Error GoTo Failed
    BeginWork ""
    SetMarks reason, checked
    UpdateStatus
    EndWork
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

' --- Analysis sheet ---------------------------------------------------------

' Creates a rule for the selected prefix and opens the Rules sheet.
Public Sub AddRuleForPrefix()
    Dim customer As String
    On Error GoTo Failed
    If Not ActiveSheet Is wsAnalysis Or ActiveCell.Row < ANALYSIS_FIRST_ROW Then Err.Raise ERR_USER, , "Select a row in the list first."
    customer = SafeText(wsAnalysis.Cells(ActiveCell.Row, 3).Value)
    If Len(customer) = 0 Then Err.Raise ERR_USER, , "Select a row in the list first."
    NewRule customer
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

Public Sub RefreshAnalysis()
    On Error GoTo Failed
    BeginWork ""
    ShowMatchingRules
    UpdateStatus
    EndWork
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

' --- Rules and tiers sheets -------------------------------------------------

Public Sub AddRule()
    On Error GoTo Failed
    NewRule ""
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

Public Sub NewRule(ByVal rulePrefix As String)
    Dim r As Long
    Dim c As Long
    BeginWork ""
    wsRules.Range(CELL_SEARCH).ClearContents
    FilterRules
    r = LastUsedRow(wsRules, 2, RULES_FIRST_ROW) + 1
    wsRules.Cells(r, 2).Value = CheckedBox()
    wsRules.Cells(r, 3).Value = rulePrefix
    wsRules.Cells(r, 4).Value = 0
    wsRules.Cells(r, 5).Value = 0.45
    wsRules.Cells(r, 6).Value = 0.4
    wsRules.Cells(r, 7).Value = 0.5
    wsRules.Cells(r, 8).Value = 0.45
    For c = 9 To 13
        wsRules.Cells(r, c).Value = EmptyBox()
    Next c
    EndWork
    wsRules.Activate
    wsRules.Cells(r, 3).Select
End Sub

Public Sub DeleteRule()
    Dim r As Long
    On Error GoTo Failed
    r = ActiveCell.Row
    If r < RULES_FIRST_ROW Or r > LastUsedRow(wsRules, 2, RULES_FIRST_ROW) Then Err.Raise ERR_USER, , "Select a rule in the list first."
    If MsgBox("Delete the rule " & wsRules.Cells(r, 3).Value & "?", vbQuestion + vbYesNo, APP_NAME) <> vbYes Then Exit Sub
    wsRules.Rows(r).Delete
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

Public Sub SortRules()
    Dim lastRow As Long
    On Error GoTo Failed
    BeginWork ""
    wsRules.Range(CELL_SEARCH).ClearContents
    FilterRules
    lastRow = LastUsedRow(wsRules, 2, RULES_FIRST_ROW)
    If lastRow > RULES_FIRST_ROW Then
        wsRules.Range(wsRules.Cells(RULES_FIRST_ROW, 2), wsRules.Cells(lastRow, 16)).Sort _
            Key1:=wsRules.Cells(RULES_FIRST_ROW, 3), Order1:=xlAscending, _
            Key2:=wsRules.Cells(RULES_FIRST_ROW, 4), Order2:=xlAscending, Header:=xlNo
    End If
    EndWork
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

' Shows only the rules whose prefix contains the search text.
Public Sub FilterRules()
    Dim query As String
    Dim r As Long
    query = SafeText(wsRules.Range(CELL_SEARCH).Value)
    For r = RULES_FIRST_ROW To LastUsedRow(wsRules, 2, RULES_FIRST_ROW)
        wsRules.Rows(r).Hidden = (Len(query) > 0 And InStr(SafeText(wsRules.Cells(r, 3).Value), query) = 0)
    Next r
End Sub

Public Sub DeleteTier()
    Dim r As Long
    On Error GoTo Failed
    r = ActiveCell.Row
    If r < TIERS_FIRST_ROW Or r > LastUsedRow(wsTiers, 2, TIERS_FIRST_ROW) Then Err.Raise ERR_USER, , "Select a tier in the list first."
    If MsgBox("Delete the tier that starts at " & wsTiers.Cells(r, 2).Value & "?", vbQuestion + vbYesNo, APP_NAME) <> vbYes Then Exit Sub
    wsTiers.Rows(r).Delete
    Exit Sub
Failed:
    ReportError Err.Description
End Sub

' --- Shared -----------------------------------------------------------------

' Texts next to each step, and the counters on Review and Analysis.
Public Sub UpdateStatus()
    Dim flagged As Long
    Dim marked As Long
    Dim prefixes As Long
    Dim excluded As Long
    Dim reviewText As String
    Dim analysisText As String
    Dim processText As String
    If HasSession() Then
        flagged = LastUsedRow(wsReview, 3, REVIEW_FIRST_ROW) - REVIEW_FIRST_ROW + 1
        marked = CountChecked(wsReview, REVIEW_FIRST_ROW)
        prefixes = LastUsedRow(wsAnalysis, 3, ANALYSIS_FIRST_ROW) - ANALYSIS_FIRST_ROW + 1
        excluded = CountChecked(wsAnalysis, ANALYSIS_FIRST_ROW)
        reviewText = flagged & " flagged rows, " & marked & " marked for removal"
        analysisText = prefixes & " prefixes, " & CountWithoutRule() & " without a rule, " & excluded & " excluded"
        If Len(CStr(wsProcess.Range(CELL_OUTPUT).Value)) > 0 Then
            processText = "Ready to process"
        Else
            processText = "Choose the output folder first"
        End If
    Else
        reviewText = "Choose the input file first"
        analysisText = reviewText
        processText = reviewText
    End If
    wsProcess.Range(CELL_REVIEW_STATUS).Value = reviewText
    wsProcess.Range(CELL_ANALYSIS_STATUS).Value = analysisText
    wsProcess.Range(CELL_PROCESS_STATUS).Value = processText
    wsReview.Range("B4").Value = reviewText
    wsAnalysis.Range("B4").Value = analysisText
End Sub

Public Sub BeginWork(ByVal message As String)
    Application.ScreenUpdating = False
    Application.EnableEvents = False
    Application.DisplayAlerts = False
    If Len(message) > 0 Then Application.StatusBar = message
End Sub

Public Sub EndWork()
    Application.StatusBar = False
    Application.DisplayAlerts = True
    Application.EnableEvents = True
    Application.ScreenUpdating = True
End Sub

Public Sub ReportError(ByVal message As String)
    EndWork
    MsgBox message, vbExclamation, APP_NAME
End Sub
