Option Explicit
' Reads the export, applies the rules and writes one file per company.
' Nothing here shows messages: problems are raised as errors and the
' buttons in modActions display them.

Public Const COL_COMPANY As Long = 1        ' A
Public Const COL_REFERENCE As Long = 2      ' B
Public Const COL_BALANCE As Long = 12       ' L
Public Const COL_STATUS As Long = 13        ' M, replaced by Settlement
Public Const COL_SETTLEMENT As Long = 13    ' M
Public Const COL_MIN_PAYMENT As Long = 14   ' N
Public Const COL_MAX_TERM As Long = 15      ' O
Public Const COL_CUSTOMER As Long = 17      ' Q
Public Const COL_SECOND_ACCOUNT As Long = 18 ' R
Public Const COL_LAST_PAID As Long = 20     ' T
Public Const COL_NSF_DATE As Long = 24      ' X
Public Const COL_SIF As Long = 26           ' Z
Public Const COL_OPEN_DATE As Long = 30     ' AD
Public Const COL_PREVIOUS_CREDITOR As Long = 31 ' AE
Public Const COL_LUMP_PCT As Long = 37      ' AK
Public Const COL_LUMP_SUM As Long = 38      ' AL
Public Const COL_PRELIT As Long = 39        ' AM
Public Const COL_OUT_CREDITOR As Long = 40  ' AN
Public Const COL_OUT_OPEN_DATE As Long = 41 ' AO
Public Const COL_OUT_ACCOUNT As Long = 42   ' AP
Public Const COL_PRECHARGE As Long = 43     ' AQ
Public Const LAST_COL As Long = 43

Public Const ERR_USER As Long = -2147220991     ' vbObjectError + 513
Private Const EXPORT_COUNT As Long = 19
Private Const FORMAT_XLSX As Long = 51
Private Const NO_COMPANY As String = "NO_COMPANY"

Public Type RunResult
    TotalRows As Long
    RowsRemoved As Long
    FilesCreated As Long
    Companies As String
    RulesApplied As String
    OutputFolder As String
    Warnings As String
    Seconds As Double
End Type

' First sheet shown in the file, from A1 to at least col AQ.
Public Function ReadExport(ByVal path As String) As Variant
    Dim wb As Workbook
    Dim ws As Worksheet
    Dim lastRow As Long
    Dim lastCol As Long
    Dim shown As Variant
    Dim raw As Variant
    Dim r As Long
    Dim c As Long
    Dim wasOpen As Boolean
    Dim errNumber As Long
    Dim errText As String

    If Len(path) = 0 Then Err.Raise ERR_USER, , "Choose the input file first."
    If Len(Dir$(path)) = 0 Then Err.Raise ERR_USER, , "The input file was not found: " & path
    Set wb = FindOpenWorkbook(path)
    wasOpen = Not wb Is Nothing
    If Not wasOpen Then
        On Error Resume Next
        Set wb = Workbooks.Open(Filename:=path, UpdateLinks:=0, ReadOnly:=True)
        errNumber = Err.Number
        errText = Err.Description
        On Error GoTo 0
        If wb Is Nothing Then Err.Raise ERR_USER, , "Could not open the input file. " & errText
    End If

    On Error GoTo Failed
    If TypeName(wb.ActiveSheet) <> "Worksheet" Then Err.Raise ERR_USER, , "The first visible tab of the input file is not a data sheet."
    Set ws = wb.ActiveSheet
    lastRow = ws.UsedRange.Row + ws.UsedRange.Rows.Count - 1
    lastCol = ws.UsedRange.Column + ws.UsedRange.Columns.Count - 1
    If lastCol < COL_SIF Then Err.Raise ERR_USER, , "This does not look like the collections export: it has fewer than 26 columns."
    If lastRow < 2 Then Err.Raise ERR_USER, , "The input file has no data rows."
    raw = ws.Range(ws.Cells(1, 1), ws.Cells(lastRow, LAST_COL)).Value2
    shown = ws.Range(ws.Cells(1, 1), ws.Cells(lastRow, LAST_COL)).Value
    ' Value2 keeps full precision. Value is only used to know which cells are dates.
    For r = 1 To lastRow
        For c = 1 To LAST_COL
            If VarType(shown(r, c)) = vbDate Then raw(r, c) = shown(r, c)
        Next c
    Next r
    If Not wasOpen Then wb.Close SaveChanges:=False
    ReadExport = raw
    Exit Function
