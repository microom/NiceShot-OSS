"""Build and replace the local development app, keeping the old bundle until startup succeeds."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
APP = Path('/Applications/NiceShot.app')
EXECUTABLE = Path('Contents/MacOS/NiceShot')


def signature(app):
    if app.is_symlink() or not (app / EXECUTABLE).is_file():
        raise RuntimeError(f'更新対象を確認できません。{app}')
    subprocess.run(['codesign', '--verify', '--deep', '--strict', app], check=True)
    rule = subprocess.check_output(['codesign', '-dr', '-', app], text=True)
    if 'identifier "local.niceshot.app"' not in rule or 'anchor apple generic' not in rule:
        raise RuntimeError('開発署名またはバンドル ID を確認してください。')
    return rule


def processes(app):
    output = subprocess.check_output(['ps', '-axww', '-o', 'pid=,comm='], text=True)
    matches = []
    for line in output.splitlines():
        fields = line.split(None, 1)
        if len(fields) == 2 and fields[1] == str(app / EXECUTABLE):
            matches.append(int(fields[0]))
    return matches


def stop(app):
    for pid in processes(app):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    for _ in range(40):
        if not processes(app):
            return
        time.sleep(0.2)
    raise RuntimeError(f'終了できません。{app}')


def launch(app):
    subprocess.run(['open', '-g', app], check=True, timeout=20)
    time.sleep(3)
    if not processes(app):
        raise RuntimeError(f'起動を確認できません。{app}')


def replace(app, candidate):
    old = candidate.parent / 'previous.app'
    installed = app.exists() or app.is_symlink()
    new_rule = signature(candidate)
    if installed and signature(app) != new_rule:
        raise RuntimeError('署名の要件が異なるため、既存の NiceShot をそのまま残します。')

    previous = [item for item in (app, ROOT / 'dist/NiceShot.app') if processes(item)]
    moved = False
    try:
        for item in previous:
            stop(item)
        if installed:
            app.rename(old)
        candidate.rename(app)
        moved = True
        subprocess.run([app / EXECUTABLE, '--smoke-test'], check=True, timeout=30)
        launch(app)
    except BaseException:
        if moved:
            stop(app)
            app.rename(candidate)
        if old.exists():
            old.rename(app)
        for item in previous:
            if not processes(item):
                launch(item)
        raise


def install():
    print('更新時に NiceShot が終了し、履歴と未保存の編集内容は消えます。', flush=True)
    subprocess.run([sys.executable, '-m', 'unittest', '-q'], cwd=ROOT, check=True,
                   env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
    # Keep the build separate from a possibly running dist/NiceShot.app.
    with tempfile.TemporaryDirectory(dir=ROOT / 'build') as tmp:
        for name in ('src', 'assets', 'scripts'):
            shutil.copytree(ROOT / name, Path(tmp) / name, ignore=shutil.ignore_patterns('__pycache__'))
        subprocess.run([sys.executable, 'scripts/build.py'], cwd=tmp, check=True)
        # Stage on the same volume so the bundle moves use rename, even on external checkouts.
        stage = Path(tempfile.mkdtemp(prefix='.NiceShot-', dir=APP.parent))
        candidate = stage / APP.name
        try:
            subprocess.run(['ditto', Path(tmp) / 'dist' / APP.name, candidate], check=True)
            replace(APP, candidate)
        except BaseException:
            if (stage / 'previous.app').exists():
                print(f'復旧用の旧版を残しました。{stage / "previous.app"}', file=sys.stderr)
            else:
                shutil.rmtree(stage)
            raise
        shutil.rmtree(stage)
    print(f'更新と起動を確認しました。{APP}')


if __name__ == '__main__':
    if sys.platform != 'darwin':
        sys.exit('macOS 専用です。')
    import fcntl
    (ROOT / 'build').mkdir(exist_ok=True)
    with (ROOT / 'build/install-mac.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('すでに NiceShot を更新中です。')
        install()
