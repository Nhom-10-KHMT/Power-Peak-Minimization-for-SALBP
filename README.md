# Power Peak Minimization for SALBP

Bài tập lớn số 2 – môn Các vấn đề hiện đại trong Khoa học máy tính.

Đề tài: Simple Assembly Line Balancing Problem with Power Peak Minimization (SALB3PM) – giải bằng SAT/MaxSAT.

## Cấu trúc

```
salb3pm/
  instance.py, solution.py   dữ liệu, đọc .IN2, verifier độc lập (precedence, overlap, cycle, peak)
  bounds.py                  LB (max w, năng lượng, phần bắt buộc), UB (m giá trị w lớn nhất), cửa sổ trạm
  encoding/direct.py         mã hóa trực tiếp (báo cáo §3.2), AMO chọn được
  encoding/order.py          order encoding (báo cáo §3.3)
  encoding/amo.py            AMO/EO: CardEnc của PySAT + commander, product tự cài
  encoding/power.py          ràng buộc công suất bằng PBEnc, đỉnh unary / binary
  models/sat_inc.py          SAT incremental (Thuật toán 1)
  models/sat_iter.py         SAT lặp với mệnh đề cắt (Py et al. 2024)
  models/maxsat.py           MaxSAT unary/binary (Zheng et al. 2024): RC2, MaxHS (WSL)
  models/ilp.py, cp.py       Gurobi, CPLEX MIP, CPLEX CP Optimizer, OR-Tools CP-SAT
scripts/
  gen_instances.py           sinh 269 instance từ SALBP-1 (data/instances, catalog.csv)
  solve_one.py               giải 1 instance bằng 1 phương pháp (tiến trình riêng)
  run_all.py                 chạy benchmark song song, tiếp tục được, kiểm tra chéo OPT
  check_env.py               kiểm tra solver và license
tests/                       test_amo.py, test_models.py
data/raw, data/instances     dữ liệu gốc Scholl (1993) và instance đã sinh
report/                      main.tex, main.pdf (template cas-sc)
```

## Chạy

```bash
python scripts/gen_instances.py                       # seed 2026
python tests/test_models.py                           # mọi phương pháp ra đúng tối ưu 2 ví dụ
python scripts/run_all.py --run small300 --size small --time-limit 300 --jobs 8 \
    --methods sat-inc sat-iter maxsat-bin-rc2 gurobi cplex-mip cplex-cp cpsat
```
Danh sách phương pháp: xem `salb3pm/models/__init__.py`.

## Cài đặt môi trường

Yêu cầu **Python 3.12** (gurobipy 13 không hỗ trợ Python 3.9).

```bash
python -m venv .venv
.venv\Scripts\activate                     # Windows
pip install -r requirements.txt
pip install vendor/pypblib-0.0.4-cp312-cp312-win_amd64.whl   # chỉ trên Windows
python scripts/check_env.py                # kiểm tra solver + giới hạn license
```

`PBEnc` của PySAT cần `pypblib`, nhưng bản gốc 0.0.4 không build được bằng MSVC.
File wheel trong `vendor/` được build từ mã nguồn đã vá 4 chỗ:
tham số `stderr` (trùng macro MSVC) → `use_stderr`; `uint` → `unsigned int`;
`__builtin_clzll` → vòng lặp đếm bit; bỏ chương trình độc lập `pbo2maxsat.cpp` (có `main`, dùng `sys/resource.h`).
Mọi encoding (bdd, seqcounter, sortnetwrk, adder, binmerge) đã được kiểm tra vét cạn trong `check_env.py`.

### License solver

| Solver | Phiên bản | License |
|---|---|---|
| PySAT (CaDiCaL, Glucose, …), RC2 | 1.9.dev16 | mã nguồn mở |
| OR-Tools CP-SAT | 9.15 | mã nguồn mở |
| Gurobi | 13.0.3 | Academic WLS (cần Internet khi chạy) |
| CPLEX MIP + CP Optimizer | 22.2.0 | IBM Academic Initiative (bản đầy đủ) |

- **Gurobi:** file `gurobi.lic` (ở thư mục home, *không* commit) chứa `WLSACCESSID`, `WLSSECRET`, `LICENSEID`.
- **CPLEX:** gói pip `cplex`/`docplex` mặc định là bản Community (1000 biến, CP ≤ 2^1000).
  Sau khi cài CPLEX Optimization Studio 22.2 đầy đủ, nâng cấp gói pip bằng:
  ```bash
  docplex config --upgrade "C:/Program Files/IBM/ILOG/CPLEX_Studio222"
  ```
- Chạy `python scripts/check_env.py`: Gurobi phải báo `unrestricted license`, CPLEX MIP phải giải được 5000 biến.
