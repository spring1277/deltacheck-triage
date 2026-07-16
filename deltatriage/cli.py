"""DeltaTriage 명령행 인터페이스.

  python -m deltatriage.cli synth    --out data/demo.csv
  python -m deltatriage.cli run      --csv data/demo.csv --html reports/worklist.html
  python -m deltatriage.cli evaluate --csv data/demo.csv
  python -m deltatriage.cli demo     # 합성→스코어→평가→HTML 한 번에
"""
from __future__ import annotations

import argparse
import os

import pandas as pd

import yaml

from .config import load_config
from .evaluate import evaluate, format_report
from .pipeline import run_pipeline, worklist
from .report import save_html, save_wbit_html
from .synth import generate, split_labels
from .wbit import wbit_worklist


def _ensure_dir(path: str) -> None:
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)


def cmd_synth(args) -> None:
    df = generate(n_patients=args.patients, swap_rate=args.swap_rate, seed=args.seed)
    _ensure_dir(args.out)
    df.to_csv(args.out, index=False, encoding="utf-8-sig")
    n_swap = int(df["is_swap"].sum())
    print(f"[synth] {len(df)} 검체 / {df['patient_id'].nunique()} 환자 / "
          f"바뀜 라벨 {n_swap}건 → {args.out}")


def cmd_run(args) -> None:
    cfg = load_config(args.config)
    df = pd.read_csv(args.csv)
    unlabeled, _ = split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    wl = worklist(scored, top_k=args.top_k)
    if args.html:
        _ensure_dir(args.html)
        save_html(wl, args.html)
        print(f"[run] 워크리스트 HTML → {args.html}")
    if args.out:
        _ensure_dir(args.out)
        wl.to_csv(args.out, index=False, encoding="utf-8-sig")
        print(f"[run] 워크리스트 CSV → {args.out}")
    with pd.option_context("display.max_colwidth", 60, "display.width", 200):
        print(wl.head(args.top_k or 15).to_string(index=False))


def cmd_wbit(args) -> None:
    """Build the dedicated, human-review-only WBIT queue from a CSV export."""
    cfg = load_config(args.config)
    df = pd.read_csv(args.csv)
    unlabeled, _ = split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    wl = wbit_worklist(scored, top_k=args.top_k)
    if args.html:
        _ensure_dir(args.html)
        save_wbit_html(wl, args.html)
        print(f"[wbit] 전용 HTML → {args.html}")
    if args.out:
        _ensure_dir(args.out)
        wl.to_csv(args.out, index=False, encoding="utf-8-sig")
        print(f"[wbit] 전용 CSV → {args.out}")
    with pd.option_context("display.max_colwidth", 60, "display.width", 220):
        print(wl.head(args.top_k or 15).to_string(index=False))


def cmd_evaluate(args) -> None:
    cfg = load_config(args.config)
    df = pd.read_csv(args.csv)
    unlabeled, labels = split_labels(df)
    if labels is None:
        raise SystemExit("[evaluate] 라벨(is_swap) 컬럼이 없습니다. synth 데이터로 평가하세요.")
    scored = run_pipeline(unlabeled, cfg)
    m = evaluate(scored, labels, top_k=args.top_k)
    print(format_report(m))


def cmd_demo(args) -> None:
    cfg = load_config(args.config)
    df = generate(n_patients=args.patients, swap_rate=args.swap_rate, seed=args.seed)
    _ensure_dir("data/demo.csv")
    df.to_csv("data/demo.csv", index=False, encoding="utf-8-sig")
    unlabeled, labels = split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    wl = worklist(scored)
    _ensure_dir("reports/worklist.html")
    save_html(wl, "reports/worklist.html")
    m = evaluate(scored, labels, top_k=args.top_k)
    print(format_report(m))
    print("데모 산출물: data/demo.csv, reports/worklist.html")


def _hemato_config_path() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "config", "analytes_hemato.yaml")


