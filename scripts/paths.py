"""학생별 작업 폴더의 위치.
시범 단계: N기/output/시범/<폴더명>/작업   전원 단계: N기/output/플젝 폴더/<폴더명>"""
import unicodedata

NFC = lambda s: unicodedata.normalize("NFC", s)


def work_root(cohort_dir):
    return cohort_dir / "output" / "플젝 폴더"


def pilot_root(cohort_dir):
    return cohort_dir / "output" / "시범"


def project_dirs(cohort_dir, pilot=False):
    """{프로젝트 폴더명: 작업 폴더 경로}"""
    root = pilot_root(cohort_dir) if pilot else work_root(cohort_dir)
    if not root.exists():
        return {}
    subs = sorted(p for p in root.iterdir() if p.is_dir())
    if pilot:
        return {NFC(p.name): p / "작업" for p in subs if (p / "작업").is_dir()}
    return {NFC(p.name): p for p in subs}
