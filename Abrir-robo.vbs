Set WshShell = CreateObject("WScript.Shell")
' Abre o robô com janela, sem CMD (tela preta).
' Usa pythonw (sem console) se existir, senão python normal.
WshShell.Run "pythonw """ & CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName) & "\renomear_guias_gui.pyw""", 0, False
