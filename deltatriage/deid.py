"""비식별화(가명화) 헬퍼 — 원본 환자번호가 도구·산출물에 남지 않게 한다.

원칙:
- 환자ID는 **기관 고정 salt + SHA-256**으로 가명화한다. 같은 원번호 → 항상 같은 가명ID이므로
  델타(환자별 시계열)는 그대로 성립하지만, salt 없이는 역추적이 불가능하다.
- salt는 기관 내부에서만 보관(파일, .gitignore). 없으면 자동 생성한다.
- 이름·연락처 등 직접식별자 컬럼은 제거(drop)한다.
- 재식별이 필요한 현장을 위해, 원번호↔가명ID 매핑을 **별도 파일로만** 저장할 수 있다
  (이 파일은 연결정보이므로 반드시 보호·분리 보관).

검체ID(sample_id)는 기본적으로 그대로 둔다 — 검토자가 실제 검체(튜브)를 찾아 조치해야 하고,
검체 바코드 자체는 사람 식별자가 아니기 때문이다. 필요하면 id-cols에 추가해 가명화할 수 있다.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from typing import Iterable, Optional

import pandas as pd

_DEFAULT_SALT_FILE = ".deid_salt"
_HASH_LEN = 16   # 16 hex = 64bit. 검사실 규모에서 충돌 무시 가능.


def load_or_create_salt(path: str = _DEFAULT_SALT_FILE) -> str:
    """salt(hex)를 파일에서 읽고, 없으면 새로 생성해 저장한다."""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            salt = fh.read().strip()
        if salt:
            return salt
    salt = secrets.token_hex(32)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(salt + "\n")
    return salt


def _norm_id(value) -> str:
    """ID 정규화: 결측→'', 정수형 float('123.0')→'123', 그 외 문자열화."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def pseudonymize(value, salt: str, length: int = _HASH_LEN) -> str:
    """salt + 값의 SHA-256 앞 length hex. 결측은 그대로 결측 취급('')."""
    norm = _norm_id(value)
    if norm == "":
        return ""
    digest = hashlib.sha256((salt + "|" + norm).encode("utf-8")).hexdigest()
    return digest[:length]


def deidentify_frame(df: pd.DataFrame, salt: str,
                     id_cols: Iterable[str] = ("patient_id",),
                     drop_cols: Optional[Iterable[str]] = None) -> pd.DataFrame:
    """id_cols를 가명화하고 drop_cols를 제거한 새 DataFrame을 반환한다."""
    out = df.copy()
    present_ids = [c for c in id_cols if c in out.columns]
    for c in present_ids:
        out[c] = out[c].map(lambda v: pseudonymize(v, salt))
    if drop_cols:
        out = out.drop(columns=[c for c in drop_cols if c in out.columns])
    return out


def build_mapping(df: pd.DataFrame, salt: str,
                  id_cols: Iterable[str] = ("patient_id",)) -> pd.DataFrame:
    """원본↔가명 매핑(재식별용). 컬럼: column, original, pseudonym. 고유쌍만."""
    rows = []
    for c in id_cols:
        if c not in df.columns:
            continue
        for orig in df[c].dropna().unique():
            rows.append({"column": c, "original": _norm_id(orig),
                         "pseudonym": pseudonymize(orig, salt)})
    return pd.DataFrame(rows).drop_duplicates()


def deidentify_csv(in_path: str, out_path: str,
                   id_cols: Iterable[str] = ("patient_id",),
                   drop_cols: Optional[Iterable[str]] = None,
                   salt_file: str = _DEFAULT_SALT_FILE,
                   map_out: Optional[str] = None) -> dict:
    """CSV를 읽어 비식별화 CSV로 저장. (선택) 재식별 매핑도 별도 저장."""
    salt = load_or_create_salt(salt_file)
    df = pd.read_csv(in_path)
    id_cols = list(id_cols)
    deid = deidentify_frame(df, salt, id_cols=id_cols, drop_cols=drop_cols)
    deid.to_csv(out_path, index=False, encoding="utf-8-sig")
    stats = {
        "rows": len(deid),
        "hashed_cols": [c for c in id_cols if c in df.columns],
        "dropped_cols": [c for c in (drop_cols or []) if c in df.columns],
        "map_out": None,
    }
    if map_out:
        m = build_mapping(df, salt, id_cols=id_cols)
        m.to_csv(map_out, index=False, encoding="utf-8-sig")
        stats["map_out"] = map_out
        stats["unique_ids"] = int(m[["column", "original"]].drop_duplicates().shape[0])
    return stats


__all__ = ["load_or_create_salt", "pseudonymize", "deidentify_frame",
           "build_mapping", "deidentify_csv"]
