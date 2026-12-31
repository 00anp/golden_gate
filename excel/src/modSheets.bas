Option Explicit
' Reads and writes the sheets of this workbook. No business rules here.

Public Const REVIEW_FIRST_ROW As Long = 10
Public Const ANALYSIS_FIRST_ROW As Long = 8
Public Const RULES_FIRST_ROW As Long = 8
Public Const TIERS_FIRST_ROW As Long = 8
Public Const SFTP_FIRST_ROW As Long = 13
Public Const HISTORY_FIRST_ROW As Long = 8

Public Const CELL_INPUT As String = "D6"
Public Const CELL_OUTPUT As String = "D8"
Public Const CELL_REVIEW_STATUS As String = "D10"
Public Const CELL_ANALYSIS_STATUS As String = "D12"
Public Const CELL_PROCESS_STATUS As String = "D14"
Public Const CELL_FILE_STAMP As String = "H6"
Public Const CELL_RESULT_FOLDER As String = "D24"
Public Const RANGE_RESULT As String = "D17:D25"
Public Const CELL_THRESHOLD As String = "E5"
Public Const CELL_SEARCH As String = "D5"
Public Const CELL_CUTOFF As String = "D6"

Public Const REASON_PDC As String = "PDC / PCC"
Public Const REASON_PRM As String = "PRM / PPA"
Public Const REASON_LOW As String = "Low balance"

Public Function CheckedBox() As String
    CheckedBox = ChrW$(9745)
End Function

Public Function EmptyBox() As String
    EmptyBox = ChrW$(9744)
End Function

Public Function IsChecked(ByVal value As Variant) As Boolean
    If VarType(value) = vbString Then IsChecked = (value = CheckedBox())
End Function

Public Sub ToggleBox(ByVal cell As Range)
    If IsChecked(cell.Value) Then cell.Value = EmptyBox() Else cell.Value = CheckedBox()
End Sub

' Last row with a value in the column, or firstRow - 1. End(xlUp) is not used
' because it skips rows hidden by a filter.
Public Function LastUsedRow(ByVal ws As Worksheet, ByVal col As Long, ByVal firstRow As Long) As Long
    Dim values As Variant
    Dim lastRow As Long
    Dim r As Long
    LastUsedRow = firstRow - 1
    lastRow = ws.UsedRange.Row + ws.UsedRange.Rows.Count - 1
    If lastRow < firstRow Then Exit Function
    values = ws.Range(ws.Cells(firstRow, col), ws.Cells(lastRow + 1, col)).Value2  ' two cells or more: always an array
    For r = UBound(values, 1) To 1 Step -1
        If Not IsEmpty(values(r, 1)) Then
            LastUsedRow = firstRow + r - 1
            Exit Function
        End If
    Next r
End Function

' --- Settings ---------------------------------------------------------------

Private Function NumberIn(ByVal cell As Range, ByVal label As String) As Double
    Dim value As Variant
    value = cell.Value2
    If IsEmpty(value) Then Exit Function
    If VarType(value) <> vbDouble Then
        Err.Raise ERR_USER, , label & " must be a number (sheet " & cell.Worksheet.Name & ", cell " & cell.Address(False, False) & ")."
    End If
    NumberIn = value
End Function

Private Function PercentIn(ByVal cell As Range, ByVal label As String) As Double
    PercentIn = NumberIn(cell, label)
    If PercentIn < 0 Or PercentIn > 1 Then
        Err.Raise ERR_USER, , label & " must be between 0 and 1, for example 0.45 (sheet " & cell.Worksheet.Name & ", cell " & cell.Address(False, False) & ")."
    End If
End Function

Public Function ReadCutoff() As Double
    ReadCutoff = PercentIn(wsSettings.Range(CELL_CUTOFF), "SIF cutoff")
End Function

Public Function ReadThreshold() As Double
    ReadThreshold = NumberIn(wsReview.Range(CELL_THRESHOLD), "Low balance threshold")
    If ReadThreshold < 0 Then Err.Raise ERR_USER, , "The low balance threshold cannot be negative."
End Function