Failed:
    errNumber = Err.Number
    errText = Err.Description
    On Error Resume Next
    If Not wasOpen Then wb.Close SaveChanges:=False
    On Error GoTo 0
    Err.Raise errNumber, , errText
End Function

Private Function FindOpenWorkbook(ByVal path As String) As Workbook
    Dim wb As Workbook
    For Each wb In Workbooks
        If LCase$(wb.FullName) = LCase$(path) Then
            Set FindOpenWorkbook = wb
            Exit Function
        End If
    Next wb
End Function

' Last row that has any value (formatted empty rows at the end are ignored).
Public Function LastDataRow(ByRef data As Variant) As Long
    Dim r As Long
    For r = UBound(data, 1) To 2 Step -1
        If Not IsBlankRow(data, r) Then
            LastDataRow = r
            Exit Function
        End If
    Next r
    LastDataRow = 1
End Function

Public Function IsBlankRow(ByRef data As Variant, ByVal r As Long) As Boolean
    Dim c As Long
    For c = 1 To LAST_COL
        If Not IsEmpty(data(r, c)) Then Exit Function
    Next c
    IsBlankRow = True
End Function

' Applies the business rules in place to the rows with keep(r) = True.
Public Sub ApplyBusinessRules(ByRef data As Variant, ByRef keep() As Boolean, _
                              ByRef rules() As SettlementRule, ByVal ruleCount As Long, _
                              ByRef tiers() As PaymentTier, ByVal tierCount As Long, _
                              ByVal cutoff As Double, ByRef ruleUses() As Long, ByRef badNumbers As Long)
    Dim r As Long
    Dim ruleIndex As Long
    Dim tierIndex As Long
    Dim company As String
    Dim customer As String
    Dim reference As String
    Dim balance As Double
    Dim sifPct As Double
    Dim d As SettlementDecision

    RenameHeaders data
    For r = 2 To UBound(data, 1)
        If keep(r) Then
            company = SafeText(data(r, COL_COMPANY))
            customer = SafeText(data(r, COL_CUSTOMER))
            If Not IsError(data(r, COL_REFERENCE)) Then
                reference = CStr(data(r, COL_REFERENCE))
                If FormatReference(company, reference) <> reference Then data(r, COL_REFERENCE) = FormatReference(company, reference)
            End If
            data(r, COL_OUT_ACCOUNT) = data(r, COL_SECOND_ACCOUNT)
            data(r, COL_OUT_OPEN_DATE) = data(r, COL_OPEN_DATE)

            If IsUnreadableNumber(data(r, COL_BALANCE)) Or IsUnreadableNumber(data(r, COL_SIF)) Then badNumbers = badNumbers + 1
            balance = SafeNumber(data(r, COL_BALANCE))
            sifPct = SafeNumber(data(r, COL_SIF))
            ruleIndex = SelectRule(rules, ruleCount, customer, balance)
            If ruleIndex = 0 Then
                d = DecideWithoutRule(sifPct)
            Else
                d = DecideSettlement(rules(ruleIndex), balance, sifPct, ReviewMatches(data, r, rules(ruleIndex)), cutoff)
                ruleUses(ruleIndex) = ruleUses(ruleIndex) + 1
            End If
            If d.HasSif Then data(r, COL_SIF) = d.Sif
            If d.HasLump Then data(r, COL_LUMP_PCT) = d.Lump
            If d.MarkPrelit Then data(r, COL_PRELIT) = "X"
            If d.MarkPrechargeOff Then data(r, COL_PRECHARGE) = "X"

            data(r, COL_SETTLEMENT) = SettlementAmount(balance, SafeNumber(data(r, COL_SIF)))
            data(r, COL_LUMP_SUM) = SettlementAmount(balance, SafeNumber(data(r, COL_LUMP_PCT)))
            tierIndex = SelectTier(tiers, tierCount, data(r, COL_SETTLEMENT))
            If tierIndex > 0 Then
                data(r, COL_MIN_PAYMENT) = tiers(tierIndex).MinPayment
                data(r, COL_MAX_TERM) = TierMaxTerm(tiers(tierIndex), customer)
            End If
            data(r, COL_OUT_CREDITOR) = data(r, COL_PREVIOUS_CREDITOR)
        End If
    Next r
