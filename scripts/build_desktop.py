"""Build the Windows desktop bundle with build-only tools under .cache."""
from pathlib import Path
import os
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[1]
CACHE = PROJECT / '.cache' / 'desktop-build'
TOOLS = CACHE / 'tools'


def build():
    CACHE.mkdir(parents=True, exist_ok=True)
    if not (TOOLS / 'PyInstaller').is_dir() or not (TOOLS / 'PIL').is_dir():
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--target', str(TOOLS),
                        'pyinstaller==6.22.3', 'Pillow'], check=True)
    sys.path.insert(0, str(TOOLS))
    from PIL import Image, ImageDraw
    icon = CACHE / 'Jarvis.ico'
    logo = Image.new('RGBA', (256, 256))
    draw = ImageDraw.Draw(logo)
    draw.ellipse((4, 4, 252, 252), fill='#211d2d')
    draw.arc((12, 12, 244, 244), -20, 310, fill='#c29aff', width=11)
    draw.ellipse((209, 47, 232, 70), fill='#c29aff')
    draw.line([(91, 74), (182, 74)], fill='#f0eafa', width=22)
    draw.line([(153, 74), (153, 146)], fill='#f0eafa', width=22)
    draw.arc((64, 96, 164, 196), 0, 180, fill='#f0eafa', width=22)
    logo.save(icon)
    args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onedir', '--windowed',
            '--noupx', '--log-level', 'WARN', '--name', 'JARVIS', '--icon', icon,
            '--add-data', f'{icon};.', '--specpath', CACHE, '--workpath', CACHE / 'work',
            '--distpath', CACHE / 'dist']
    for module in ('torch', 'faster_whisper', 'onnxruntime', 'openwakeword', 'sounddevice',
                   'numpy', 'jarvis.handsfree', 'jarvis.voice', 'PIL'):
        args.extend(['--exclude-module', module])
    subprocess.run([*args, PROJECT / 'scripts/desktop_app.py'], cwd=PROJECT,
                   env=dict(os.environ, PYTHONPATH=f'{TOOLS};{PROJECT}'), check=True)


if __name__ == '__main__':
    build()