' Companies delivered by SFTP, as "|ACME|OTHER|".
Public Function ReadSftpList() As String
    Dim r As Long
    Dim company As String
    ReadSftpList = "|"
    For r = SFTP_FIRST_ROW To LastUsedRow(wsSettings, 3, SFTP_FIRST_ROW)
        company = SafeText(wsSettings.Cells(r, 3).Value)
        If Len(company) > 0 Then ReadSftpList = ReadSftpList & company & "|"
    Next r
End Function

' --- Rules and tiers --------------------------------------------------------

Public Function ReadRules(ByRef rules() As SettlementRule) As Long
    Dim ws As Worksheet
    Dim r As Long
    Dim total As Long
    Dim lastRow As Long
    Set ws = wsRules
    lastRow = ws.UsedRange.Row + ws.UsedRange.Rows.Count - 1
    If lastRow < RULES_FIRST_ROW Then lastRow = RULES_FIRST_ROW
    ReDim rules(1 To lastRow - RULES_FIRST_ROW + 1)
    For r = RULES_FIRST_ROW To lastRow
        If Len(SafeText(ws.Cells(r, 3).Value)) > 0 Then
            total = total + 1
            ReadRule r, rules(total)
        ElseIf Not IsEmpty(ws.Cells(r, 4).Value) Or Not IsEmpty(ws.Cells(r, 5).Value) Then
            Err.Raise ERR_USER, , "The rule in row " & r & " of the Rules sheet has no prefix."
        End If
    Next r
    ReadRules = total
End Function

Private Sub ReadRule(ByVal r As Long, ByRef rule As SettlementRule)
    Dim ws As Worksheet
    Set ws = wsRules
    rule.Enabled = IsChecked(ws.Cells(r, 2).Value)
    rule.Prefix = SafeText(ws.Cells(r, 3).Value)
    rule.BalanceThreshold = NumberIn(ws.Cells(r, 4), "Threshold")
    rule.SifHigh = PercentIn(ws.Cells(r, 5), "SIF High")
    rule.LumpHigh = PercentIn(ws.Cells(r, 6), "Lump Sum High")
    rule.SifLow = PercentIn(ws.Cells(r, 7), "SIF Low")
    rule.LumpLow = PercentIn(ws.Cells(r, 8), "Lump Sum Low")
    rule.MarkPrelit = IsChecked(ws.Cells(r, 9).Value)
    rule.MarkPrechargeOff = IsChecked(ws.Cells(r, 10).Value)
    rule.CopySifToLump = IsChecked(ws.Cells(r, 11).Value)
    rule.OnlyAboveCutoff = IsChecked(ws.Cells(r, 12).Value)
    rule.KeepBelowCutoff = IsChecked(ws.Cells(r, 13).Value)
    rule.ReviewColumn = ColumnNumber(ws.Cells(r, 14))
    rule.ReviewValue = Trim$(CStr(ws.Cells(r, 15).Value))
End Sub

' "AF" or 32 becomes 32. Empty is 0.
Private Function ColumnNumber(ByVal cell As Range) As Long
    Dim text As String
    Dim i As Long
    Dim ch As String
    text = SafeText(cell.Value)
    If Len(text) = 0 Then Exit Function
    If text Like "#" Or text Like "##" Then
        ColumnNumber = CLng(text)
    ElseIf Len(text) <= 2 Then
        For i = 1 To Len(text)
            ch = Mid$(text, i, 1)
            If ch < "A" Or ch > "Z" Then
                ColumnNumber = 0
                Exit For
            End If
            ColumnNumber = ColumnNumber * 26 + Asc(ch) - 64
        Next i
    End If
    If ColumnNumber < 1 Or ColumnNumber > LAST_COL Then
        Err.Raise ERR_USER, , "Review Column must be a column from A to AQ (sheet Rules, cell " & cell.Address(False, False) & ")."
    End If
End Function

