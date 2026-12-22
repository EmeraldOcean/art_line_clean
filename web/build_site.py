"""웹 버전 사이트 조립 (M8, D-22): GUI 화면 파일 + web/ 파일 + Python 코드 묶음(app.zip) → 폴더 하나.

실행: uv run python web/build_site.py [출력 폴더]   (기본 output/site)
화면과 처리 코드는 데스크톱 GUI와 같은 파일을 쓴다. 표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "lineclean" / "gui" / "static"
WEB = ROOT / "web"
PYODIDE_VERSION = "314.0.8"
PYODIDE_URL = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"
# 데스크톱 창·로컬 서버 전용 (pywebview, http.server)
DESKTOP_ONLY = {"app.py", "devserver.py", "__main__.py"}


def _replace_once(text: str, old: str, new: str) -> str:
  if text.count(old) != 1:
    raise ValueError(f"index.html에서 {old!r}을(를) 정확히 한 번 찾지 못했습니다 (web/build_site.py를 함께 고치세요).")
  return text.replace(old, new)


def web_index(html: str, pyodide_url: str) -> str:
  """GUI의 index.html을 웹 버전으로: 모드 표시, 로딩 화면 스타일, bridge.js를 app.js 앞에 넣는다."""
  html = _replace_once(html, '<html lang="ko">', f'<html lang="ko" data-mode="web" data-pyodide="{pyodide_url}">')
  html = _replace_once(html, "</head>", '<link rel="stylesheet" href="web.css">\n</head>')
  return _replace_once(html, '<script src="app.js">', '<script src="bridge.js"></script>\n<script src="app.js">')


def app_files() -> list[Path]:
  """app.zip에 넣을 파일. 저장소와 같은 폴더 구조로 넣는다 (config.py가 템플릿을 상대 위치로 찾음)."""
  code = [p for p in sorted((ROOT / "src" / "lineclean").rglob("*.py")) if p.name not in DESKTOP_ONLY]
  return [*code, ROOT / "lineclean.default.toml"]


def build(out: Path, pyodide_url: str = PYODIDE_URL) -> Path:
  out.mkdir(parents=True, exist_ok=True)
  for path in (STATIC / "app.js", STATIC / "style.css", WEB / "bridge.js", WEB / "worker.js", WEB / "web.css"):
    shutil.copyfile(path, out / path.name)
  html = (STATIC / "index.html").read_text(encoding="utf-8")
  (out / "index.html").write_text(web_index(html, pyodide_url), encoding="utf-8")
  with zipfile.ZipFile(out / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for path in app_files():
      z.write(path, path.relative_to(ROOT).as_posix())
  return out


def main() -> None:
  parser = argparse.ArgumentParser(description="웹 버전 사이트를 조립한다")
  parser.add_argument("out", nargs="?", type=Path, default=ROOT / "output" / "site")
  parser.add_argument("--pyodide-url", default=PYODIDE_URL, help="Pyodide 배포본 주소 (끝에 / 포함)")
  args = parser.parse_args()
  print(f"사이트를 만들었습니다: {build(args.out, args.pyodide_url)}")


if __name__ == "__main__":
  main()
