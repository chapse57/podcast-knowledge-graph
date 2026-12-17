"""DB 접속. 주소는 환경 변수 KG_DSN에서 읽는다 (없으면 compose.yaml의 연습용 DB)."""
import os
from pathlib import Path

import psycopg

DEFAULT_DSN = "host=127.0.0.1 port=5434 user=kg password=sample dbname=kg"
ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("KG_WORK", ROOT / "work"))   # 중간 결과. 원문 글이 들어가므로 git에 올리지 않는다


def connect():
    return psycopg.connect(os.environ.get("KG_DSN", DEFAULT_DSN))