Public Function ReadTiers(ByRef tiers() As PaymentTier) As Long
    Dim ws As Worksheet
    Dim r As Long
    Dim total As Long
    Dim lastRow As Long
    Set ws = wsTiers
    lastRow = LastUsedRow(ws, 2, TIERS_FIRST_ROW)
    If lastRow < TIERS_FIRST_ROW Then Err.Raise ERR_USER, , "Add at least one payment tier on the Payment Tiers sheet."
    ReDim tiers(1 To lastRow - TIERS_FIRST_ROW + 1)
    For r = TIERS_FIRST_ROW To lastRow
        If Not IsEmpty(ws.Cells(r, 2).Value) Then
            total = total + 1
            ReadTier r, tiers(total)
        End If
    Next r
    ReadTiers = total
End Function

Private Sub ReadTier(ByVal r As Long, ByRef tier As PaymentTier)
    Dim upper As String
    Dim ws As Worksheet
    Set ws = wsTiers
    tier.MinSettlement = NumberIn(ws.Cells(r, 2), "Min Settlement")
    upper = SafeText(ws.Cells(r, 3).Value)
    tier.NoUpperLimit = (Len(upper) = 0)
    If Len(upper) > 0 Then
        tier.MaxSettlement = NumberIn(ws.Cells(r, 3), "Max Settlement")
        If tier.MaxSettlement < tier.MinSettlement Then
            Err.Raise ERR_USER, , "Max Settlement is lower than Min Settlement in row " & r & " of the Payment Tiers sheet."
        End If
    End If
    tier.MinPayment = NumberIn(ws.Cells(r, 4), "Min Payment")
    tier.MaxTerm = NumberIn(ws.Cells(r, 5), "Max Term")
    tier.MaxTermLpl = NumberIn(ws.Cells(r, 6), "Max Term LPL")
End Sub

' --- Review -----------------------------------------------------------------

' Removes any active filter. ShowAllData fails when there is none.
Public Sub ShowAllRows(ByVal ws As Worksheet)
    On Error Resume Next
    ws.ShowAllData
    On Error GoTo 0
End Sub

Public Sub ClearTable(ByVal ws As Worksheet, ByVal firstRow As Long, ByVal lastCol As Long)
    Dim lastRow As Long
    lastRow = ws.UsedRange.Row + ws.UsedRange.Rows.Count - 1
    If lastRow < firstRow Then Exit Sub
    ws.Range(ws.Cells(firstRow, 2), ws.Cells(lastRow, lastCol)).ClearContents
End Sub

' Lists each flagged row once. oldMarks are the rows already marked ("|5|9|").
Public Function ShowReview(ByRef data As Variant, ByVal threshold As Double, ByVal oldMarks As String) As Long
    Dim out() As Variant
    Dim r As Long
    Dim total As Long
    Dim reason As String
    Dim status As String
    ReDim out(1 To UBound(data, 1), 1 To 9)
    For r = 2 To UBound(data, 1)
        If Not IsBlankRow(data, r) Then
            status = SafeText(data(r, COL_STATUS))
            reason = ""
            If IsPdcPcc(status) Then reason = REASON_PDC
            If IsRecentPrmPpa(status, data(r, COL_LAST_PAID), data(r, COL_NSF_DATE), Date) Then reason = REASON_PRM
            If SafeNumber(data(r, COL_BALANCE)) < threshold Then
                If Len(reason) > 0 Then reason = reason & ", "
                reason = reason & REASON_LOW
            End If
            If Len(reason) > 0 Then
                total = total + 1
                If InStr(oldMarks, "|" & r & "|") > 0 Then out(total, 1) = CheckedBox() Else out(total, 1) = EmptyBox()
                out(total, 2) = r
                out(total, 3) = reason
                out(total, 4) = SafeText(data(r, COL_COMPANY))
                out(total, 5) = status
                out(total, 6) = SafeNumber(data(r, COL_BALANCE))
                out(total, 7) = SafeText(data(r, COL_CUSTOMER))
                out(total, 8) = DateText(data(r, COL_LAST_PAID))
                out(total, 9) = DateText(data(r, COL_NSF_DATE))
            End If
        End If
    Next r
    ClearTable wsReview, REVIEW_FIRST_ROW, 10
    If total > 0 Then
        wsReview.Range(wsReview.Cells(REVIEW_FIRST_ROW, 2), wsReview.Cells(REVIEW_FIRST_ROW + total - 1, 10)).Value = out
    End If
    ShowReview = total
