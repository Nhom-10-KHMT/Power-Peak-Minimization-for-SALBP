# Power Peak Minimization for SALBP

Bài tập lớn số 2 – môn Các vấn đề hiện đại trong Khoa học máy tính.

Đề tài: Simple Assembly Line Balancing Problem with Power Peak Minimization (SALB3PM) – giải bằng SAT/MaxSAT.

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
