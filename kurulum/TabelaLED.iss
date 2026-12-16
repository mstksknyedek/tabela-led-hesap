; Inno Setup betiği: dist\TabelaLED klasöründen kurulum dosyası üretir.
#define Surum GetEnv("SURUM")
#if Surum == ""
  #define Surum "1.0.0"
#endif

[Setup]
AppId={{6C1F3B0E-4C55-4F55-9B7A-1E2A7C0D5A11}
AppName=Tabela LED Hesap
AppVersion={#Surum}
AppPublisher=Tabela LED Hesap
DefaultDirName={autopf}\Tabela LED Hesap
DefaultGroupName=Tabela LED Hesap
OutputDir=..\cikti
OutputBaseFilename=TabelaLED-Kurulum-{#Surum}
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=6.1sp1
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "masaustu"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Kısayollar:"
Name: "sagtik"; Description: "SVG dosyalarına sağ tık menüsü ekle (Tabela LED ile hesapla)"; GroupDescription: "Kısayollar:"

[Files]
Source: "..\dist\TabelaLED\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Tabela LED Hesap"; Filename: "{app}\TabelaLED.exe"
Name: "{group}\Kaldır"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Tabela LED Hesap"; Filename: "{app}\TabelaLED.exe"; Tasks: masaustu

[Registry]
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.svg\shell\TabelaLED"; ValueType: string; ValueName: ""; ValueData: "Tabela LED ile hesapla"; Flags: uninsdeletekey; Tasks: sagtik
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.svg\shell\TabelaLED"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\TabelaLED.exe"""; Tasks: sagtik
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.svg\shell\TabelaLED\command"; ValueType: string; ValueName: ""; ValueData: """{app}\TabelaLED.exe"" ""%1"""; Tasks: sagtik

[Run]
Filename: "{app}\TabelaLED.exe"; Description: "Tabela LED Hesap'ı başlat"; Flags: nowait postinstall skipifsilent