End Function

Private Function DateText(ByVal value As Variant) As String
    If VarType(value) = vbDate Then DateText = Format$(value, "yyyy-mm-dd") Else DateText = SafeText(value)
End Function

' Marked rows as "|5|9|". Reads the row numbers from the sheet, so sorting or
' filtering the list does not matter.
Public Function MarkedRows() As String
    Dim r As Long
    MarkedRows = "|"
    For r = REVIEW_FIRST_ROW To LastUsedRow(wsReview, 3, REVIEW_FIRST_ROW)
        If IsChecked(wsReview.Cells(r, 2).Value) Then MarkedRows = MarkedRows & wsReview.Cells(r, 3).Value & "|"
    Next r
End Function

' Checks or clears the rows whose reason contains the text ("" = all). Rows
' hidden by a filter are not changed.
Public Sub SetMarks(ByVal reason As String, ByVal checked As Boolean)
    Dim r As Long
    Dim lastRow As Long
    Dim box As String
    If checked Then box = CheckedBox() Else box = EmptyBox()
    lastRow = LastUsedRow(wsReview, 3, REVIEW_FIRST_ROW)
    For r = REVIEW_FIRST_ROW To lastRow
        If wsReview.Rows(r).Hidden Then
            ' not shown: leave it as it is
        ElseIf Len(reason) = 0 Then
            wsReview.Cells(r, 2).Value = box
        ElseIf InStr(wsReview.Cells(r, 4).Value, reason) > 0 Then
            wsReview.Cells(r, 2).Value = box
        End If
    Next r
End Sub

Public Function CountChecked(ByVal ws As Worksheet, ByVal firstRow As Long) As Long
    Dim r As Long
    For r = firstRow To LastUsedRow(ws, 3, firstRow)
        If IsChecked(ws.Cells(r, 2).Value) Then CountChecked = CountChecked + 1
    Next r
End Function

' --- Analysis ---------------------------------------------------------------

Public Function ShowAnalysis(ByRef data As Variant) As Long
    Dim names() As String
    Dim counts() As Long
    Dim out() As Variant
    Dim r As Long
    Dim i As Long
    Dim total As Long
    Dim customer As String
    ReDim names(1 To UBound(data, 1))
    ReDim counts(1 To UBound(data, 1))
    For r = 2 To UBound(data, 1)
        customer = SafeText(data(r, COL_CUSTOMER))
        If Len(customer) > 0 Then
            For i = 1 To total
                If names(i) = customer Then Exit For
            Next i
            If i > total Then
                total = i
                names(i) = customer
            End If
            counts(i) = counts(i) + 1
        End If
    Next r
    ClearTable wsAnalysis, ANALYSIS_FIRST_ROW, 6
    If total > 0 Then
        ReDim out(1 To total, 1 To 3)
        For i = 1 To total
            out(i, 1) = EmptyBox()
            out(i, 2) = names(i)
            out(i, 3) = counts(i)
        Next i
        wsAnalysis.Range(wsAnalysis.Cells(ANALYSIS_FIRST_ROW, 2), wsAnalysis.Cells(ANALYSIS_FIRST_ROW + total - 1, 4)).Value = out
        ShowMatchingRules
        ' Prefixes without a rule first, then the most frequent ones.
        wsAnalysis.Range(wsAnalysis.Cells(ANALYSIS_FIRST_ROW, 2), wsAnalysis.Cells(ANALYSIS_FIRST_ROW + total - 1, 6)).Sort _
            Key1:=wsAnalysis.Cells(ANALYSIS_FIRST_ROW, 6), Order1:=xlDescending, _
            Key2:=wsAnalysis.Cells(ANALYSIS_FIRST_ROW, 4), Order2:=xlDescending, Header:=xlNo
    End If
    ShowAnalysis = total
End Function

