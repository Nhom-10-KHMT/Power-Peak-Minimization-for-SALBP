# Power Peak Minimization for SALBP

Bài tập lớn số 2 – môn Các vấn đề hiện đại trong Khoa học máy tính.

Đề tài: Simple Assembly Line Balancing Problem with Power Peak Minimization (SALB3PM) – giải bằng SAT/MaxSAT.

## Cấu trúc

```
salb3pm/                     thư viện (cài bằng `pip install -e .`, xem pyproject.toml)
  instance.py, solution.py   dữ liệu, đọc .IN2, verifier độc lập (precedence, overlap, cycle, peak)
  result.py                  định dạng kết quả chung cho mọi solver
  graph.py                   thứ tự topo, bao đóng bắc cầu, cửa sổ trạm (tiền xử lý)
  bounds.py                  LB (max w, năng lượng, phần bắt buộc, energetic),
                             UB (min của m giá trị w lớn nhất và đỉnh lời giải heuristic)
  heuristic.py               heuristic xây dựng ngẫu nhiên (xếp trạm + xếp lịch) cho UB và lời giải ban đầu
  bench.py                   hạ tầng benchmark: chạy một job, giới hạn thời gian/RAM, tổng hợp, kiểm tra chéo
  encoding/direct.py         mã hóa trực tiếp (báo cáo §3.2), AMO chọn được
  encoding/order.py          order encoding (báo cáo §3.3)
  encoding/amo.py            AMO/EO: CardEnc của PySAT + commander, product tự cài
  encoding/power.py          ràng buộc công suất bằng PBEnc, đỉnh unary / binary
  models/sat_inc.py          SAT incremental (Thuật toán 1)
  models/sat_iter.py         SAT lặp với mệnh đề cắt (Py et al. 2024)
  models/maxsat.py           MaxSAT unary/binary (Zheng et al. 2024): RC2 hoặc solver ngoài
  models/external.py         gọi solver MaxSAT ngoài qua WSL (EvalMaxSAT, MaxHS): ghi WCNF, đọc kết quả
  models/ilp.py, cp.py       Gurobi, CPLEX MIP, CPLEX CP Optimizer, OR-Tools CP-SAT (có warm start)
scripts/
  gen_instances.py           sinh 269 instance từ SALBP-1 (data/instances, catalog.csv)
  solve_one.py               giải 1 instance bằng 1 phương pháp (tiến trình riêng)
  run_all.py                 chạy benchmark song song, tiếp tục được, giới hạn RAM, kiểm tra chéo OPT
  ablation.py                ablation AMO/PB cho SAT-inc (mục 3.2)
  check_env.py               kiểm tra solver và license
  analysis/make_figures.py   hình cactus/scatter và bảng LaTeX từ summary.csv (mục 3.5)
  analysis/compare_ub.py     so sánh UB cũ và UB mới
tests/                       test_amo.py, test_models.py, test_core.py, test_bruteforce.py
docs/                        tài liệu: CauTrucCode.md (vai trò từng file), SoSanhUB.md
data/raw, data/instances     dữ liệu gốc Scholl (1993) và instance đã sinh
report/                      main.tex, main.pdf (template cas-sc)
```

## Chạy

```bash
python scripts/gen_instances.py                       # seed 2026
python tests/test_core.py                             # cận, verifier, parser, sinh instance
python tests/test_models.py                           # mọi phương pháp ra đúng tối ưu 2 ví dụ
python tests/test_bruteforce.py                       # 30 instance ngẫu nhiên, so với vét cạn
python -m pytest                                      # hoặc cả 4 bộ test (nếu đã cài pytest)
python scripts/run_all.py --run small300 --size small --time-limit 300 --jobs 8 --mem-limit 3 \
    --methods sat-inc sat-iter maxsat-bin-rc2 gurobi cplex-mip cplex-cp cpsat
python scripts/analysis/make_figures.py --run small300 --time-limit 300
python scripts/analysis/compare_ub.py
```
Danh sách phương pháp: xem `salb3pm/models/__init__.py`.

## Cài đặt môi trường

Yêu cầu **Python 3.12** (gurobipy 13 không hỗ trợ Python 3.9).

