# 変更履歴

## 1.2.0

### 日本語

履歴から2枚の画像を選び、横並びやスライドで比較できるようになりました。2枚を同時に拡大・移動できます。

- 一部のアプリでウィンドウを撮影すると画像が真っ黒になる問題を修正しました。
- 編集画面にズームスライダーを追加しました。遅延撮影では開始までの残り秒数が表示されます。
- 履歴の各行から画像を削除できるようになりました。複製は右クリックから行えます。
- 連続撮影を廃止しました。複数の画像を連番やアニメーションGIFで保存する機能は引き続き使えます。

### English

Compare two screenshots from your history side by side or with a slider. Zoom and pan both images together.

- Fixed an issue that caused window captures to appear black in some apps.
- Added a zoom slider to the editor and a countdown for delayed captures.
- Delete images directly from each history row. Right-click an image to duplicate it.
- Removed continuous capture. You can still save multiple images as numbered files or an animated GIF.

## 1.0.2

### 日本語

- Microsoft Store やスタートメニューから NiceShot を開くと、毎回編集画面を表示します。常駐中は、履歴を保ったまま開いている画面を前面に戻します。
- Windows へのサインイン時の自動起動を有効にした場合は、通知領域で起動します。Win + Shift + S に NiceShot を割り当てている場合は、直接範囲選択を開始します。

### English

- Opening NiceShot from the Microsoft Store or Start menu now shows the editor every time. If NiceShot is already running, it brings your window back without clearing your history.
- Automatic startup at Windows sign-in stays in the system tray. If you assigned Win + Shift + S to NiceShot, it still opens region capture directly.

## 1.0.1

### Windows

- Store 版では「設定 → 一般 → スタートアップ設定を開く」から Windows の一覧で NiceShot をオンにすると、次回サインイン時に通知領域で起動します。初期設定はオフです。
- 「既定のアプリを開く」から、対応する Windows 11 で NiceShot の個別設定を開けるようにしました。Win + Shift + S の割り当て状況と、Snipping Tool に戻す方法も確認できます。
- 手動で追加する候補を NiceShot (Portable) と表示します。候補が重複した場合は、手動で追加した版の「設定 → ショートカット」で登録を解除できます。既定になっている場合は、先に Windows で別のアプリを選んでください。

### Windows (English)

- In the Store version, go to Settings → General → Open startup settings and enable NiceShot in Windows to start it in the system tray at sign-in. This is off by default.
- The Default apps button now takes you directly to NiceShot on supported versions of Windows 11. Check whether Win + Shift + S is assigned to NiceShot and see how to switch back to Snipping Tool.
- New manual registrations appear as NiceShot (Portable). To remove a duplicate, open Settings → Shortcuts in the copy you registered manually. If that copy is the default, choose another app in Windows first.

## 1.0.0

- 「設定」→「一般」→「撮影後にNiceShotを表示」で、撮った画像をすぐに編集できます。履歴が有効なときに使えます。
- Enable Settings → General → Show NiceShot after capture to edit each new screenshot immediately. Requires history.

- Shift＋ホイールで最大16倍まで拡大し、スペース＋ドラッグで移動できます。撮影後のコピー通知はメイン画面に表示されます。
- Zoom up to 16× with Shift + wheel and pan with Space + drag. Copy notifications appear on the primary display.

- 初回起動時に編集画面が開きます。撮影後の通知音は「設定」→「一般」で画面通知とは別に切り替えられます。
- The editor opens on first launch. In Settings → General, you can turn the capture sound on or off independently of visual notifications.

- 範囲指定を始めた後でも、マウスを移動して撮影する画面を選べます。ドラッグを始めると対象画面が固定されます。
- ペンの線を後から編集でき、注釈の整列・コピー・貼り付けと番号の欠番の再利用ができます。
- 履歴の並べ替えで連番保存や GIF の順序を変更できます。
- Choose a monitor by moving the pointer before dragging. The selection stays on that monitor.
- Edit pen strokes, align and duplicate annotations, reuse badge numbers and reorder history for numbered files and GIFs.

## 0.3.1

- 「設定 → About」でアプリ名の下にバージョンを表示します。MSIX 版では実行中のパッケージの4桁の版番号も確認できます。

## 0.3.0

- Microsoft Store 0.3.0.0 に対応する初回公開ソースです。この版のアプリ内表示は 1.0.0-dev です。
- 設定で日本語と英語を切り替えられます。ライセンスを一覧から選び、原文とソース入手先を確認できます。
- Windows の MSIX 版は Microsoft の Desktop VCLibs を利用します。

## 0.2.1.0

- 範囲、画面全体、選択したウィンドウで連続撮影が使えるようになりました。撮影終了時に編集画面へ戻ります。
- 履歴の連番保存とアニメGIF保存を編集画面から操作できます。
- 画像上の文字入力でフォント、サイズ、太字、縁取りを選択できます。
- 配色をシステム設定、ライト、ダークから選べます。
- 番号スタンプの位置を調整し、常駐メニューを整理しました。
- 設定画面で第三者ライセンスを検索できるようになりました。
- Windows で Win + Shift + S から範囲指定を呼び出す試験機能を追加しました。
- 設定画面を開いたまま撮影できるようにし、ショートカットの登録状態を見やすくしました。
- Windows で非表示起動した直後に Ctrl + Alt + 5 で履歴が表示されない問題を修正しました。
