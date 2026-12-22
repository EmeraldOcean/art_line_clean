"""웹 버전 사이트 조립 (web/build_site.py, M8·D-22). 브라우저 실행은 여기서 확인하지 않는다."""

import importlib.util
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def build_site():
  spec = importlib.util.spec_from_file_location("build_site", ROOT / "web" / "build_site.py")
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


@pytest.fixture(scope="module")
def site(build_site, tmp_path_factory):
  return build_site.build(tmp_path_factory.mktemp("site"))


def test_site_uses_same_screen_files_as_desktop(site, build_site):
  assert {p.name for p in site.iterdir()} == {
      "index.html", "app.js", "style.css", "bridge.js", "worker.js", "web.css", "app.zip"}
  for name in ("app.js", "style.css"):
    assert (site / name).read_bytes() == (build_site.STATIC / name).read_bytes()


def test_index_loads_bridge_before_app(site, build_site):
  html = (site / "index.html").read_text(encoding="utf-8")
  assert 'data-mode="web"' in html
  assert f'data-pyodide="{build_site.PYODIDE_URL}"' in html
  assert 0 < html.index("bridge.js") < html.index("app.js")


def test_build_fails_when_index_changes_shape(build_site):
  with pytest.raises(ValueError, match="build_site.py"):
    build_site.web_index("<html><head></head></html>", "x/")


def test_app_zip_runs_without_desktop_modules(site, tmp_path):
  """app.zip만으로 GuiApi가 열리고 파라미터 설명도 읽힌다. 데스크톱 전용 모듈은 들어 있지 않다."""
  with zipfile.ZipFile(site / "app.zip") as z:
    names = z.namelist()
    z.extractall(tmp_path)
  assert not [n for n in names if n.endswith(("app.py", "devserver.py", "__main__.py", ".js", ".html"))]
  code = (
      "import sys; sys.path.insert(0, sys.argv[1])\n"
      "import lineclean; assert lineclean.__file__.startswith(sys.argv[1])\n"
      "from lineclean.gui.api import GuiApi\n"
      "s = GuiApi(web=True).schema()\n"
      "assert all(p['doc'] for sec in s['sections'] for p in sec['params'])\n"
      "assert 'webview' not in sys.modules\n")
  subprocess.run([sys.executable, "-c", code, str(tmp_path / "src")], check=True, cwd=tmp_path)