' Fills the Rule and Status columns with the rules as they are now.
Public Sub ShowMatchingRules()
    Dim rules() As SettlementRule
    Dim ruleCount As Long
    Dim index As Long
    Dim r As Long
    ruleCount = ReadRules(rules)
    For r = ANALYSIS_FIRST_ROW To LastUsedRow(wsAnalysis, 3, ANALYSIS_FIRST_ROW)
        index = SelectRule(rules, ruleCount, SafeText(wsAnalysis.Cells(r, 3).Value), 0)
        If index > 0 Then
            wsAnalysis.Cells(r, 5).Value = rules(index).Prefix
            wsAnalysis.Cells(r, 6).Value = "Has rule"
        Else
            wsAnalysis.Cells(r, 5).Value = ""
            wsAnalysis.Cells(r, 6).Value = "No rule"
        End If
    Next r
End Sub

Public Function CountWithoutRule() As Long
    Dim r As Long
    For r = ANALYSIS_FIRST_ROW To LastUsedRow(wsAnalysis, 3, ANALYSIS_FIRST_ROW)
        If wsAnalysis.Cells(r, 6).Value = "No rule" Then CountWithoutRule = CountWithoutRule + 1
    Next r
End Function

' Excluded prefixes as "|VIL1|CKS|".
Public Function ExcludedPrefixes() As String
    Dim r As Long
    ExcludedPrefixes = "|"
    For r = ANALYSIS_FIRST_ROW To LastUsedRow(wsAnalysis, 3, ANALYSIS_FIRST_ROW)
        If IsChecked(wsAnalysis.Cells(r, 2).Value) Then
            ExcludedPrefixes = ExcludedPrefixes & SafeText(wsAnalysis.Cells(r, 3).Value) & "|"
        End If
    Next r
End Function

' --- Which rows stay --------------------------------------------------------

' keep(r) is False for marked rows, excluded prefixes and blank rows.
' Returns how many data rows were removed.
Public Function BuildKeep(ByRef data As Variant, ByVal marked As String, ByVal excluded As String, _
                          ByRef keep() As Boolean) As Long
    Dim r As Long
    Dim customer As String
    ReDim keep(1 To UBound(data, 1))
    For r = 2 To UBound(data, 1)
        If Not IsBlankRow(data, r) Then
            customer = SafeText(data(r, COL_CUSTOMER))
            keep(r) = (InStr(marked, "|" & r & "|") = 0)
            If Len(customer) > 0 And InStr(excluded, "|" & customer & "|") > 0 Then keep(r) = False
            If Not keep(r) Then BuildKeep = BuildKeep + 1
        End If
    Next r
End Function

' --- Result and history -----------------------------------------------------

Public Sub ShowResult(ByRef result As RunResult)
    With wsProcess
        .Range("D17").Value = "Done"
        .Range("D18").Value = result.TotalRows
        .Range("D19").Value = result.RowsRemoved
        .Range("D20").Value = result.FilesCreated
        .Range("D21").Value = result.Companies
        .Range("D22").Value = result.RulesApplied
        .Range("D23").Value = Format$(result.Seconds, "0.0") & " seconds"
        .Range(CELL_RESULT_FOLDER).Value = result.OutputFolder
        .Range("D25").Value = result.Warnings
    End With
End Sub

Public Sub AddHistory(ByRef result As RunResult, ByVal sourceFile As String)
    Dim r As Long
    r = LastUsedRow(wsHistory, 2, HISTORY_FIRST_ROW) + 1
    wsHistory.Cells(r, 2).Value = Format$(Now, "yyyy-mm-dd") & " " & Format$(Hour(Now), "00") & ":" & Format$(Minute(Now), "00")
    wsHistory.Cells(r, 3).Value = Application.UserName
    wsHistory.Cells(r, 4).Value = sourceFile
    wsHistory.Cells(r, 5).Value = result.TotalRows
    wsHistory.Cells(r, 6).Value = result.RowsRemoved
    wsHistory.Cells(r, 7).Value = result.FilesCreated
    wsHistory.Cells(r, 8).Value = result.Companies
    wsHistory.Cells(r, 9).Value = result.RulesApplied
End Sub
