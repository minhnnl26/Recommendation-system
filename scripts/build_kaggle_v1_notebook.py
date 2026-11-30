"""Build a self-contained notebook from reviewed training modules, with no outputs."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    training = ROOT / "recommender/training"
    embedded = {
        name: (training / name).read_text()
        for name in (
            "data_utils.py",
            "prepare.py",
            "train.py",
            "predict.py",
            "quick_v1.py",
            "requirements-kaggle.txt",
            "configs/v1.json",
        )
    }
    cells = []

    def cell(kind, source):
        value = {
            "cell_type": kind,
            "id": f"v1-{len(cells) + 1}",
            "metadata": {},
            "source": source.splitlines(keepends=True),
        }
        if kind == "code":
            value.update(execution_count=None, outputs=[])
        cells.append(value)

    cell(
        "markdown",
        """# Music4All-Onion — Kaggle V1, kết quả đầu tiên
Chỉ attach **userid_trackid_count.tsv.bz2** và **id_genres_tf-idf.tsv.bz2** từ Music4All-Onion v2. Bật Internet để cài dependencies; CPU là mặc định. Training chạy trong môi trường Python riêng để giữ nguyên phiên bản thư viện của notebook.

V1 đọc tối đa 500.000 dòng đầu nguồn, lấy tối đa 1.000 user đầu tiên, tối đa 100 cặp/user; giữ user có >=5 cặp. Đây là sample theo thứ tự file, không ngẫu nhiên, không đại diện toàn dataset. Catalog genre vẫn giữ đầy đủ ID. Fit 32 factors × 8 iterations; eval tối đa 100 user/split. Không cam kết thời gian Kaggle trước khi chạy thật.

So sánh popularity, content, ALS, hybrid. Hash leave-two-out **không phải temporal**. Kết quả chỉ là baseline V1; metric có thể thấp hoặc bằng 0 và không được sửa số liệu. Không có tên bài/audio trong input.
""",
    )
    cell(
        "code",
        """import json, os, subprocess, sys, tempfile
from pathlib import Path
from datetime import datetime, timezone

RUN_ID = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
RUN = Path('/kaggle/working') / f'music4all-v1-{RUN_ID}'
SCRATCH = Path(tempfile.mkdtemp(prefix=f'music4all-v1-{RUN_ID}-'))
CODE = SCRATCH / 'code'
EMBEDDED = """
        + repr(embedded)
        + """
for name, text in EMBEDDED.items():
    target = CODE / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')
""",
    )
    cell(
        "code",
        """# Verify the official compressed Onion v2 files against Zenodo record 15394646.
import hashlib

INPUT = SCRATCH / 'attached'
INPUT.mkdir()
expected_md5 = {
    'userid_trackid_count.tsv.bz2': '314b51196a9c8f333c7fefc0711760a1',
    'id_genres_tf-idf.tsv.bz2': 'a742b5fa1d2e2ce780101773e57bb7f5',
}
for name, expected in expected_md5.items():
    matches = list(Path('/kaggle/input').rglob(name))
    if len(matches) != 1:
        raise ValueError(f'Attach exactly one {name}; found {len(matches)}')
    source = matches[0]
    digest = hashlib.md5(usedforsecurity=False)
    with source.open('rb') as stream:
        while block := stream.read(8 * 1024 * 1024):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f'Checksum mismatch: {name}. Attach the official Onion v2 file.')
    (INPUT / name).symlink_to(source.resolve())
    print('Verified', name)

CONFIG = CODE / 'configs/v1.json'
settings = json.loads(CONFIG.read_text())
# Keep defaults for your first run. Do not choose parameters by looking at test metrics.
print({key:settings[key] for key in ['max_source_rows','sample_users','max_pairs_per_user','factors','iterations','eval_users']})
""",
    )
    cell(
        "code",
        """# Install pinned packages into a separate environment.