End Sub

Private Function ReviewMatches(ByRef data As Variant, ByVal r As Long, ByRef rule As SettlementRule) As Boolean
    If rule.ReviewColumn < 1 Or rule.ReviewColumn > LAST_COL Then Exit Function
    If VarType(data(r, rule.ReviewColumn)) = vbString Then
        ReviewMatches = (data(r, rule.ReviewColumn) = rule.ReviewValue)
    End If
End Function

' Text or an error where a number is expected: it counts as 0, so it is reported.
Private Function IsUnreadableNumber(ByVal value As Variant) As Boolean
    If IsError(value) Then
        IsUnreadableNumber = True
    ElseIf VarType(value) = vbString Then
        IsUnreadableNumber = (Len(Trim$(value)) > 0 And Not IsPlainNumber(value))
    End If
End Function

Private Sub RenameHeaders(ByRef data As Variant)
    Dim names As Variant
    Dim cols As Variant
    Dim i As Long
    cols = Array(1, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 37, 38, 39, 40, 41, 42, 43)
    names = Array("DSC", "DSC_Column1", "DSC_Column2", "TLC Ref#", "FirstName", "LastName", "SSN", _
                  "OriginalCreditor", "OriginalCreditorAccount#", "Balance", "Settlement", "Min Payment", _
                  "Max Term", "%", "Lump Sum Offer", "Pre-Litigation", "PreviousCreditor", "OpenDate", _
                  "2nd Acct#/CBR#", "Pre-Charge Off")
    For i = 0 To UBound(cols)
        data(1, cols(i)) = names(i)
    Next i
End Sub

' Companies in order of appearance. companyOf(r) is the position of the
' company of each kept row.
Private Function ListCompanies(ByRef data As Variant, ByRef keep() As Boolean, ByRef companyOf() As Long, _
                               ByRef names() As String) As Long
    Dim r As Long
    Dim i As Long
    Dim total As Long
    Dim company As String
    ReDim names(1 To UBound(data, 1))
    For r = 2 To UBound(data, 1)
        If keep(r) Then
            company = SafeText(data(r, COL_COMPANY))
            For i = 1 To total
                If names(i) = company Then Exit For
            Next i
            If i > total Then
                total = i
                names(total) = company
            End If
            companyOf(r) = i
        End If
    Next r
    ListCompanies = total
End Function

' True if at least one company in the file needs a password.
Public Function NeedsPassword(ByRef data As Variant, ByRef keep() As Boolean, ByVal sftpList As String) As Boolean
    Dim r As Long
    For r = 2 To UBound(data, 1)
        If keep(r) Then
            If Not IsSftp(SafeText(data(r, COL_COMPANY)), sftpList) Then
                NeedsPassword = True
                Exit Function
            End If
        End If
    Next r
End Function

' sftpList looks like "|ACME|OTHER|".
Private Function IsSftp(ByVal company As String, ByVal sftpList As String) As Boolean
    If Len(company) > 0 Then IsSftp = (InStr(1, sftpList, "|" & company & "|", vbBinaryCompare) > 0)
End Function

