Option Explicit
' Business rules. Pure functions: they do not touch sheets, files or messages.
' Same logic as core/settlement.py and core/rules_engine.py.
' SIF % = col Z, Lump Sum % = col AK, Prelit = col AM, Precharge Off = col AQ.

Public Type SettlementRule
    Prefix As String
    BalanceThreshold As Double
    SifHigh As Double
    LumpHigh As Double
    SifLow As Double
    LumpLow As Double
    MarkPrelit As Boolean
    MarkPrechargeOff As Boolean
    CopySifToLump As Boolean
    OnlyAboveCutoff As Boolean
    KeepBelowCutoff As Boolean
    ReviewColumn As Long            ' 0 = no review column
    ReviewValue As String
    Enabled As Boolean
End Type

Public Type PaymentTier
    MinSettlement As Double
    MaxSettlement As Double
    NoUpperLimit As Boolean
    MinPayment As Double
    MaxTerm As Long
    MaxTermLpl As Long
End Type

' HasSif / HasLump = False means "leave the cell as it is".
Public Type SettlementDecision
    HasSif As Boolean
    Sif As Double
    HasLump As Boolean
    Lump As Double
    MarkPrelit As Boolean
    MarkPrechargeOff As Boolean
End Type

' Index of the rule for one account, or 0 if there is none. The longest
' matching prefix wins. When several rules share that prefix, the highest
' threshold the balance reaches is used, or the lowest one if none is reached.
Public Function SelectRule(ByRef rules() As SettlementRule, ByVal ruleCount As Long, _
                           ByVal customer As String, ByVal balance As Double) As Long
    Dim i As Long
    Dim longest As Long
    Dim reached As Long
    Dim lowest As Long
    For i = 1 To ruleCount
        If RuleMatches(rules(i), customer) Then
            If Len(rules(i).Prefix) > longest Then longest = Len(rules(i).Prefix)
        End If
    Next i
    If longest = 0 Then Exit Function
    For i = 1 To ruleCount
        If Len(rules(i).Prefix) = longest Then
            If RuleMatches(rules(i), customer) Then
                If balance >= rules(i).BalanceThreshold Then
                    If reached = 0 Then
                        reached = i
                    ElseIf rules(i).BalanceThreshold > rules(reached).BalanceThreshold Then
                        reached = i
                    End If
                End If
                If lowest = 0 Then
                    lowest = i
                ElseIf rules(i).BalanceThreshold < rules(lowest).BalanceThreshold Then
                    lowest = i
                End If
            End If
        End If
    Next i
    If reached > 0 Then SelectRule = reached Else SelectRule = lowest
End Function

Private Function RuleMatches(ByRef rule As SettlementRule, ByVal customer As String) As Boolean
    If rule.Enabled And Len(rule.Prefix) > 0 Then
        RuleMatches = (Left$(customer, Len(rule.Prefix)) = rule.Prefix)
    End If
End Function

' Decision for an account that has no rule: Lump Sum % = SIF %.
Public Function DecideWithoutRule(ByVal sifPct As Double) As SettlementDecision
    Dim d As SettlementDecision
    d.HasLump = True
    d.Lump = sifPct
    DecideWithoutRule = d
End Function

Public Function DecideSettlement(ByRef rule As SettlementRule, ByVal balance As Double, ByVal sifPct As Double, _
                                 ByVal reviewMatches As Boolean, ByVal cutoff As Double) As SettlementDecision
    Dim d As SettlementDecision
    Dim atCutoff As Boolean
    Dim aboveCutoff As Boolean
    Dim useHigh As Boolean

    If rule.ReviewColumn > 0 And reviewMatches Then
        d.MarkPrelit = True
        DecideSettlement = d
        Exit Function
    End If
    If rule.CopySifToLump Then
        DecideSettlement = DecideWithoutRule(sifPct)
        Exit Function
    End If

    d.MarkPrelit = rule.MarkPrelit
    d.MarkPrechargeOff = rule.MarkPrechargeOff
    atCutoff = (Abs(sifPct - cutoff) <= 0.000000001)
    aboveCutoff = (sifPct > cutoff) And Not atCutoff
    useHigh = (balance > rule.BalanceThreshold)

    If rule.KeepBelowCutoff Then
        If atCutoff Then
            d.HasLump = True
            d.Lump = rule.LumpHigh
            If rule.BalanceThreshold <= 0 Then
                d.HasSif = True
                d.Sif = rule.SifHigh
            End If
        ElseIf sifPct < cutoff Then
            d.HasLump = True
            d.Lump = sifPct
        Else
            SetPercentages d, rule, useHigh
        End If
    ElseIf rule.OnlyAboveCutoff Then
        If aboveCutoff Then SetPercentages d, rule, useHigh
    Else
        SetPercentages d, rule, (balance >= rule.BalanceThreshold)
    End If
    DecideSettlement = d
