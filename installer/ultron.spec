# Builds dist/Ultron/Ultron.exe:  python -m PyInstaller installer/ultron.spec --noconfirm
from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata

root = SPECPATH + "/.."
datas = [(f"{root}/web/dist", "web/dist"), (f"{root}/packs", "packs"), (f"{root}/evals/results", "evals/results"),
         (f"{root}/tools/allowlist.json", "tools"), (f"{root}/tools/sample.json", "tools"), (f"{root}/desktop/spotter", "desktop/spotter")]
binaries, hidden = [], ["win32timezone", "tkinter", "pystray._win32"]
for package in ("kokoro_onnx", "espeakng_loader", "phonemizer", "language_tags", "fastmcp", "winrt", "_sounddevice_data", "key_value", "sherpa_onnx", "sentencepiece"):
    try:
        d, b, h = collect_all(package)
        datas += d; binaries += b; hidden += h
    except Exception as problem:
        print("skipped", package, problem)
datas += collect_data_files("faster_whisper") + collect_data_files("webview")
for package in ("fastmcp", "fastmcp-slim", "mcp", "kokoro-onnx", "phonemizer"):
    try:
        datas += copy_metadata(package)
    except Exception as problem:
        print("no metadata", package, problem)

a = Analysis([f"{root}/installer/start.py"], pathex=[root], datas=datas, binaries=binaries, hiddenimports=hidden,
             excludes=["pytest", "matplotlib", "torch", "tensorflow", "PyQt5", "PyQt6", "PySide6", "IPython"])
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="Ultron", console=False, icon=f"{root}/installer/ultron.ico", upx=False)
COLLECT(exe, a.binaries, a.datas, name="Ultron", upx=False)
