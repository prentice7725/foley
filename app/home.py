"""모델과 색인을 두는 폴더. 라이브러리 경로를 정하기 전에도 불러올 수 있다."""

import os
from pathlib import Path


def data_home():
    default = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "Foley"
    return Path(os.environ.get("FOLEY_HOME", default)).expanduser().resolve()
