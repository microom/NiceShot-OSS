# <img src="assets/icons/NiceShot.svg" width="38" alt=""> NiceShot

**画面をドラッグして、すぐ貼り付け。**

NiceShot は Windows と macOS で使えるスクリーンショットツールです。撮った画像はそのままチャットや資料に貼り付けられます。手順を説明したいときは、履歴を開いて矢印や番号を加え、もう一度コピーできます。

[**1.0.2 のソースを入手 / Download source**](https://github.com/microom/NiceShot-OSS/releases/tag/v1.0.2) · [変更履歴 / Changes](CHANGELOG.md) · [以前のバージョン / All releases](https://github.com/microom/NiceShot-OSS/releases)

Capture a screen, window or region, then paste it directly into a chat or document. Open history to add arrows, numbered steps or text. On Windows, press **Ctrl + Alt + 4** to capture a region and **Ctrl + Alt + 5** to open history.

[ライセンスと対応ソース](docs/store/ja.md) · [License and source](docs/store/en.md) · [プライバシー](docs/privacy/ja.md) · [Privacy](docs/privacy/en.md)

[最初の1枚](#最初の1枚) · [ショートカット](#ショートカット) · [連続撮影](#連続撮影) · [ソースからビルドする](#ソースからビルドする) · [ライセンス](#ライセンス)

## 最初の1枚

1. NiceShot を起動します。Windows では通知領域、macOS ではメニューバーにアイコンが表示されます。手動で起動すると、常駐中でも編集画面が開きます。
2. Windows では **Ctrl + Alt + 4**、macOS では **Control + Option + 4** を押します。
3. 撮りたい画面にマウスを移動し、範囲をドラッグします。マウスを離すと画像がクリップボードに入ります。Esc または右クリックで取り消せます。
4. 貼り付け先で **Ctrl + V** または **⌘ + V** を押します。

複数の画面を使っている場合は、範囲指定の開始時に各画面の画像を一時的に保持します。マウスがある画面だけが暗くなり、ドラッグを始めるとその画面に固定されます。履歴には選んだ範囲だけが残ります。

On multiple monitors, region capture freezes all displays. Move the pointer to choose a screen, then drag within that screen. Only the selected area goes into history.

macOS では、初回にシステム設定で画面収録を許可してください。ショートカットがほかのアプリと競合する場合は、アイコンのメニューからも撮影できます。

## ショートカット

| 操作 | Windows | macOS |
|---|---|---|
| 範囲を指定して撮影 | Ctrl + Alt + 4 | Control + Option + 4 |
| マウスのある画面全体を撮影 | Ctrl + Alt + 3 | Control + Option + 3 |
| ウィンドウを選んで撮影 | Ctrl + Alt + Shift + 4 | Control + Option + Shift + 4 |
| 履歴を開いて編集 | Ctrl + Alt + 5 | Control + Option + 5 |

Windows では「設定 → ショートカット」で Print Screen を範囲撮影に割り当てられます。登録できないときは、Windows の画面切り取り設定や Dropbox などのスクリーンショット設定を確認してください。

## 撮影後すぐに編集する

「設定 → 一般 → 撮影後にNiceShotを表示」をオンにすると、履歴が有効なときは単発撮影の直後に編集画面が開きます。撮影時の操作音も「一般」で切り替えられます。

画像を拡大・縮小するには **Shift + ホイール**、表示位置を動かすには **スペース + ドラッグ**、表示を戻すには **Ctrl + 0**（Mac は **⌘ + 0**）を使います。

## 画像に書き込む

アイコンのメニューから「NiceShot を開く」を選び、左の履歴から画像を選びます。クリップボードの画像を貼り付けたり、画像ファイルをドラッグして取り込んだりすることもできます。

| 伝えたいこと | 使い方 |
|---|---|
| 操作の順番 | 「番号」でクリックした場所に 1、2、3 と順にスタンプを置きます。 |
| ボタンの位置 | 「矢印」をドラッグして指し示すか、「矩形」で囲みます。 |
| ひとこと補足 | 「文字」で画像をクリックして入力し、Enter で確定します。端末のフォント、サイズ、太字、縁取りを選べます。 |
| 注目してほしい範囲 | 「強調」で範囲を囲むと、周囲が暗くなります。 |
| 余分な写り込み | 「トリミング」で切り抜くか、「ぼかし」で目立たなくします。 |

機密情報が写っている場合は、ぼかしだけに頼らず、該当部分を切り取ってから共有用の画像を確認してください。

ペンで描いた線は一筆ずつドラッグで移動できます。クリックして色や太さを変更したり、右クリックで複製・拡大・縮小・削除したりできます。線の上から描き始めるときは Shift を押しながらドラッグします。

配置済みの注釈を動かすと、近くの注釈の端や中心に吸着します。Alt（Mac は Option）を押しながら動かすと自由に移動できます。

注釈を選んだ状態で **Ctrl + C → Ctrl + V**（Mac は **⌘ + C → ⌘ + V**）を押すと、注釈を複製できます。番号の新規配置や貼り付けには、空いている最小の番号が使われます。

画像全体は、注釈の選択を解除して **Ctrl + C**（Mac は **⌘ + C**）でコピー、**Ctrl + S**（Mac は **⌘ + S**）で保存できます。

## 連続撮影

操作手順を何枚かに分けて残したいときに使えます。

1. 編集画面で「範囲指定」「画面全体」「ウィンドウ選択」のいずれかを選び、「連続撮影」をオンにします。
2. 自動撮影なら間隔と枚数を選びます。初期の間隔は1秒です。自分のペースで撮る場合は「手動」を選びます。
3. 「新規撮影」を押します。手動では「次の1枚」で撮影を進めます。指定枚数に達するか「停止」を押すと、最新の画像が編集画面に開きます。

「全て保存」で、**連続撮影前の画像を含む履歴全体**を連番で保存できます。履歴が2枚以上あれば、右の ▼ からアニメGIFにも書き出せます。

履歴内で画像をドラッグすると並べ替えられます。連番保存とGIFは下から上へ番号順（#01、#02…）に出力されます。「撮影順に戻す」で元の順序に戻せます。

履歴は初期設定で10枚、最大50枚です。上限を超えると古い画像から消えます。編集画面を閉じても常駐しますが、NiceShot を終了すると履歴は消えるので、残したい画像は先に保存してください。

## ソースからビルドする

このリポジトリではリリースごとのソースコードを提供します。必要なツールと詳しい手順は同梱の `BUILD.md`、各版の変更点は `CHANGELOG.md` を参照してください。

### Windows

通常版はこのソースからビルドして使えます。Microsoft Store での購入や開発者アカウントは不要です。Store 版とは更新方法が異なり、新しい版を使うときは再ビルドします。[ビルド手順](BUILD.md) に単体 EXE と MSIX の作り方もあります。

You can build and run the desktop app without a Store purchase or developer account. Rebuild from updated sources to upgrade. See [BUILD.md](BUILD.md) for other formats.

Python 3.12 x64 をインストールし、ソースのルートで PowerShell を開きます。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\build.py
.\dist\NiceShot\NiceShot.exe
```

ビルドしたアプリを移動するときは、`dist\NiceShot` フォルダーごと移動してください。

### macOS

Python 3.12 を使い、手元で試すためのアドホック署名でビルドする例です。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
NICESHOT_SIGN_IDENTITY=- .venv/bin/python scripts/build.py
open dist/NiceShot.app
```

## ライセンス

NiceShot 本体は [GNU General Public License version 3](assets/licenses/GPL-3.0-only.txt)（`GPL-3.0-only`）で提供します。ライセンスの条件に従って使用、改変、再配布できます。保証はありません。

Qt、PySide6、Shiboken6 は [LGPL v3](assets/licenses/LGPL-3.0-only.txt) で利用しています。第三者のソフトウェアにはそれぞれのライセンスが適用されます。表記とソースの入手先は同梱の `THIRD_PARTY.md` とアプリの「設定 → ライセンス」で確認できます。

開発元　imoan soft

## 表示言語 / Language

設定 → 一般 → 表示言語で日本語か英語を選び、完了を押します。

Choose Settings → General → Display language → English → Done. By default, NiceShot uses Japanese if your system language is Japanese and English otherwise.