End Function

Private Sub SetPercentages(ByRef d As SettlementDecision, ByRef rule As SettlementRule, ByVal useHigh As Boolean)
    d.HasSif = True
    d.HasLump = True
    If useHigh Then
        d.Sif = rule.SifHigh
        d.Lump = rule.LumpHigh
    Else
        d.Sif = rule.SifLow
        d.Lump = rule.LumpLow
    End If
End Sub

' balance * pct rounded up to whole dollars. The first Round removes
' floating point noise, so 200 * 0.55 is 110 and not 111.
Public Function SettlementAmount(ByVal balance As Double, ByVal pct As Double) As Double
    SettlementAmount = -Int(-Round(balance * pct, 6))
End Function

' Index of the tier for a settlement amount, or 0 if none covers it.
Public Function SelectTier(ByRef tiers() As PaymentTier, ByVal tierCount As Long, ByVal settlement As Double) As Long
    Dim i As Long
    For i = 1 To tierCount
        If settlement >= tiers(i).MinSettlement Then
            If tiers(i).NoUpperLimit Or settlement <= tiers(i).MaxSettlement Then
                SelectTier = i
                Exit Function
            End If
        End If
    Next i
End Function

Public Function TierMaxTerm(ByRef tier As PaymentTier, ByVal customer As String) As Long
    If Left$(customer, 3) = "LPL" Then TierMaxTerm = tier.MaxTermLpl Else TierMaxTerm = tier.MaxTerm
End Function

' Col B format, which depends on the company in col A.
Public Function FormatReference(ByVal company As String, ByVal reference As String) As String
    Select Case company
        Case "NDR", "LORG"
            FormatReference = Replace(reference, "DS", "DS-")
        Case "BEYOND", "FLLG"
            FormatReference = Replace(reference, "P", "P-")
        Case Else
            FormatReference = reference
    End Select
End Function

Public Function IsPdcPcc(ByVal status As String) As Boolean
    IsPdcPcc = (status = "PDC" Or status = "PCC")
End Function

' PRM/PPA paid within 31 days of the NSF date (today when there is none).
Public Function IsRecentPrmPpa(ByVal status As String, ByVal lastPaid As Variant, ByVal nsfDate As Variant, _
                               ByVal today As Date) As Boolean
    Dim reference As Double
    If status <> "PRM" And status <> "PPA" Then Exit Function
    If VarType(lastPaid) <> vbDate Then Exit Function
    If VarType(nsfDate) = vbDate Then reference = Int(CDbl(nsfDate)) Else reference = Int(CDbl(today))
    IsRecentPrmPpa = (reference - Int(CDbl(lastPaid)) <= 31)
End Function

' Cell value as trimmed upper-case text.
Public Function SafeText(ByVal value As Variant) As String
    If IsError(value) Then
        SafeText = "#ERROR"
    ElseIf Not IsEmpty(value) And Not IsNull(value) Then
        SafeText = UCase$(Trim$(CStr(value)))
    End If
End Function

' Cell value as a number. Text that is not a plain number (e.g. "$1,200") is 0.
Public Function SafeNumber(ByVal value As Variant) As Double
    Select Case VarType(value)
        Case vbInteger, vbLong, vbSingle, vbDouble, vbCurrency, vbDecimal, vbByte
            SafeNumber = CDbl(value)
        Case vbBoolean
            If value Then SafeNumber = 1
        Case vbString
            If IsPlainNumber(CStr(value)) Then SafeNumber = Val(Trim$(CStr(value)))
    End Select
End Function

' True for text such as 1200, -5 or 0.45. It does not depend on the regional
' settings of the computer.
Public Function IsPlainNumber(ByVal text As String) As Boolean
    Dim i As Long
    Dim ch As String
    Dim digits As Long
    Dim dots As Long
    text = Trim$(text)
    For i = 1 To Len(text)
        ch = Mid$(text, i, 1)
        If ch >= "0" And ch <= "9" Then
            digits = digits + 1
        ElseIf ch = "." Then
            dots = dots + 1
        ElseIf Not (i = 1 And (ch = "-" Or ch = "+")) Then
            Exit Function
        End If
    Next i
    IsPlainNumber = (digits > 0 And dots <= 1)
End Function