def cmd_hemato_demo(args) -> None:
    """진단혈액 전체 패널(CBC+감별+응고) 합성→스코어→평가→HTML 일괄."""
    from . import hematosynth
    cfg = load_config(args.config or _hemato_config_path())
    df = hematosynth.generate(n_patients=args.patients, swap_rate=args.swap_rate, seed=args.seed)
    _ensure_dir("data/hemato_demo.csv")
    df.to_csv("data/hemato_demo.csv", index=False, encoding="utf-8-sig")
    unlabeled, labels = hematosynth.split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    wl = worklist(scored)
    _ensure_dir("reports/hemato_worklist.html")
    save_html(wl, "reports/hemato_worklist.html")
    m = evaluate(scored, labels, top_k=args.top_k)
    print(format_report(m))
    print("데모 산출물: data/hemato_demo.csv, reports/hemato_worklist.html")


def _integrated_config_path() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "config", "analytes_integrated.yaml")


def cmd_integrated_demo(args) -> None:
    """통합(진단혈액+임상화학) 합성→draw 단위 교차확인→두 라벨 처분→HTML 일괄.

    같은 환자의 혈액·화학을 다른 바코드·유사 시간대로 생성하고, 두 환자의 draw 전체를
    교환한 WBIT를 draw 단위로 묶어 잡는다(검체 단위로는 놓치는 교차패턴).
    """
    from . import integratedsynth as isyn
    cfg = load_config(args.config or _integrated_config_path())
    df = isyn.generate(n_patients=args.patients, swap_rate=args.swap_rate, seed=args.seed)
    _ensure_dir("data/integrated_demo.csv")
    df.to_csv("data/integrated_demo.csv", index=False, encoding="utf-8-sig")
    unlabeled, labels = isyn.split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    wl = worklist(scored)
    _ensure_dir("reports/integrated_worklist.html")
    save_html(wl, "reports/integrated_worklist.html")

    # draw(접수시간대) 단위 WBIT 포착 — 혈액+화학을 묶어 평가.
    m = scored.merge(labels[["sample_id", "is_swap", "draw"]], on="sample_id")
    swap = set(m.groupby("draw")["is_swap"].max().pipe(lambda x: x[x == 1].index))
    susp = set(m.groupby("draw")["wbit_suspect"].max().pipe(lambda x: x[x].index))
    tp = len(swap & susp)
    n_blood = int((df["panel"] == "hemato").sum())
    n_chem = int((df["panel"] == "chem").sum())
    disp = scored["review_disposition"].value_counts().to_dict()
    print("=== 통합(진단혈액+임상화학) 데모 ===")
    print(f"검체 {len(df)} (혈액 {n_blood} + 화학 {n_chem}) / 환자 {df['patient_id'].nunique()} "
          f"/ draw(접수시간대) {df['draw'].nunique()}")
    print(f"draw 단위 WBIT: 교환 {len(swap)}건 중 포착 {tp}건 "
          f"(민감도 {round(100 * tp / max(len(swap), 1))}%), WBIT의심 draw {len(susp)}")
    print(f"검토 처분: 우선 육안 {disp.get('우선 육안', 0)} / "
          f"자동승인 후보 {disp.get('자동승인 후보', 0)} / 델타없음 {disp.get('델타없음', 0)}")
    print("* simulated WBIT (실제 임상 성능 아님). 데모 산출물: "
          "data/integrated_demo.csv, reports/integrated_worklist.html")


def cmd_calibrate(args) -> None:
    """과거 데이터로 하루 검토량에 맞는 위험점수 컷오프를 캘리브레이션."""
    from .calibrate import calibrate, format_report
    cfg = load_config(args.config)
    df = pd.read_csv(args.csv)
    unlabeled, labels = split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    result = calibrate(scored, capacity_per_day=args.capacity_per_day,
                       span_days=args.span_days, labels=labels)
    report = format_report(result)
    print(report)
    if args.out:
        _ensure_dir(args.out)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write("# 임계값 캘리브레이션\n\n```\n" + report + "\n```\n")
        print(f"[calibrate] 리포트 → {args.out}")


