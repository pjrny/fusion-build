# Known Nits Resolved (from Prior Review)

## 1. `Q_sci >= 4,200` Test Assertion vs. Paper's `Q_sci >= 4,272`
- **Cause:** The formula `Q_sci_min = (Q_eng / (eta_th * eta_H) - 1) / (0.8 * M + 0.2)` at `Q_eng = 1000`, `eta_th = 0.46`, `eta_H = 0.40` gives:
  - With **exact derived `ARC_M = (708 - 105 - 38.6) / 420 = 2822/2100 ≈ 1.3438095`** (matching `phase8_industrial/pillar/qeng.json`): `Q_sci_min = 4261.631116769...` → integer ceiling **`4,262`**.
  - With **rounded `M = 1.34`** (as quoted in the approved Phase 7 paper restatement): `0.8 * 1.34 + 0.2 = 1.272` → `Q_sci_min = 4271.841673503...` → integer ceiling **`4,272`**.
- **Fix:** Replaced the loose `assertGreater(..., 4200)` with two exact unit tests in `reference/test_fusion_pixel.py`: `test_q_eng_1000_impossibility_bounds_exact_arc_m` (`ceil == 4262`) and `test_q_eng_1000_impossibility_bounds_paper_rounded_m_1_34` (`ceil == 4272`), both verified to 9 decimal places with exact `fractions.Fraction` arithmetic.

## 2. ChatGPT v0.2 `test_district.py` Import-Path Bug
- **Cause:** `extracted/zip_4a78/reference/test_district.py` imports `from district import ...` without adding `reference/` to `sys.path`, so running `python3 -m unittest` from the package root fails with `ModuleNotFoundError`.
- **Fix:** Documented the required invocation (`PYTHONPATH=reference python3 -m unittest discover -s reference -v`) in `INTEGRATIONS.md`, and added `sys.path.insert(0, str(Path(__file__).resolve().parent))` to our own `reference/test_fusion_pixel.py` so it passes from any working directory.
