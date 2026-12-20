# NiceShot のライセンスとソースコード

**Microsoft Store 版 0.3.0.0** · 日本語 / [English](en.md)

NiceShot 本体は、[GNU General Public License バージョン3](https://github.com/microom/NiceShot-OSS/blob/v0.3.0/LICENSE)（GPL-3.0-only）で提供しています。Microsoft Store で入手した場合も、同じライセンスが適用されます。

## 保存した画像は自由に使えますか？

NiceShot を使って撮影・編集したことだけを理由に、画像に GPL が適用されることはありません。自分で作った画像は、仕事の資料や販売するマニュアルにも使えます。画面に写った第三者の著作物や個人情報には、それぞれの権利や利用条件が引き続き適用されます。

## アプリの利用・改変・再配布

個人利用にも商用利用にも使えます。GPLv3 の条件に従って、NiceShot 本体を複製、改変、再配布できます。改変版を配布する場合は、改変内容と日付を明示し、GPLv3 の下で配布してください。実行形式を配布するときは、対応するソースコードも GPLv3 の定める方法で提供してください。

## この版のソースを入手する

「設定 → About」に `1.0.0-dev` と表示される Store 版は **0.3.0.0** です。[リリース v0.3.0](https://github.com/microom/NiceShot-OSS/releases/tag/v0.3.0) から以下の2つのファイルを追加料金なしで取得できます。

- [NiceShot 本体のソース（ZIP）](https://github.com/microom/NiceShot-OSS/releases/download/v0.3.0/NiceShot-0.3.0-source.zip) — アイコン、ビルド用スクリプト、テスト、ライセンス原文を含みます。
- [Qt 関連のソース（ZIP）](https://github.com/microom/NiceShot-OSS/releases/download/v0.3.0/NiceShot-Qt-6.8.3-sources.zip) — Qt、PySide6、Shiboken6 のソースと Public Suffix List の原データ、入手先、検証用ハッシュを含みます。

[ビルドとライブラリの差し替え手順](https://github.com/microom/NiceShot-OSS/blob/v0.3.0/BUILD.md)に沿って、Store の購入や署名鍵なしで通常版をビルドして実行できます。

## 第三者のソフトウェア

- **Qt、PySide6、Shiboken6** は [LGPLv3](https://github.com/microom/NiceShot-OSS/blob/v0.3.0/assets/licenses/LGPL-3.0-only.txt) で利用しています。これらのライブラリを改変・交換し、変更をデバッグするためにアプリをリバースエンジニアリングできます。
- **Python、Pillow など**には、それぞれのライセンスが適用されます。[第三者ソフトウェアの一覧と入手先](https://github.com/microom/NiceShot-OSS/blob/v0.3.0/THIRD_PARTY.md) およびアプリの「設定 → ライセンス」をご覧ください。
- **Microsoft Visual C++ ランタイム**は、この版では Microsoft Store が別の依存パッケージとして提供します。Microsoft のライセンス条件が適用されます。

本ページは概要です。権利、条件、保証の範囲は各ライセンスの原文に従います。NiceShot 本体は、適用法令で認められる範囲で無保証です。
