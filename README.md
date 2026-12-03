# 自動スクショPDF化

ビューアのページを自動で送り、指定範囲の画像を順番に1つのPDFにまとめます。

[ZIPをダウンロード](https://github.com/mk-0515/auto-screenshot-to-pdf/archive/refs/heads/main.zip) · [改善点を投稿する](https://github.com/mk-0515/auto-screenshot-to-pdf/issues/new?template=feedback.yml)

## ダウンロードと解凍

GitHubのトップで **Code → Download ZIP** を選び、ZIPを解凍します。解凍したフォルダにある起動ファイルを、OSに合わせて選びます。

![GitHubのCodeメニューからDownload ZIPを選ぶ図](guide-download.png)

## Windowsで使う

### 1. アプリを起動する

[Windows用のPython](https://www.python.org/downloads/windows/)をインストールします。解凍したフォルダをエクスプローラーで開き、アドレスバーに `powershell` と入力して Enter を押します。開いたPowerShellで次のコマンドを順に実行します。

```powershell
python --version
python -m pip install keyboard pyautogui pygetwindow pillow img2pdf
python app.py
```

最初のインストールは1回だけです。次回からは解凍したフォルダで `python app.py` を実行します。

### 2. まず3枚だけ撮ってみる

![Windows版の画面。右送り、撮影範囲、3枚を設定した例](guide-windows.jpg)

1. 撮りたいビューアで最初のページを開きます。ツールの **対象ウィンドウ名** に、ウィンドウのタイトルに含まれる文字を入力します。画面例では `Sample Viewer` です。
2. **PDF名** と **保存先** を設定し、**ページ送り方向** の「左」「右」から次のページに進む方を選びます。ページの描画が遅い場合は **待機時間** を長めにします。
3. **範囲を選択** を押し、画面が暗くなったら撮りたい部分をドラッグします。本文が見えるよう、選択前にツールのウィンドウを避けて配置します。
4. **ページ数指定** に `3` を入力して **実行** を押します。ビューアが前面に出て、3回の撮影が終わると、指定した保存先にPDFができます。途中で終えるときは **停止してPDF化** を押します。
5. PDFを開き、ページ順と切り抜き範囲を確認します。1回の撮影がPDFの1ページなので、見開きで撮れば見開きのまま入ります。

ページが進まないときは、ビューアの本文をクリックしてから矢印キーでめくれることを確認し、送り方向を合わせます。PDFに同じ画面が繰り返し入る場合は、待機時間を長くして試します。Windows版では、PDFに使ったスクリーンショットは作成後に削除されます。

## Mac・Linuxで使う（試作版）

MacとLinuxの実機での撮影は未確認です。Linuxの試作版は **X11** セッション向けです。

### 1. OS別の起動ファイルを実行する

#### Mac

Tkinterが使える [macOS用のPython](https://www.python.org/downloads/macos/)を用意します。ターミナルで、解凍したフォルダに移動してから実行します。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'Pillow>=12.1' img2pdf pyobjc-framework-Cocoa pyobjc-framework-Quartz pyobjc-framework-ApplicationServices
python app_macos.py
```

最初に撮影するときは、macOSの **システム設定 → プライバシーとセキュリティ** で、起動元のターミナルまたはPythonに **画面収録** と **アクセシビリティ** を許可します。必要に応じてアプリを開き直します。

#### Linux（X11）

Ubuntu・Debianの場合は、ターミナルで解凍したフォルダに移動してから実行します。`echo "$XDG_SESSION_TYPE"` で現在のセッションを確認できます。

```sh
sudo apt install python3-tk python3-venv wmctrl xdotool
python3 -m venv .venv
source .venv/bin/activate
python -m pip install pillow img2pdf
python app_linux.py
```

起動後は、上のWindows版と同じく、対象ウィンドウ名・送り方向・撮影範囲・枚数を設定します。試作版では **範囲を選択** を押すと対象を前面に出してプレビューを開きます。そこで範囲をドラッグし、**実行** を押したあとにPDFの保存先を選びます。

## 実際に使って気づいたことを投稿する

1. GitHubにログインし、[改善点フォーム](https://github.com/mk-0515/auto-screenshot-to-pdf/issues/new?template=feedback.yml)を開きます。
2. **Add a title** に短い題名を書きます。使ったOSとビューアを選び、困った操作とどうなると使いやすいかを書きます。不具合なら再現手順やエラーも添えられます。
3. **Create** を押すと、公開Issueとして投稿されます。再現例には公開できる画像やデータを使ってください。

![改善点フォームの入力例。短い題名、OS、ビューア、困った点を書き、Createで投稿](guide-feedback.png)