def cmd_ingest(args) -> None:
    """검사항목별 엑셀 폴더 → 검체 단위 wide + 비식별화 CSV(등록번호 가명화, 성명·의뢰의사 제거)."""
    from .ingest import ingest_dir
    s = ingest_dir(args.xlsx_dir, args.out, value_col=args.value_col,
                   analyte_col=args.analyte_col, salt_file=args.salt_file,
                   map_out=args.map_out, strip_prefix=args.strip_prefix)
    print(f"[ingest] 파일 {s['files']}개 → 검체 {s['samples']}건 / 환자 {s['patients']}명 / "
          f"항목 {len(s['analytes'])}개 → {s['out']}")
    if s.get("prefix"):
        print(f"[ingest] 파일명 공통 접두사 제거: '{s['prefix']}'")
    print(f"[ingest] 항목: {s['analytes']}")
    print("[ingest] 등록번호=해시 가명화, 성명·의뢰의사 제거됨.")
    if s["map_out"]:
        print(f"[ingest] 재식별 매핑 → {s['map_out']} [주의] 연결정보이므로 분리·보호 보관")


def cmd_deid(args) -> None:
    """원본 CSV를 비식별화(환자ID 가명화 + 직접식별자 제거)해 저장."""
    from .deid import deidentify_csv
    id_cols = [c.strip() for c in args.id_cols.split(",") if c.strip()]
    drop_cols = [c.strip() for c in (args.drop or "").split(",") if c.strip()]
    stats = deidentify_csv(args.__dict__["in"], args.out, id_cols=id_cols,
                           drop_cols=drop_cols, salt_file=args.salt_file,
                           map_out=args.map_out)
    print(f"[deid] {stats['rows']}행 → {args.out}")
    print(f"[deid] 가명화: {stats['hashed_cols']} / 제거: {stats['dropped_cols']} "
          f"/ salt: {args.salt_file}")
    if stats["map_out"]:
        print(f"[deid] 재식별 매핑({stats.get('unique_ids','?')}개 고유ID) -> {stats['map_out']} "
              f"[주의] 연결정보이므로 분리·보호 보관")


def cmd_labset(args) -> None:
    """검사종목 엑셀 → 검사실 설정(YAML) 변환."""
    from .labset import convert, write_yaml
    cfg = convert(args.xlsx, catalog_sheet=args.catalog_sheet, bv_sheet=args.bv_sheet)
    _ensure_dir(args.out)
    write_yaml(cfg, args.out)
    m = cfg["_meta"]
    print(f"[labset] {args.xlsx} → {args.out}")
    print(f"[labset] 델타 적용 {m['n_analytes']}개 / 안정지표 {m['n_stable']}개 / "
          f"델타 미적용 제외 {m['n_skipped_no_delta']}개")


