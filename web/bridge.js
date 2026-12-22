// 화면(app.js)과 계산 Worker를 잇는다 (M8, D-22). app.js보다 먼저 실행한다.
// window.linecleanWeb.api.<메서드>(...)는 데스크톱의 pywebview.api와 같은 응답을 돌려준다.
"use strict";

window.linecleanWeb = (() => {
  const worker = new Worker("worker.js", { type: "module" });
  const STALE = { stale: true };
  let queue = [];      // 아직 Worker에 보내지 않은 요청
  let active = null;   // 계산 중인 요청
  let ready = false;
  let lastId = 0;

  // ====================================================== 로딩 화면
  const boot = document.createElement("div");
  boot.className = "boot";
  boot.innerHTML = `
    <div class="boot-card" role="status">
      <div class="boot-title">lineclean</div>
      <div class="boot-bar"><i></i></div>
      <div class="boot-text">준비하는 중</div>
      <div class="boot-note">처음 열 때 약 34MB를 내려받습니다. 그림은 이 브라우저 밖으로 나가지 않습니다.</div>
      <button class="btn primary" hidden>다시 시도</button>
    </div>`;
  document.body.append(boot);
  const bootText = boot.querySelector(".boot-text");
  boot.querySelector("button").addEventListener("click", () => location.reload());

  function fail(reason) {
    ready = false;
    boot.hidden = false;
    boot.classList.add("failed");
    boot.querySelector("button").hidden = false;
    bootText.textContent = "실행하지 못했습니다. " + reason;
  }

  // ====================================================== 요청 순서
  // Worker는 한 번에 하나만 계산한다. 새 계산(process)이 오면 기다리던 옛 계산·검사는
  // 시작하지 않고 버린다. app.js는 {stale: true} 응답을 무시한다.
  const REPLACED = new Set(["process", "checks", "view"]);

  function request(method, args) {
    return new Promise((resolve) => {
      if (method === "process") {
        for (const q of queue) if (REPLACED.has(q.method)) q.resolve(STALE);
        queue = queue.filter((q) => !REPLACED.has(q.method));
      }
      queue.push({ id: ++lastId, method, args, resolve });
      pump();
    });
  }

  function pump() {
    if (!ready || active || !queue.length) return;
    active = queue.shift();
    worker.postMessage({ id: active.id, method: active.method, args: active.args });
  }

  worker.onmessage = ({ data }) => {
    if (data.progress) { bootText.textContent = data.progress; return; }
    if (data.fatal) { fail(data.fatal); return; }
    if (data.ready) { ready = true; boot.hidden = true; pump(); return; }
    const done = active;
    active = null;
    if (data.files && data.files.length) {
      data.files.forEach(download);
      data.result.folder = "브라우저의 다운로드 폴더를 확인하세요.";
    }
    done.resolve(data.result);
    pump();
  };
  worker.onerror = (e) => fail(e.message || "이 브라우저에서는 실행할 수 없습니다.");
  worker.postMessage({ init: { pyodide: document.documentElement.dataset.pyodide } });

  // ====================================================== 파일
  function download({ name, data }) {
    const url = URL.createObjectURL(new Blob([data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  function pickFile() {
    return new Promise((resolve) => {
      const input = document.createElement("input");
      input.type = "file";
      input.accept = "image/png";
      input.addEventListener("change", () => resolve(input.files[0]));
      input.addEventListener("cancel", () => resolve(null));
      input.click();
    });
  }

  function readDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(file);
    });
  }

  async function openDialog() {
    const file = await pickFile();
    return file ? request("open_bytes", [file.name, await readDataUrl(file)]) : { cancelled: true };
  }

  const api = new Proxy({}, {
    get: (_, method) => (method === "open_dialog" ? openDialog : (...args) => request(method, args)),
  });
  return { api };
})();
