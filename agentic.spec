# PyInstaller spec. ffmpeg is bundle data; the owner does not install it.
from agent_project.ffmpeg_path import ffmpeg_datas

datas = ffmpeg_datas()
hiddenimports = ["imageio_ffmpeg"]

a = Analysis(
    ["src/agent_project/__main__.py"],
    pathex=["src"],
    datas=datas,
    hiddenimports=hiddenimports,
)