def cmd_mock_lis(args) -> None:
    """LIS 결과 테이블을 흉내낸 SQLite 모의본 생성(임상화학 또는 진단혈액 패널)."""
    from .lis import build_mock_lis
    if not args.config:
        raise SystemExit("[mock-lis] 전역 --config 로 검사실 설정 YAML을 지정하세요 "
                         "(예: --config config/analytes_mylab.yaml).")
    if args.source == "hemato":
        from . import hematosynth as syn
    else:
        from . import chemsynth as syn
    with open(args.config, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    ana = raw["analytes"]
    panel = [a for a in syn.default_panel() if a in ana]
    codes = {a: ana[a].get("code", "") for a in panel}
    units = {a: ana[a].get("unit", "") for a in panel}
    df = syn.generate(n_patients=args.patients, swap_rate=args.swap_rate, seed=args.seed)
    _ensure_dir(args.db)
    n = build_mock_lis(df, args.db, panel, codes=codes, units=units)
    n_swap = int(df["is_swap"].sum())
    print(f"[mock-lis] {df['patient_id'].nunique()} 환자 / {df['sample_id'].nunique()} 검체 / "
          f"항목 {len(panel)}개 → 결과 {n}행, 바뀜 라벨 {n_swap}건 → {args.db}")


def cmd_lis_run(args) -> None:
    """'LIS에 연결됐다고 가정' — SQLite 어댑터에서 읽어 검토 워크리스트 생성."""
    from .lis import SQLiteLISAdapter
    cfg = load_config(args.config)
    adapter = SQLiteLISAdapter(args.db)
    df = adapter.fetch()
    scored = run_pipeline(df, cfg)
    wl = worklist(scored, top_k=args.top_k)
    if args.html:
        _ensure_dir(args.html)
        save_html(wl, args.html)
        print(f"[lis-run] 워크리스트 HTML → {args.html}")
    if args.evaluate:
        labels = adapter.fetch_labels()
        if labels is None:
            print("[lis-run] labels 테이블 없음 → 평가 생략")
        else:
            m = evaluate(scored, labels.reset_index(), top_k=args.top_k or 20)
            print(format_report(m))
    with pd.option_context("display.max_colwidth", 60, "display.width", 200):
        print(wl.head(args.top_k or 15).to_string(index=False))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="deltatriage",
                                description="다항목 델타체크 결과검토 트리아지")
    p.add_argument("--config", default=None, help="analytes.yaml 경로")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("synth", help="합성 CBC 데이터 생성")
    s.add_argument("--out", default="data/demo.csv")
    s.add_argument("--patients", type=int, default=300)
    s.add_argument("--swap-rate", type=float, default=0.03)
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(func=cmd_synth)

    r = sub.add_parser("run", help="CSV → 검토 워크리스트")
    r.add_argument("--csv", required=True)
    r.add_argument("--html", default=None)
    r.add_argument("--out", default=None)
    r.add_argument("--top-k", type=int, default=None)
    r.set_defaults(func=cmd_run)

    w = sub.add_parser("wbit", help="CSV → WBIT 전용 트리아지 워크리스트(HTML + CSV)")
    w.add_argument("--csv", required=True)
    w.add_argument("--html", default=None)
    w.add_argument("--out", default=None)
    w.add_argument("--top-k", type=int, default=None)
    w.set_defaults(func=cmd_wbit)

    e = sub.add_parser("evaluate", help="라벨 데이터로 성능 평가")
    e.add_argument("--csv", required=True)
    e.add_argument("--top-k", type=int, default=20)
    e.set_defaults(func=cmd_evaluate)

    d = sub.add_parser("demo", help="합성→스코어→평가→HTML 일괄")
    d.add_argument("--patients", type=int, default=300)
    d.add_argument("--swap-rate", type=float, default=0.03)
    d.add_argument("--seed", type=int, default=42)
    d.add_argument("--top-k", type=int, default=20)
    d.set_defaults(func=cmd_demo)

    hd = sub.add_parser("hemato-demo", help="진단혈액 전체(CBC+감별+응고) 합성→평가→HTML. "
                                            "전역 --config 없으면 analytes_hemato.yaml 사용")
    hd.add_argument("--patients", type=int, default=500)
    hd.add_argument("--swap-rate", type=float, default=0.03)
    hd.add_argument("--seed", type=int, default=42)
    hd.add_argument("--top-k", type=int, default=20)
    hd.set_defaults(func=cmd_hemato_demo)

    idm = sub.add_parser("integrated-demo",
                         help="통합(진단혈액+임상화학) 합성→draw 교차확인→두 라벨 처분→HTML. "
                              "전역 --config 없으면 analytes_integrated.yaml 사용")
    idm.add_argument("--patients", type=int, default=200)
    idm.add_argument("--swap-rate", type=float, default=0.03)
    idm.add_argument("--seed", type=int, default=42)
    idm.set_defaults(func=cmd_integrated_demo)

    cb = sub.add_parser("calibrate", help="과거 데이터 → 하루 검토량 기준 위험점수 컷오프 캘리브레이션")
    cb.add_argument("--csv", required=True)
    cb.add_argument("--capacity-per-day", type=float, default=None,
                    help="하루 검토 가능 건수(권장 컷오프 산출)")
    cb.add_argument("--span-days", type=int, default=None,
                    help="데이터 기간(일). 없으면 collected_at 범위로 추정")
    cb.add_argument("--out", default=None, help="(선택) 마크다운 리포트 경로")
    cb.set_defaults(func=cmd_calibrate)

    ig = sub.add_parser("ingest", help="검사항목별 엑셀 폴더 → 검체 단위 wide + 비식별화 CSV")
    ig.add_argument("--xlsx-dir", required=True, help="항목별 엑셀이 담긴 폴더")
    ig.add_argument("--out", required=True, help="결과 wide CSV 경로")
    ig.add_argument("--value-col", default=None, help="결과값 컬럼명(자동탐지 실패 시 지정)")
    ig.add_argument("--analyte-col", default=None,
                    help="항목명 컬럼(미지정 시 파일명을 항목명으로 사용)")
    ig.add_argument("--strip-prefix", default=None,
                    help="파일명 접두사 제거(미지정 시 공통 접두사 자동 감지)")
    ig.add_argument("--salt-file", default=".deid_salt")
    ig.add_argument("--map-out", default=None, help="(선택) 재식별 매핑 CSV — 분리 보관")
    ig.set_defaults(func=cmd_ingest)

    di = sub.add_parser("deid", help="원본 CSV 비식별화(환자ID 가명화 + 식별자 제거)")
    di.add_argument("--in", required=True, help="원본 CSV 경로")
    di.add_argument("--out", required=True, help="비식별화 결과 CSV 경로")
    di.add_argument("--id-cols", default="patient_id", help="가명화할 컬럼(쉼표구분)")
    di.add_argument("--drop", default=None, help="제거할 직접식별자 컬럼(쉼표구분)")
    di.add_argument("--salt-file", default=".deid_salt", help="기관 salt 파일(없으면 생성)")
    di.add_argument("--map-out", default=None, help="(선택) 재식별 매핑 CSV — 분리 보관")
    di.set_defaults(func=cmd_deid)

    ls = sub.add_parser("labset", help="검사종목 엑셀 → 검사실 설정(YAML)")
    ls.add_argument("--xlsx", required=True, help="검사종목표 엑셀 경로")
    ls.add_argument("--out", default="config/analytes_mylab.yaml")
    ls.add_argument("--catalog-sheet", default=None, help="종목 카탈로그 시트명(기본: 첫 시트)")
    ls.add_argument("--bv-sheet", default=None, help="생물학적변이 시트명(기본: 둘째 시트)")
    ls.set_defaults(func=cmd_labset)

    ml = sub.add_parser("mock-lis", help="LIS 결과 테이블 모의 SQLite 생성(임상화학). "
                                         "전역 --config 로 검사실 설정 지정")
    ml.add_argument("--db", default="data/mocklis.sqlite")
    ml.add_argument("--source", choices=["chem", "hemato"], default="chem",
                    help="합성 패널 종류(chem=임상화학, hemato=진단혈액)")
    ml.add_argument("--patients", type=int, default=500)
    ml.add_argument("--swap-rate", type=float, default=0.03)
    ml.add_argument("--seed", type=int, default=42)
    ml.set_defaults(func=cmd_mock_lis)

    lr = sub.add_parser("lis-run", help="LIS(SQLite) 연결 가정 → 검토 워크리스트")
    lr.add_argument("--db", default="data/mocklis.sqlite")
    lr.add_argument("--html", default=None)
    lr.add_argument("--top-k", type=int, default=None)
    lr.add_argument("--evaluate", action="store_true", help="labels 테이블로 성능 평가")
    lr.set_defaults(func=cmd_lis_run)
    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
