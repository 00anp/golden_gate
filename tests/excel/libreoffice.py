"""Runs the macro of the workbook inside a headless LibreOffice.

LibreOffice is close to Excel but not the same, so a few things are adapted
when the workbook is loaded (the .xlsm file itself is not changed):
- the modules are merged, because it does not share Types between modules;
- files are saved through its own API, because its SaveAs ignores the
  .xlsx format and the password;
- Application.UserName does not exist.
Buttons, dialogs and the real SaveAs can only be checked in Excel."""
import re
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

import uno
from com.sun.star.beans import PropertyValue

MODULES: tuple[str, ...] = ("modRules", "modPipeline", "modSheets", "modActions")
FIRST_PROCEDURE: re.Pattern[str] = re.compile(r"(?m)^(Public|Private) (Sub|Function) ")

SAVE_SHIM: str = '''
Private Sub SaveCompanyFile(ByVal wb As Workbook, ByVal path As String, ByVal password As String)
    Dim docs As Object
    Dim doc As Object
    Dim args(1) As New com.sun.star.beans.PropertyValue
    args(0).Name = "FilterName"
    args(0).Value = "Calc MS Excel 2007 XML"
    If Len(password) > 0 Then
        args(1).Name = "Password"
        args(1).Value = password
    End If
    Set docs = StarDesktop.Components.createEnumeration()
    Do While docs.hasMoreElements()
        Set doc = docs.nextElement()
        If doc.getURL() = "" Then
            If doc.Sheets.getByIndex(0).Name = "Data" Then doc.storeAsURL ConvertToUrl(path), args()
        End If
    Loop
End Sub
'''

TEST_ENTRY_POINTS: str = '''
Function TestLoad(path As String) As String
    On Error GoTo Failed
    LoadInput path
    TestLoad = "ok"
    Exit Function
Failed:
    TestLoad = Err.Description
End Function

Function TestRun(folder As String, password As String) As String
    On Error GoTo Failed
    wsProcess.Range("D8").Value = folder
    RunProcess password
    TestRun = "ok"
    Exit Function
Failed:
    TestRun = Err.Description
End Function

Function TestMark(reason As String) As String
    SetMarks reason, True
    UpdateStatus
    TestMark = MarkedRows()
End Function

Function TestRules() As String
    Dim rules() As SettlementRule
    On Error GoTo Failed
    TestRules = CStr(ReadRules(rules))
    Exit Function
Failed:
    TestRules = Err.Description
End Function

Function TestNewRule(customer As String) As String
    NewRule customer
    SortRules
    ShowMatchingRules
    UpdateStatus
    TestNewRule = CStr(CountWithoutRule())
End Function

Function TestClick(sheetName As String, address As String) As String
    ThisWorkbook.Worksheets(sheetName).Activate
    ToggleBox ThisWorkbook.Worksheets(sheetName).Range(address)
    UpdateStatus
    TestClick = MarkedRows()
End Function
'''


def _property(name: str, value: object) -> PropertyValue:
    item = PropertyValue()
    item.Name, item.Value = name, value
    return item


def merge_modules(sources: list[str]) -> str:
    """One module: all the declarations first, then all the procedures."""
    declarations, procedures = [], []
    for source in sources:
        source = re.sub(r"(?m)^(Rem Attribute|Option ).*\n", "", source)
        start = FIRST_PROCEDURE.search(source).start()   # type: ignore[union-attr]
        declarations.append(source[:start])
        procedures.append(source[start:])
    merged = "".join(declarations) + "".join(procedures)
    merged, replaced = re.subn(r"(?ms)^Private Sub SaveCompanyFile.*?^End Sub\n", lambda _: SAVE_SHIM, merged)
    assert replaced == 1
    merged = merged.replace("Application.UserName", '"tester"')
    return "Option VBASupport 1\nOption Explicit\n" + merged + TEST_ENTRY_POINTS


class Macro:
    """The workbook open in LibreOffice, with its macros callable."""

    def __init__(self, workbook: Path, profile: Path) -> None:
        with socket.socket() as probe:
            probe.bind(("localhost", 0))
            port = probe.getsockname()[1]
        self._process = subprocess.Popen(
            ["soffice", "--headless", "--norestore", "--nologo", f"-env:UserInstallation={profile.as_uri()}",
             f"--accept=socket,host=localhost,port={port};urp;"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
        url = f"uno:socket,host=localhost,port={port};urp;StarOffice.ComponentContext"
        for attempt in range(120):
            try:
                context = resolver.resolve(url)
                break
            except Exception:
                if attempt == 119:
                    self._process.kill()
                    raise
                time.sleep(0.5)
        self._desktop = context.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", context)
        self.document: Any = self._desktop.loadComponentFromURL(
            workbook.as_uri(), "_blank", 0, (_property("MacroExecutionMode", 4),))
        library = self.document.BasicLibraries.getByName("VBAProject")
        sources = [library.getByName(name) for name in MODULES]
        for name in MODULES:
            library.removeByName(name)
        library.insertByName("modAll", merge_modules(sources))

    def call(self, name: str, *args: object) -> Any:
        script = self.document.getScriptProvider().getScript(
            f"vnd.sun.star.script:VBAProject.modAll.{name}?language=Basic&location=document")
        return script.invoke(args, (), ())[0]

    def cell(self, sheet: str, address: str) -> Any:
        return self.document.Sheets.getByName(sheet).getCellRangeByName(address)

    def close(self) -> None:
        try:
            self._desktop.terminate()
        except Exception:
            pass   # the connection drops while it closes
        try:
            self._process.wait(10)
        except subprocess.TimeoutExpired:
            self._process.kill()