' Whole process, from the data in memory to the files on disk.
Public Function RunPipeline(ByRef data As Variant, ByRef keep() As Boolean, _
                            ByRef rules() As SettlementRule, ByVal ruleCount As Long, _
                            ByRef tiers() As PaymentTier, ByVal tierCount As Long, _
                            ByVal cutoff As Double, ByVal sftpList As String, _
                            ByVal password As String, ByVal outputRoot As String) As RunResult
    Dim result As RunResult
    Dim companyOf() As Long
    Dim names() As String
    Dim ruleUses() As Long
    Dim companyCount As Long
    Dim badNumbers As Long
    Dim i As Long
    Dim r As Long
    Dim stamp As String
    Dim fileLabel As String
    Dim usedNames As String
    Dim filePassword As String
    Dim started As Double

    started = Timer
    For r = 2 To UBound(data, 1)
        If keep(r) Then result.TotalRows = result.TotalRows + 1
    Next r
    If result.TotalRows = 0 Then Err.Raise ERR_USER, , "There are no rows left to process."

    ReDim ruleUses(0 To ruleCount)
    ReDim companyOf(1 To UBound(data, 1))
    Application.StatusBar = "Applying rules to " & result.TotalRows & " rows..."
    ApplyBusinessRules data, keep, rules, ruleCount, tiers, tierCount, cutoff, ruleUses, badNumbers
    companyCount = ListCompanies(data, keep, companyOf, names)

    stamp = TimeStamp(Now, "_")
    result.OutputFolder = CreateRunFolder(outputRoot, stamp)
    For i = 1 To companyCount
        Application.StatusBar = "Writing file " & i & " of " & companyCount & ": " & names(i)
        filePassword = password
        If IsSftp(names(i), sftpList) Then filePassword = ""
        If Len(filePassword) = 0 And Not IsSftp(names(i), sftpList) Then Err.Raise ERR_USER, , "A password is required for " & names(i) & "."
        fileLabel = SafeFileName(names(i))
        If Len(fileLabel) = 0 Then
            fileLabel = NO_COMPANY
            result.Warnings = AddLine(result.Warnings, "Some rows have no company in column A. They are in the " & NO_COMPANY & " file.")
        End If
        Do While InStr(1, usedNames, "|" & fileLabel & "|", vbTextCompare) > 0
            fileLabel = fileLabel & "_"
        Loop
        usedNames = usedNames & "|" & fileLabel & "|"
        WriteCompanyFile data, companyOf, i, result.OutputFolder & Application.PathSeparator & _
                         fileLabel & "_TLC_" & stamp & ".xlsx", filePassword
        result.FilesCreated = result.FilesCreated + 1
        If i > 1 Then result.Companies = result.Companies & ", "
        result.Companies = result.Companies & fileLabel
    Next i

    If badNumbers > 0 Then
        result.Warnings = AddLine(result.Warnings, badNumbers & " rows have a balance or SIF % that is not a number. It was counted as 0.")
    End If
    result.RulesApplied = DescribeRules(rules, ruleCount, ruleUses)
    result.Seconds = Timer - started
    If result.Seconds < 0 Then result.Seconds = result.Seconds + 86400
    RunPipeline = result
End Function

' 2026-12-31 14:05 as 2026_12_31_14_05.
Public Function TimeStamp(ByVal moment As Date, ByVal separator As String) As String
    TimeStamp = Year(moment) & separator & Format$(Month(moment), "00") & separator & Format$(Day(moment), "00") & _
                separator & Format$(Hour(moment), "00") & separator & Format$(Minute(moment), "00")
End Function

Private Function DescribeRules(ByRef rules() As SettlementRule, ByVal ruleCount As Long, ByRef ruleUses() As Long) As String
    Dim i As Long
    Dim j As Long
    Dim total As Long
    Dim done As String
    Dim text As String
    For i = 1 To ruleCount
        If InStr(done, "|" & rules(i).Prefix & "|") = 0 Then
            total = 0
            For j = i To ruleCount
                If rules(j).Prefix = rules(i).Prefix Then total = total + ruleUses(j)
            Next j
            If total > 0 Then
                If Len(text) > 0 Then text = text & ", "
                text = text & rules(i).Prefix & ": " & total
            End If
            done = done & "|" & rules(i).Prefix & "|"
        End If
    Next i
    DescribeRules = text
End Function

Private Function AddLine(ByVal text As String, ByVal extra As String) As String
    If Len(text) > 0 Then AddLine = text & " " & extra Else AddLine = extra
End Function

' New folder for each run, so earlier files are never overwritten.
Private Function CreateRunFolder(ByVal root As String, ByVal stamp As String) As String
    Dim basePath As String
    Dim folder As String
    Dim n As Long
    basePath = root
    If Right$(basePath, 1) <> Application.PathSeparator Then basePath = basePath & Application.PathSeparator
    basePath = basePath & stamp
    folder = basePath
    n = 1
    Do While Len(Dir$(folder, vbDirectory)) > 0
        n = n + 1
        folder = basePath & "_" & n
    Loop
    MkDir folder
    CreateRunFolder = folder
