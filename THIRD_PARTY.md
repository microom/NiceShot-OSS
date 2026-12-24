# 第三者ソフトウェア

配布版の撮影操作音「決定ボタンを押す35」は[効果音ラボの利用規約](https://soundeffect-lab.info/agreement/)に従い使用しています。音源はソース配布に含まれません。

The packaged capture sound is used under the [Sound Effect Lab terms](https://soundeffect-lab.info/agreement/). The audio asset is excluded from source archives.

NiceShot が使用する第三者ソフトウェアには、それぞれのライセンスが適用されます。[同梱の原文](assets/licenses/) とアプリの「設定 → ライセンス」を参照してください。

## Qt と Qt for Python

Qt、PySide6 Essentials、Shiboken6 は 6.8.3 を使用します。[LGPL v3](assets/licenses/LGPL-3.0-only.txt) および [GPL v3](assets/licenses/GPL-3.0-only.txt) の全文を収録しています。

| 対象 | 配布元のソース |
|---|---|
| Qt Core / GUI / Widgets / Network / プラットフォームプラグイン | [Qt Base 6.8.3](https://download.qt.io/archive/qt/6.8/6.8.3/submodules/qtbase-everywhere-src-6.8.3.tar.xz) |
| SVG | [Qt SVG 6.8.3](https://download.qt.io/archive/qt/6.8/6.8.3/submodules/qtsvg-everywhere-src-6.8.3.tar.xz) |
| 追加の画像形式 | [Qt Image Formats 6.8.3](https://download.qt.io/archive/qt/6.8/6.8.3/submodules/qtimageformats-everywhere-src-6.8.3.tar.xz) |
| PySide6 / Shiboken6 | [Qt for Python 6.8.3](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/pyside-setup-everywhere-src-6.8.3.tar.xz) |
| Qt 全体 | [Qt 6.8.3 ソース一式](https://download.qt.io/archive/qt/6.8/6.8.3/single/) |

Qt Network が使用する [Public Suffix List 原データ](https://raw.githubusercontent.com/publicsuffix/list/47264b57765919188b9f4144de8d95cf77e1b6dc/public_suffix_list.dat) は MPL 2.0 です。[生成ツールと関連コード](https://github.com/qt/qtbase/tree/v6.8.3/src/3rdparty/libpsl)は Qt Base に含まれます。[MPL 2.0 等の表記](assets/licenses/qt-network.txt)も参照してください。

### Source archives / ソースの取得

[NiceShot-OSS Releases](https://github.com/microom/NiceShot-OSS/releases) の対象版で `NiceShot-Qt-6.8.3-sources.zip` を確認してください。上表の Qt Base、Qt SVG、Qt Image Formats、PySide6 と Shiboken6 のソース、Public Suffix List の原データ、入手元一覧と SHA-256 をまとめたものです。上表からも個別に取得できます。

The source bundle contains the four module archives listed above and the Public Suffix List data. Verify the extracted files against `SHA256SUMS`. From the extracted Qt Base directory, regenerate the data with the following command, using the actual path to the list.

```sh
python src/3rdparty/libpsl/src/psl-make-dafsa /path/to/public_suffix_list.dat psl_data.cpp
```

Compare the output with `src/3rdparty/libpsl/psl_data.cpp`. See [BUILD.md](BUILD.md) for instructions on replacing libraries.

## 実行環境とその他の依存関係

- [Python](https://www.python.org/downloads/)、[Pillow 11.3.0](https://github.com/python-pillow/Pillow/tree/11.3.0)、[PyInstaller 6.16.0](https://github.com/pyinstaller/pyinstaller/tree/v6.16.0) の原文はビルド時に取得します。
- Windows では [Mesa / LLVM](assets/licenses/mesa-llvm.txt) と、環境に応じて [OpenSSL 3](assets/licenses/openssl-3.txt) の表記が加わります。
- Windows の通常版・単体 EXE には Microsoft の VC ランタイムが含まれます。これらの DLL は NiceShot 本体の GPL の対象外です。作成したバイナリを再配布する場合は [Microsoft の再頒布条件](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)を確認してください。MSIX は Desktop VCLibs を参照します。
- macOS では [PyObjC](https://github.com/ronaldoussoren/pyobjc) を使用します。各パッケージの指定は [requirements.txt](requirements.txt) にあります。

実際の構成は OS や Python の版によって異なります。表記にはオプションの部品も含まれます。
