# ソースからビルドする

## 操作音の準備（任意） / Optional capture sound

音源を用意しない場合は OS の通知音を使います。配布版と同じ音を使うには、[効果音ラボ](https://soundeffect-lab.info/sound/button/) で「決定ボタンを押す35」を入手し、仮想環境で次を実行してから通常のビルドを行います。変換ツールは配布物には入りません。

The system sound is the default for source builds. To embed a local sound on Windows or macOS, run these commands in your build environment before packaging. Replace the path with your local MP3.

```sh
python -m pip install miniaudio==1.71
python scripts/prepare_sound.py "path/to/capture.mp3"
```

ビルド時に `build/capture.wav` があれば実行ファイルに組み込みます。The build embeds the generated WAV in the executable. Keep audio assets out of source archives.

このフォルダーを作業ディレクトリとして実行します。依存パッケージの取得にはインターネット接続が必要です。既に NiceShot が起動している場合は、履歴を保存して終了してから自分でビルドしたアプリを起動してください。

## Windows x64

Python 3.12 と PowerShell を使う例です。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe scripts/build.py
.\dist\NiceShot\NiceShot.exe
```

通常版を移動する場合は `dist/NiceShot` フォルダーごと移動してください。単体 EXE は `scripts/build.py --portable` で作成できます。

Windows SDK の MakeAppx があれば、通常版のビルド後に次のコマンドで未署名の MSIX を生成できます。

```powershell
.\.venv\Scripts\python.exe scripts/build_msix.py
```

このソース配布版では、マニフェストのパッケージ名と発行者をローカル用の値に変更しています。Store 版の署名や更新には使えません。手元での動作確認には通常版を使用してください。

通常版と単体 EXE は VC ランタイムを含みます。MSIX だけは Microsoft.VCLibs.140.00.UWPDesktop (x64、14.0.33728.0 以上) を参照します。ローカル登録の前に PowerShell で次の一覧を確認し、必要なら [Microsoft の手順](https://learn.microsoft.com/en-us/troubleshoot/developer/visualstudio/cpp/libraries/c-runtime-packages-desktop-bridge) で対応する x64 のリリース用フレームワークを導入してください。パッケージの署名または開発用登録も必要です。

```powershell
Get-AppxPackage Microsoft.VCLibs.140.00.UWPDesktop | Select-Object Architecture, Version
```

Desktop and portable builds include the VC runtime. Only MSIX uses the Desktop VCLibs framework. For local deployment, check the x64 framework version above, install it if missing, and use your own signing identity or development registration. The unsigned local package cannot update the Store app.

### 0.3.1 の VC 14.44 同梱テスト / App-local VC 14.44 trial

通常のビルドにはこの手順は不要です。検証用 MSIX と単体 EXE には、VS 2022 17.14 のリリース用 x64 Microsoft.VC143.CRT 14.44.35211.0 を使用しました。権利を持つ方は、下記のパスを手元の該当ディレクトリに変更してください。通常版のビルド後に実行します。

These optional commands use the x64 release build of Microsoft.VC143.CRT 14.44.35211.0 from VS 2022 17.14. Build the desktop version first. Supply the directory containing the five unmodified DLLs from your licensed installation. The script checks their hashes. The default MSIX continues to depend on Desktop VCLibs.

```powershell
$crt = 'C:\path\to\x64\Microsoft.VC143.CRT'
.\.venv\Scripts\python.exe scripts/build_msix.py --vc1444-dir $crt --smoke-test
.\.venv\Scripts\python.exe scripts/build.py --portable --vc1444-dir $crt
```

検証版は `dist/NiceShot-x64-vc1444.msix` と `dist/portable-vc1444/NiceShot.exe` に出力されます。Microsoft の DLL は本リポジトリに含みません。再頒布には [Microsoft の条件](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution#visual-c-runtime-files) が適用されます。

## macOS

Recording is disabled when VIDEO_ENABLED is False in src/niceshot/__init__.py. When enabled, recording uses Media Foundation on Windows 10 (build 19041 or later) and ScreenCaptureKit and AVFoundation on macOS 15 or later. On macOS 15+, the build uses xcrun swiftc with the macOS 15 SDK or newer to compile Movie.swift. Allow screen recording in System Settings before testing. No FFmpeg installation is required.

Python 3.12 とアドホック署名を使う例です。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest -v
NICESHOT_SIGN_IDENTITY=- .venv/bin/python scripts/build.py
open dist/NiceShot.app
```

初回撮影時にシステム設定で画面収録を許可してください。署名や配置場所を変えると再許可が必要な場合があります。

## Qt ライブラリの変更

[ソース入手先](THIRD_PARTY.md)から対応するコードを取得し、同じ Python・CPU 向けに互換性のある Qt、PySide6 Essentials、Shiboken6 を用意します。仮想環境の該当パッケージをローカルビルドに入れ替えてからテストとビルドを再実行します。バージョンを変更した場合は `requirements.txt`、`src/niceshot/notices.py` の版チェック、同梱するライセンス表記を合わせて更新してください。

### Windows での差し替えと実行 / Rebuilding with replacement libraries

上記の通常版用に新しい仮想環境を作り、依存関係をインストールします。手元でビルドした互換 wheel を次の例の `C:\wheels` に置きます。ファイル名のパターンごとに1つだけ置いてください。変更した Qt も使用する場合は PySide6 の wheel に対応する DLL とプラグインを含めます。

Use a fresh source checkout and virtual environment. Install the normal dependencies first. Put one compatible wheel per pattern in the folder below. For a modified Qt build, supply the matching DLLs and plugins with your PySide6 wheel. Keep the version metadata at 6.8.3 when testing a patched 6.8.3 build.

```powershell
$py = ".\.venv\Scripts\python.exe"
$wheels = (Get-ChildItem C:\wheels\shiboken6-*.whl,C:\wheels\PySide6_Essentials-*.whl).FullName
& $py -m pip install --no-index --no-deps --force-reinstall $wheels
& $py -m pip check
& $py -c "from PySide6.QtCore import qVersion; import PySide6; print(qVersion(), PySide6.__file__)"
& $py -m unittest -v
& $py scripts/build.py
.\dist\NiceShot\NiceShot.exe
```

通常版のビルド後に直接差し替える場合は、アプリを終了し、通常版フォルダーを複製します。複製側の `_internal/PySide6` と `_internal/shiboken6` の該当ファイルを置き換えて起動します。対応する DLL とプラグインの ABI を揃えてください。Store のインストール先の変更や発行者の秘密鍵は不要です。

For a desktop build you can also replace compatible libraries in a copy of the output folder while NiceShot is closed. Run the copied EXE. For a single-file build, rebuild with `--portable` after installing your wheels. On macOS, install your compatible wheels into the virtual environment and repeat the ad-hoc build above. No Store signing key is required.
