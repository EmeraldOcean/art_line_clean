// 계산 담당 Web Worker (M8, D-22): Pyodide 안에서 데스크톱과 같은 GuiApi를 돌린다.
// 화면(bridge.js)과 주고받는 메시지
//   받음: {init: {pyodide}} 한 번, 그다음 {id, method, args}
//   보냄: {progress: 글}, {ready: true}, {fatal: 이유}, {id, result, files?}
// 그림은 이 브라우저 안에만 있다. 네트워크 요청은 Pyodide·라이브러리·app.zip을 받을 때뿐이다.

const PACKAGES = ["numpy", "scipy", "pillow", "scikit-image", "lazy-loader", "packaging"];

const SETUP = `
import json, os, sys
sys.path.insert(0, "/app/src")
os.makedirs("/work", exist_ok=True)
os.chdir("/work")

from lineclean.gui.api import GuiApi

_api = GuiApi(web=True)

def _call(method, args):
  try:
    result = getattr(_api, method)(*json.loads(args))
  except MemoryError:
    result = {"error": "메모리가 모자라 계산하지 못했습니다. 더 작은 그림으로 해 보세요."}
  except Exception as e:
    result = {"error": f"{type(e).__name__}: {e}"}
  return json.dumps(result, ensure_ascii=False)

_call
`;

let pyodide = null;
let call = null;

async function start(base) {
  postMessage({ progress: "Python 실행 환경을 받는 중 (1/3)" });
  const { loadPyodide } = await import(base + "pyodide.mjs");
  pyodide = await loadPyodide({ indexURL: base });

  postMessage({ progress: "이미지 처리 라이브러리를 받는 중 (2/3)" });
  // 이름으로 받으면 쓰지 않는 의존성(matplotlib 등)까지 따라오므로 필요한 파일만 주소로 받는다
  const urls = PACKAGES.map((name) => base + pyodide.lockfile.packages[name].file_name);
  const loaded = await pyodide.loadPackage(urls);
  if (loaded.length < PACKAGES.length) throw new Error("라이브러리를 모두 받지 못했습니다.");

  postMessage({ progress: "프로그램을 준비하는 중 (3/3)" });
  const app = await fetch("app.zip");
  if (!app.ok) throw new Error(`app.zip을 받지 못했습니다 (${app.status}).`);
  pyodide.unpackArchive(await app.arrayBuffer(), "zip", { extractDir: "/app" });
  call = pyodide.runPython(SETUP);
}

// 저장 결과를 꺼내고 가상 파일은 지운다 (메모리를 비우고, 다음 저장도 같은 이름으로 시작)
function takeFiles(paths) {
  return paths.map((path) => {
    const data = pyodide.FS.readFile(path);
    pyodide.FS.unlink(path);
    return { name: path.split("/").pop(), data };
  });
}

onmessage = async ({ data }) => {
  if (data.init) {
    try {
      await start(data.init.pyodide);
      postMessage({ ready: true });
    } catch (e) {
      postMessage({ fatal: String(e.message || e) });
    }
    return;
  }
  try {
    const result = JSON.parse(call(data.method, JSON.stringify(data.args)));
    const files = data.method === "save" && result.files ? takeFiles(result.files) : [];
    postMessage({ id: data.id, result, files });
  } catch (e) {
    // Python 예외는 _call이 처리하므로 여기 오면 Pyodide 자체가 멈춘 것이다 (주로 메모리 부족)
    postMessage({ fatal: "계산이 멈췄습니다. 그림이 너무 크면 메모리가 모자랄 수 있습니다.\n" + String(e.message || e).slice(0, 200) });
  }
};
