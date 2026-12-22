"""GUI 결과 저장 (Qt 없음).

원본 보호: 입력 폴더·samples/input/ 안이나 기존 파일에는 쓰지 않는다 (io.check_output_path).
하나라도 쓸 수 없으면 아무것도 쓰지 않는다. 비생성 위반이 있으면 저장하지 않는다 (절대 원칙 1, D-20).
"""

from __future__ import annotations

import io as stdio
import shlex
from dataclasses import dataclass
from pathlib import Path

from lineclean.compare import make_sheet
from lineclean.config import Config, config_to_toml
from lineclean.io import OutputPathError, check_output_path, file_sha256, save_rgba
from lineclean.pipeline import Check, Options, StageResult


class ExportError(Exception):
  """저장할 수 없다 (이유는 메시지에)."""


@dataclass
class ExportPlan:
  png: Path
  sheet: Path | None
  settings: Path | None

  @property
  def targets(self) -> list[Path]:
    return [p for p in (self.png, self.sheet, self.settings) if p is not None]


def plan_export(png: Path, sheet: bool, settings: bool) -> ExportPlan:
  png = Path(png)
  if png.suffix.lower() != ".png":
    png = png.with_name(png.name + ".png")
  return ExportPlan(
      png=png,
      sheet=png.with_name(f"{png.stem}_compare.png") if sheet else None,
      settings=png.with_name(f"{png.stem}_settings.toml") if settings else None,
  )


def stage_summary(options: Options) -> str:
  """저장할 때 켠 단계 (설정 파일에는 단계 켜기·고른 후보가 없으므로 머리말에 적는다)."""
  if options.merge == "pick":
    merge = "고르기 " + (", ".join(str(i) for i in sorted(options.merge_ids)) or "(없음)")
  else:
    merge = {"auto": "자동", "off": "끄기"}[options.merge]
  onoff = lambda b: "켬" if b else "끔"
  return f"덧그림 병합 {merge} · 떨림 완화 {onoff(options.smooth)} · 다시 그리기 {onoff(options.render)}"


def gui_command(input_path: Path, settings: Path | None) -> str:
  """저장한 설정으로 GUI를 다시 여는 명령."""
  parts = ["uv", "run", "python", "-m", "lineclean.gui", str(input_path)]
  if settings is not None:
    parts += ["--config", str(settings)]
  return " ".join(shlex.quote(p) for p in parts)


def export_result(stages: StageResult, checks: list[Check], cfg: Config, options: Options,
                  input_path: Path, input_hash: str, plan: ExportPlan, names_only: bool = False) -> list[Path]:
  """결과를 저장하고 쓴 파일 목록을 돌려준다. 문제가 있으면 아무것도 쓰지 않고 ExportError.

  names_only: 설정 머리말에 경로 대신 파일 이름만 적는다 (웹 버전은 실제 경로를 모른다).
  """
  bad = [c for c in checks if c.name == "nongeneration" and not c.ok]
  if bad:
    raise ExportError(f"{bad[0].message} — 원본에 없는 잉크가 있어 저장하지 않습니다.")
  if file_sha256(input_path) != input_hash:
    raise ExportError("입력 파일이 연 뒤에 바뀌었습니다. 다시 열어 주세요.")
  protected = [Path(input_path).parent]
  targets = plan.targets
  try:
    for path in targets:
      check_output_path(path, protected)
  except OutputPathError as e:
    raise ExportError(str(e)) from None
  if len({p.resolve() for p in targets}) != len(targets):
    raise ExportError("저장할 파일 경로가 서로 겹칩니다.")

  written = [save_rgba(stages.rgba, plan.png, protected)]
  if plan.sheet is not None:
    buf = stdio.BytesIO()
    make_sheet(stages.original, stages.rgba).save(buf, format="PNG")
    written.append(_write_new(plan.sheet, buf.getvalue()))
  if plan.settings is not None:
    shown = (lambda p: Path(p.name)) if names_only else (lambda p: p)
    source, settings = shown(Path(input_path)), shown(plan.settings)
    header = (f"lineclean GUI에서 저장한 설정\n"
              f"원본: {source}\n"
              f"결과: {shown(plan.png)}\n"
              f"단계: {stage_summary(options)}\n"
              f"이 설정으로 다시 열기 (단계는 위와 같이 켜기):\n  {gui_command(source, settings)}")
    written.append(_write_new(plan.settings, config_to_toml(cfg, header).encode("utf-8")))
  return written


def _write_new(path: Path, data: bytes) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  with open(path, "xb") as f:  # 기존 파일이면 실패 (덮어쓰기 금지)
    f.write(data)
  return path