VENV = SCRATCH / 'venv'
PYTHON = VENV / 'bin/python'
REQUIREMENTS = CODE / 'requirements-kaggle.txt'
TRAIN_ENV = {**os.environ, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '4'}
if (3, 10) <= sys.version_info[:2] < (3, 13):
    subprocess.run([sys.executable, '-m', 'venv', str(VENV)], check=True)
    subprocess.run([str(PYTHON), '-m', 'pip', 'install', '-r', str(REQUIREMENTS)], check=True)
else:
    bootstrap = SCRATCH / 'uv-bootstrap'
    subprocess.run([
        sys.executable, '-m', 'pip', 'install', '--target', str(bootstrap), 'uv==0.11.3'
    ], check=True)
    uv = str(bootstrap / 'bin/uv')
    uv_env = {**os.environ, 'UV_PYTHON_INSTALL_DIR': str(SCRATCH / 'python')}
    subprocess.run([uv, 'venv', '--managed-python', '--python', '3.11', str(VENV)], env=uv_env, check=True)
    subprocess.run([uv, 'pip', 'install', '--python', str(PYTHON), '-r', str(REQUIREMENTS)], env=uv_env, check=True)
subprocess.run([str(PYTHON), '--version'], check=True)
""",
    )
    cell(
        "code",
        """subprocess.run([
    str(PYTHON),str(CODE/'quick_v1.py'),
    '--onion-root',str(INPUT),'--output',str(RUN),
    '--scratch',str(SCRATCH/'processing'),'--config',str(CONFIG)
],env=TRAIN_ENV,check=True)
print((RUN/'metrics_summary.csv').read_text())
""",
    )
    cell(
        "code",
        """# Display a clear table without requiring pandas or importing numpy in this kernel.
import csv, html
from IPython.display import HTML, display
rows=list(csv.reader((RUN/'metrics_summary.csv').open()))
table='<table>'+''.join('<tr>'+''.join(f'<td>{html.escape(value)}</td>' for value in row)+'</tr>' for row in rows)+'</table>'
display(HTML(table))
print('V1 source-order sample, hash split; NOT a full-dataset or temporal result.')
""",
    )
    cell(
        "code",
        """users=json.loads((RUN/'prepared/user_ids.json').read_text())
result=subprocess.run([str(PYTHON),str(CODE/'predict.py'),'--run',str(RUN),'--user-id',users[0],'--limit','10'],env=TRAIN_ENV,check=True,capture_output=True,text=True)
print(result.stdout)
""",
    )
    cell(
        "code",
        """# Open Output → /kaggle/working to download the ZIP.
import shutil
archive=shutil.make_archive(str(RUN), 'zip', root_dir=RUN.parent, base_dir=RUN.name)
print(f'Download {Path(archive).name} from Output → /kaggle/working before closing.')
print('Save Version → Quick Save and include output files, or use Save & Run All to reproduce the run.')
print('Send: metrics_summary.csv + config.json + v1_sampling.json + screenshot of the table.')
print('Send model ZIP privately to backend; do not commit raw model/history/dataset to GitHub.')
""",
    )
    cell(
        "markdown",
        """## Nếu lỗi / làm gì tiếp
- Không tìm thấy file: Add Input chứa đúng hai tên file .tsv.bz2 rồi Run All; không dùng file ZIP chưa giải nén.
- Lỗi mạng: bật Internet. Kernel ngoài Python 3.10–3.12 cần Internet để tải Python 3.11 cho môi trường training.
- Có kết quả V1 trước, sau đó mới tăng sample hoặc làm temporal với timestamp trong notebook chính.
- Giải nén ZIP và cấu hình MUSIC4ALL_ALS_RUN để dùng artifact trên /research.
- Không sửa test metric để đẹp; chọn cấu hình bằng validation, giữ test cho báo cáo cuối.
""",
    )
    notebook = {
        "cells": cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python", "version": "3.11"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    target = ROOT / "recommender/notebooks/music4all_kaggle_v1_quick.ipynb"
    target.write_text(
        json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("Built", target.name)


if __name__ == "__main__":
    build()