```bash
python -m venv .venv
.venv\Scripts\activate                     # Windows
pip install -r requirements.txt
pip install vendor/pypblib-0.0.4-cp312-cp312-win_amd64.whl   # chỉ trên Windows
pip install -e .                           # cài package salb3pm (scripts/tests import trực tiếp)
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

### EvalMaxSAT (WSL)

Các phương pháp `maxsat-*-evalmaxsat` gọi EvalMaxSAT (Avellaneda, solver dùng trong Zheng et al. 2024)
chạy trong WSL Ubuntu. **Không cần CPLEX và không cần sudo**: trình biên dịch được cài vào thư mục
home bằng micromamba.

```bash
# trong WSL (Ubuntu)
mkdir -p ~/.local/bin
curl -fsSL -o ~/.local/bin/micromamba   https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-linux-64
chmod +x ~/.local/bin/micromamba
MAMBA_ROOT_PREFIX=~/micromamba ~/.local/bin/micromamba create -y -p ~/evalmaxsat-env -c conda-forge   gcc gxx cmake make zlib sysroot_linux-64=2.17

E=~/evalmaxsat-env; export PATH="$E/bin:$PATH" CC=$E/bin/gcc CXX=$E/bin/g++ CMAKE_PREFIX_PATH=$E
git clone https://github.com/FlorentAvellaneda/EvalMaxSAT.git ~/EvalMaxSAT
cd ~/EvalMaxSAT && mkdir -p build && cd build
cmake .. -DCMAKE_BUILD_TYPE=Release -DZLIB_ROOT=$E && make -j
install -m755 main/EvalMaxSAT_bin ~/.local/bin/evalmaxsat
```

Bản đang dùng: commit `94e6774` (2025-11-05). Python gọi lệnh trong biến môi trường `SALB3PM_EVALMAXSAT`,
mặc định `wsl timeout -s TERM {timeout} ~/.local/bin/evalmaxsat {wcnf}`. Lưu ý:
- EvalMaxSAT không có tùy chọn giới hạn thời gian cứng (`--TCT` chỉ là thời gian mục tiêu), nên được bọc bằng `timeout`.
- Khi bị dừng, nó in `s UNKNOWN` mà không có model; lời giải heuristic (`stats.heuristic_peak`) khi đó là kết quả FEAS.
- Đọc được cả WCNF định dạng cũ lẫn mới; mã thoát 30 = OPTIMUM FOUND, 124 = hết giờ.

### MaxHS (WSL)

Các phương pháp `maxsat-*-maxhs` gọi MaxHS 4.0 (bản MaxSAT Evaluation 2021) chạy trong WSL Ubuntu.
MaxHS link tĩnh với CPLEX **bản Linux** (`libcplex.a`), nên cần bộ cài CPLEX 22.2 cho Linux x86-64
từ IBM Academic Initiative (`IBM_ILOG_CPLEX_OptStdv22.2_LIN.bin`, ~500 MB, *không* commit).

```bash
# trong WSL (Ubuntu); bộ cài CPLEX cần Java 11+
sudo apt-get install -y build-essential zlib1g-dev libgmp-dev default-jre-headless
chmod +x IBM_ILOG_CPLEX_OptStdv22.2_LIN.bin
sudo ./IBM_ILOG_CPLEX_OptStdv22.2_LIN.bin -i silent -DLICENSE_ACCEPTED=TRUE \
     -DUSER_INSTALL_DIR=/opt/ibm/ILOG/CPLEX_Studio222

git clone https://github.com/fbacchus/MaxHS.git ~/MaxHS && cd ~/MaxHS
C=/opt/ibm/ILOG/CPLEX_Studio222/cplex
make -j CPLEXLIBDIR=$C/lib/x86-64_linux/static_pic CPLEXINCDIR=$C/include
sudo install -m755 build/release/bin/maxhs /usr/local/bin/maxhs
```
Kiểm tra từ Windows: `wsl maxhs -verb=0 <file.wcnf>` phải in dòng
`Using IBM CPLEX version 22.2.0.0 under IBM's Academic Initiative`.

Python gọi MaxHS qua lệnh trong biến môi trường `SALB3PM_MAXHS`, mặc định là
`wsl maxhs -printSoln -printBstSoln -verb=0 -cpu-lim={timeout} {wcnf}`
(`{wcnf}` được đổi sang đường dẫn `/mnt/c/...`, `{timeout}` là số giây còn lại). Lưu ý:
- WCNF được ghi theo định dạng cũ (`p wcnf nv nc top`), vì MaxHS 4.0 không đọc được dòng `h ...` mà `WCNF.to_file` của PySAT sinh ra.
- MaxHS phải tự dừng bằng `-cpu-lim`: kill `wsl.exe` không kill được tiến trình bên trong WSL.
- Khi hết giờ, MaxHS in `s UNKNOWN` cùng model tốt nhất (`-printBstSoln`) → kết quả được ghi là FEAS.
- Đừng chạy `maxhs` không có file đầu vào: nó sẽ chờ đọc stdin.