End Function

Private Function SafeFileName(ByVal company As String) As String
    Dim i As Long
    Dim ch As String
    For i = 1 To Len(company)
        ch = Mid$(company, i, 1)
        If InStr("\/:*?""<>|", ch) > 0 Then ch = "_"
        SafeFileName = SafeFileName & ch
    Next i
End Function

Private Sub WriteCompanyFile(ByRef data As Variant, ByRef companyOf() As Long, ByVal company As Long, _
                             ByVal path As String, ByVal password As String)
    Dim cols As Variant
    Dim out() As Variant
    Dim kinds() As Long
    Dim rowsOut As Long
    Dim r As Long
    Dim c As Long
    Dim target As Long
    Dim value As Variant
    Dim wb As Workbook
    Dim ws As Worksheet
    Dim errNumber As Long
    Dim errText As String

    cols = Array(1, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 38, 39, 40, 41, 42, 43)
    rowsOut = 1
    For r = 2 To UBound(data, 1)
        If companyOf(r) = company Then rowsOut = rowsOut + 1
    Next r
    ReDim out(1 To rowsOut, 1 To EXPORT_COUNT)
    ReDim kinds(1 To rowsOut, 1 To EXPORT_COUNT)    ' 0 number or empty, 1 text, 2 date
    target = 1
    For r = 1 To UBound(data, 1)
        If r = 1 Or companyOf(r) = company Then
            If r > 1 Then target = target + 1
            For c = 1 To EXPORT_COUNT
                value = data(r, cols(c - 1))
                If VarType(value) = vbString Then
                    kinds(target, c) = 1
                ElseIf VarType(value) = vbDate Then
                    kinds(target, c) = 2
                    value = CDbl(value)
                End If
                out(target, c) = value
            Next c
        End If
    Next r

    Set wb = Workbooks.Add(xlWBATWorksheet)
    On Error GoTo Failed
    Set ws = wb.Worksheets(1)
    ws.Name = "Data"
    ' Text format before writing keeps leading zeros and long account numbers.
    FormatRuns ws, kinds, rowsOut, 1, "@"
    ws.Range(ws.Cells(1, 1), ws.Cells(rowsOut, EXPORT_COUNT)).Value2 = out
    FormatRuns ws, kinds, rowsOut, 1, "General"
    FormatRuns ws, kinds, rowsOut, 2, "yyyy-mm-dd h:mm:ss"
    ws.Range(ws.Cells(1, 1), ws.Cells(1, EXPORT_COUNT)).Font.Bold = True
    SaveCompanyFile wb, path, password
    wb.Close SaveChanges:=False
    Exit Sub
Failed:
    errNumber = Err.Number
    errText = Err.Description
    On Error Resume Next
    wb.Close SaveChanges:=False
    On Error GoTo 0
    Err.Raise errNumber, , "Could not write " & path & ". " & errText
End Sub

Private Sub SaveCompanyFile(ByVal wb As Workbook, ByVal path As String, ByVal password As String)
    If Len(password) > 0 Then
        wb.SaveAs Filename:=path, FileFormat:=FORMAT_XLSX, Password:=password
    Else
        wb.SaveAs Filename:=path, FileFormat:=FORMAT_XLSX
    End If
End Sub

' Applies a number format to every block of consecutive cells of one kind.
Private Sub FormatRuns(ByVal ws As Worksheet, ByRef kinds() As Long, ByVal rowsOut As Long, ByVal kind As Long, _
                       ByVal numberFormat As String)
    Dim c As Long
    Dim r As Long
    Dim first As Long
    For c = 1 To EXPORT_COUNT
        first = 0
        For r = 1 To rowsOut
            If kinds(r, c) = kind Then
                If first = 0 Then first = r
            ElseIf first > 0 Then
                ws.Range(ws.Cells(first, c), ws.Cells(r - 1, c)).NumberFormat = numberFormat
                first = 0
            End If
        Next r
        If first > 0 Then ws.Range(ws.Cells(first, c), ws.Cells(rowsOut, c)).NumberFormat = numberFormat
    Next c
End Sub
