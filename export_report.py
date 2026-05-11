#!/usr/bin/env python3
"""
export_report.py — Xuất báo cáo phân tích kỹ thuật ra file .txt hoặc .md
Dùng cùng logic với lucid.py, output plain text không có rich markup.

Cách chạy:
    python export_report.py                           # Watchlist, format txt
    python export_report.py --format md               # Watchlist, format Markdown
    python export_report.py -s ACB --format md        # Chi tiết ACB, Markdown
    python export_report.py -w VCB ACB HPG -t 5      # Top 5 trong watchlist tuỳ chọn
    python export_report.py --no-foreign              # Bỏ qua khối ngoại (nhanh hơn)
    python export_report.py -o myreport.md            # Tên file output tuỳ chỉnh
"""

import argparse
import re
import sys
from datetime import datetime
from typing import Optional

# ── Import toàn bộ logic từ lucid.py ─────────────────────────────────────────
try:
    import lucid as L
except ImportError:
    print("Không tìm thấy lucid.py. Đảm bảo file này nằm cùng thư mục với lucid.py")
    sys.exit(1)

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS DÙNG CHUNG
# ─────────────────────────────────────────────────────────────────────────────

def strip_markup(text: str) -> str:
    text = re.sub(r"\[/?[a-zA-Z0-9_ #!,:\.]+\]", "", text)
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    return text.strip()

def fmt_price(price: float) -> str:
    if price >= 1_000_000:
        return f"{price/1_000_000:.2f}M"
    return f"{price:,.0f}"

def signal_label(signal: str) -> str:
    return {
        "STRONG BUY": "★ STRONG BUY",
        "BUY":        "▲ BUY",
        "HOLD":       "— HOLD",
        "WATCH":      "▽ WATCH",
        "SELL":       "▼ SELL",
    }.get(signal, signal)

def rsi_note(v):    return "Quá mua" if v > 65 else ("Quá bán" if v < 35 else "Trung tính")
def adx_note(v):    return "Xu hướng mạnh" if v > 25 else "Xu hướng yếu"
def mfi_note(v):    return "Tiền ra mạnh" if v > 80 else ("Tiền vào mạnh" if v < 25 else "Trung tính")
def vol_note(v):    return "Cao" if v > 1.5 else ("Thấp" if v < 0.7 else "Bình thường")
def bb_note(v):     return "Gần đáy BB" if v < 0.2 else ("Gần đỉnh BB" if v > 0.8 else "Mid zone")
def rr_note(v):     return "Tốt" if v >= 2 else ("Chấp nhận" if v >= 1.5 else "Kém")
def ema200_note(v): return "Trên EMA200 (Bull)" if v > 0 else "Dưới EMA200 (Bear)"

GROUPS = [
    ("Xu hướng (Trend)",       "trend",        0.30),
    ("Động lượng (Momentum)",  "momentum",     0.25),
    ("Volume",                 "volume",       0.20),
    ("Biến động (Volatility)", "volatility",   0.15),
    ("Price Action",           "price_action", 0.10),
]

LEGEND = [
    ("STRONG BUY", "Score >= 75", "Đủ điều kiện vào lệnh mạnh"),
    ("BUY",        "Score >= 55", "Tín hiệu mua, xác nhận thêm trước khi vào"),
    ("HOLD",       "Score >= 40", "Giữ vị thế, chưa rõ ràng"),
    ("WATCH",      "Score >= 25", "Theo dõi, nguy cơ giảm"),
    ("SELL",       "Score <  25", "Tránh hoặc cắt lỗ"),
]

# ─────────────────────────────────────────────────────────────────────────────
# SHARED: scan nhiều mã + in progress
# ─────────────────────────────────────────────────────────────────────────────

def _run_scan(symbols: list, skip_foreign: bool):
    results, errors = [], []
    total = len(symbols)
    for i, sym in enumerate(symbols, 1):
        print(f"  [{i:>2}/{total}] Phân tích {sym}...", end="\r")
        r = L.analyze_symbol(sym)
        (errors if "error" in r else results).append(r)
    print()
    return results, errors


# ═════════════════════════════════════════════════════════════════════════════
# FORMAT: PLAIN TEXT (.txt)
# ═════════════════════════════════════════════════════════════════════════════

SEP2 = "=" * 72
SEP1 = "-" * 72
SEPT = "." * 72

def bar_ascii(score: float, width: int = 25) -> str:
    filled = max(0, min(width, int((score / 100) * width)))
    return "[" + "#" * filled + "." * (width - filled) + f"] {score:.1f}/100"


def txt_watchlist_table(results: list, foreign_data: dict, top_n: Optional[int]) -> str:
    if top_n:
        results = sorted(results, key=lambda x: x["score"], reverse=True)[:top_n]
    has_foreign = bool(foreign_data and any(v is not None for v in foreign_data.values()))

    lines = []
    lines.append(SEP2)
    title = f"{'TOP ' + str(top_n) if top_n else 'WATCHLIST'} — PHAN TICH KY THUAT"
    lines.append(title.center(72))
    lines.append(SEP2)

    h = (f"{'Ma':<5} {'Gia (d)':>10} {'D%':>6} {'Score':>5} "
         f"{'Tin hieu':<13} {'RSI':>4} {'ADX':>4} {'MFI':>4} "
         f"{'VolX':>5} {'R:R':>4} {'TB20':>7} {'EMA':>5} "
         f"{'BB%B':>5} {'ROC%':>5} {'SQZ':>3}")
    if has_foreign:
        h += f" {'KNRong':>8}"
    lines.append(h)
    lines.append(SEP1)

    for r in results:
        fd  = (foreign_data or {}).get(r["symbol"])
        kn  = f"{fd['foreign_net']:+.2f}" if fd else "-"
        sqz = "●" if r.get("squeeze_on") else "○"
        row = (f"{r['symbol']:<5} {fmt_price(r['price']):>10} {r['chg_pct']:>+5.1f}% "
               f"{r['score']:>5.0f} {signal_label(r['signal']):<13} "
               f"{r['rsi']:>4.0f} {r['adx']:>4.0f} {r['mfi']:>4.0f} "
               f"{r['vol_ratio']:>4.1f}x {r['rr']:>4.1f} "
               f"{r.get('vol_ma_20', 0):>7.2f} {r.get('ema_trend', '-'):>5} "
               f"{r.get('bb_pct', 0):>5.2f} {r.get('roc', 0):>+5.1f} {sqz:>3}")
        if has_foreign:
            row += f" {kn:>8}"
        lines.append(row)

    lines.append(SEP1)
    lines.append("Cot  : Ma | Gia | D% | Score/100 | Tin hieu | RSI(14) | ADX(14) | MFI(14)")
    lines.append("       | Volume x TB20 | Risk:Reward | TK TB20(Tr.CP) | EMA Trend")
    lines.append("       | BB%B | ROC(10d%) | Squeeze"
                 + (" | Khoi ngoai rong hom nay (Tr.CP)" if has_foreign else ""))
    lines.append("EMA  : ↑↑↑ full bullish · ↑↑ mid bullish · ↑ tren EMA50 · - neutral")
    lines.append("       ↓ duoi EMA50 · ↓↓ mid bearish · ↓↓↓ full bearish")
    lines.append("BB%B : < 0.2 = gan day dai BB (tin hieu mua) · > 0.8 = gan dinh BB")
    lines.append("SQZ  : ● dang nen luc (but pha sap xay ra) · ○ khong squeeze")
    return "\n".join(lines)


def txt_detail(symbol: str, df, result: dict) -> str:
    lines = []
    chg, chg_pct = L.get_price_change(df)
    price  = df["close"].iloc[-1]
    volume = df["volume"].iloc[-1]
    high52 = df["high"].rolling(min(252, len(df))).max().iloc[-1]
    low52  = df["low"].rolling(min(252, len(df))).min().iloc[-1]

    lines.append(SEP2)
    lines.append(f"  {symbol}  --  PHAN TICH CHI TIET KY THUAT".center(72))
    lines.append(SEP2)

    direction = "▲" if chg >= 0 else "▼"
    lines.append("\n[THONG TIN GIA]")
    lines.append(f"  Gia hien tai : {fmt_price(price)} d")
    lines.append(f"  Thay doi     : {direction} {fmt_price(abs(chg))} d  ({chg_pct:+.2f}%)")
    lines.append(f"  52W High     : {fmt_price(high52)} d    52W Low : {fmt_price(low52)} d")
    lines.append(f"  Volume       : {volume:,.0f}    Ngay : {df.index[-1].strftime('%d/%m/%Y')}")

    score = result["composite_score"]
    lines.append("\n[DIEM TONG HOP]")
    lines.append(f"  {bar_ascii(score, 28)}")
    lines.append(f"  Tin hieu: {signal_label(result['signal'])}")

    lines.append("\n[DIEM TUNG NHOM]")
    lines.append(f"  {'Nhom':<25} {'Score':>6}  {'Trong so':>9}  Tin hieu chinh")
    lines.append("  " + "-" * 68)
    for label, key, wt in GROUPS:
        s    = (result["scores"][key] + 100) / 2
        sigs = " | ".join(strip_markup(x) for x in result["signals"][key][:2]) if result["signals"][key] else "-"
        lines.append(f"  {label:<25} {s:>6.1f}  {wt*100:>8.0f}%  {sigs}")

    rr = result["risk_reward"]
    lines.append("\n[QUAN LY RUI RO]")
    lines.append(f"  Gia hien tai : {fmt_price(price)} d")
    lines.append(f"  Stop Loss    : {fmt_price(result['stop_loss'])} d  ({(result['stop_loss']/price-1)*100:.1f}%)  <- cat lo neu gia cham")
    lines.append(f"  Muc tieu 1   : {fmt_price(result['target_1'])} d  (+{(result['target_1']/price-1)*100:.1f}%)")
    lines.append(f"  Muc tieu 2   : {fmt_price(result['target_2'])} d  (+{(result['target_2']/price-1)*100:.1f}%)")
    lines.append(f"  Ti le R:R    : {rr:.2f}  [{rr_note(rr)}]  (>= 2.0 la tot)")

    rsi_v = result["rsi"]; adx_v = result["adx"]; mfi_v = result["mfi"]
    vol_v = result["vol_ratio"]; atr_v = result["atr_pct"]; bb_v = result["bb_pct"]

    lines.append("\n[CHI SO KY THUAT CO BAN]")
    lines.append(f"  RSI(14)      : {rsi_v:.1f}   [{rsi_note(rsi_v)}]")
    lines.append(f"  ADX(14)      : {adx_v:.1f}   [{adx_note(adx_v)}]")
    lines.append(f"  MFI(14)      : {mfi_v:.1f}   [{mfi_note(mfi_v)}]")
    lines.append(f"  Volume Ratio : {vol_v:.2f}x  [{vol_note(vol_v)}]")
    lines.append(f"  ATR%         : {atr_v:.1f}%  (bien dong trung binh/ngay)")
    lines.append(f"  BB %B        : {bb_v:.2f}   [{bb_note(bb_v)}]")

    ema200_v   = result["ema200"]
    pct_ema200 = result["pct_vs_ema200"]
    roc_v      = result["roc"]
    sqz_on     = result["squeeze_on"]
    sqz_mom    = result["squeeze_momentum"]
    ema_trend  = result["ema_trend"]

    lines.append("\n[CHI SO BO SUNG]")
    lines.append(f"  EMA(200)     : {fmt_price(ema200_v)} d")
    lines.append(f"  Gia vs EMA200: {pct_ema200:+.1f}%  [{ema200_note(pct_ema200)}]")
    lines.append(f"  EMA Trend    : {ema_trend}  (↑↑↑=full bullish · ↓↓↓=full bearish)")
    lines.append(f"  ROC(10d)     : {roc_v:+.2f}%  (toc do tang/giam gia 10 phien)")
    lines.append(f"  Squeeze      : {'● DANG NEN -- but pha sap xay ra' if sqz_on else '○ Khong squeeze'}")
    lines.append(f"  Squeeze Mom  : {sqz_mom:+,.0f}  ({'Tich cuc' if sqz_mom > 0 else 'Tieu cuc'})")

    lines.append("\n[CANH BAO & TIN HIEU DAC BIET]")
    warnings = []
    if result["bearish_vol_div"]: warnings.append("!! CANH BAO: Volume Divergence am -- gia tang nhung volume thap, da tang thieu xac nhan")
    if result["rsi_bear_div"]:    warnings.append("!! CANH BAO: RSI Bearish Divergence -- gia dinh cao hon nhung RSI thap hon, rui ro dao chieu")
    if result["bullish_vol_div"]: warnings.append("++ TIN HIEU: Volume Divergence duong -- gia giam tren volume thap, luc ban dang can")
    if result["rsi_bull_div"]:    warnings.append("++ TIN HIEU: RSI Bullish Divergence -- gia day thap hon nhung RSI cao hon, tin hieu phuc hoi")
    if sqz_on:                    warnings.append(f"++ Squeeze dang nen -- momentum {'tich cuc' if sqz_mom > 0 else 'tieu cuc'}, theo doi but pha")
    for w in warnings:
        lines.append(f"  {w}")
    if not warnings:
        lines.append("  Khong co canh bao dac biet.")

    lines.append("\n[TIN HIEU CHI TIET TUNG NHOM]")
    for label, key, _ in GROUPS:
        sigs = result["signals"].get(key, [])
        if sigs:
            lines.append(f"  {label}:")
            for s in sigs:
                lines.append(f"    - {strip_markup(s)}")

    lines.append(f"\n{SEPT}")
    lines.append("HUONG DAN DOC TIN HIEU:")
    for sig, score_range, desc in LEGEND:
        lines.append(f"  {sig:<12} ({score_range}) : {desc}")
    lines.append("!! Phan tich ky thuat chi mang tinh tham khao. Khong phai loi khuyen dau tu.")
    return "\n".join(lines)


def build_txt_detail(symbol: str) -> str:
    r = L.analyze_symbol(symbol.upper())
    if "error" in r:
        return f"LOI [{symbol.upper()}]: {r['error']}"
    return txt_detail(symbol.upper(), r["_df"], r["_result"])


def build_txt_scan(symbols: list, top_n: Optional[int], skip_foreign: bool) -> str:
    results, errors = _run_scan(symbols, skip_foreign)
    if not results:
        return "Khong lay duoc du lieu. Kiem tra ket noi mang va API key."

    foreign_data = {}
    if not skip_foreign:
        print("  Dang tai khoi ngoai...")
        foreign_data = L.fetch_foreign_data([r["symbol"] for r in results])

    lines = []
    lines.append(SEP2)
    lines.append("VN STOCK ANALYST BOT -- BAO CAO PHAN TICH KY THUAT".center(72))
    lines.append(f"Thoi gian    : {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}".center(72))
    lines.append(f"Nguon du lieu: {' -> '.join(L.DATA_SOURCES)}".center(72))
    lines.append(SEP2)

    buy_cnt  = sum(1 for r in results if "BUY"  in r["signal"])
    sell_cnt = sum(1 for r in results if r["signal"] == "SELL")
    hold_cnt = len(results) - buy_cnt - sell_cnt
    top3     = sorted(results, key=lambda x: x["score"], reverse=True)[:3]

    lines.append("\n[TONG QUAN THI TRUONG]")
    lines.append(f"  Tong ma phan tich : {len(results)}")
    lines.append(f"  Tin hieu BUY      : {buy_cnt}  (STRONG BUY + BUY)")
    lines.append(f"  Tin hieu HOLD     : {hold_cnt} (HOLD + WATCH)")
    lines.append(f"  Tin hieu SELL     : {sell_cnt}")
    lines.append(f"  Top picks         : " + "  |  ".join(f"{r['symbol']} (score={r['score']:.0f})" for r in top3))
    if errors:
        lines.append(f"  Khong tai duoc    : " + ", ".join(e["symbol"] for e in errors))
    lines.append("")

    lines.append(txt_watchlist_table(results, foreign_data, top_n))

    sorted_r = sorted(results, key=lambda x: x["score"], reverse=True)
    if top_n:
        sorted_r = sorted_r[:top_n]

    lines.append("\n\n" + SEP2)
    lines.append("CHI TIET TUNG MA  (sap xep theo Score giam dan)".center(72))
    lines.append(SEP2)
    for r in sorted_r:
        lines.append("\n" + txt_detail(r["symbol"], r["_df"], r["_result"]))

    return "\n".join(lines)


# ═════════════════════════════════════════════════════════════════════════════
# FORMAT: MARKDOWN (.md)
# ═════════════════════════════════════════════════════════════════════════════

def md_watchlist_table(results: list, foreign_data: dict, top_n: Optional[int]) -> str:
    if top_n:
        results = sorted(results, key=lambda x: x["score"], reverse=True)[:top_n]
    has_foreign = bool(foreign_data and any(v is not None for v in foreign_data.values()))

    lines = []
    title = f"TOP {top_n}" if top_n else "WATCHLIST"
    lines.append(f"## 📊 {title} — Phân tích kỹ thuật\n")

    cols = ["Mã", "Giá (đ)", "Δ%", "Score", "Tín hiệu",
            "RSI", "ADX", "MFI", "VolX", "R:R",
            "TB20 (Tr.CP)", "EMA Trend", "BB%B", "ROC%", "SQZ"]
    if has_foreign:
        cols.append("KN Ròng (Tr.CP)")
    lines.append("| " + " | ".join(cols) + " |")
    lines.append("| " + " | ".join(["---:"] * len(cols)) + " |")

    sig_icons = {"STRONG BUY": "🟢 STRONG BUY", "BUY": "🟩 BUY",
                 "HOLD": "🟡 HOLD", "WATCH": "🟠 WATCH", "SELL": "🔴 SELL"}

    for r in results:
        fd  = (foreign_data or {}).get(r["symbol"])
        kn  = f"{fd['foreign_net']:+.2f}" if fd else "—"
        sqz = "🔴●" if r.get("squeeze_on") else "○"
        row = [
            f"**{r['symbol']}**",
            fmt_price(r["price"]),
            f"{r['chg_pct']:+.1f}%",
            f"**{r['score']:.0f}**",
            sig_icons.get(r["signal"], r["signal"]),
            f"{r['rsi']:.0f}",
            f"{r['adx']:.0f}",
            f"{r['mfi']:.0f}",
            f"{r['vol_ratio']:.1f}x",
            f"{r['rr']:.1f}",
            f"{r.get('vol_ma_20', 0):.2f}",
            r.get("ema_trend", "─"),
            f"{r.get('bb_pct', 0):.2f}",
            f"{r.get('roc', 0):+.1f}",
            sqz,
        ]
        if has_foreign:
            row.append(kn)
        lines.append("| " + " | ".join(row) + " |")

    lines.append("")
    lines.append("> **Chú thích cột:**")
    lines.append("> - **Score**: 0–100 · **RSI/ADX/MFI**: chỉ số kỹ thuật (14 phiên) · **VolX**: volume so với TB20")
    lines.append("> - **R:R**: Risk:Reward (≥2.0 là tốt) · **TB20**: thanh khoản TB 20 phiên (triệu CP)")
    lines.append("> - **EMA Trend**: ↑↑↑ full bullish → ↓↓↓ full bearish")
    lines.append("> - **BB%B**: <0.2 gần đáy BB (mua) · >0.8 gần đỉnh BB (bán)")
    lines.append("> - **SQZ**: 🔴● đang nén lực (sắp bứt phá) · ○ không squeeze")
    if has_foreign:
        lines.append("> - **KN Ròng**: khối ngoại ròng hôm nay (Tr.CP) · (+) mua ròng · (−) bán ròng")
    return "\n".join(lines)


def md_detail(symbol: str, df, result: dict) -> str:
    lines = []
    chg, chg_pct = L.get_price_change(df)
    price  = df["close"].iloc[-1]
    volume = df["volume"].iloc[-1]
    high52 = df["high"].rolling(min(252, len(df))).max().iloc[-1]
    low52  = df["low"].rolling(min(252, len(df))).min().iloc[-1]

    sig      = result["signal"]
    sig_icon = {"STRONG BUY": "🟢", "BUY": "🟩", "HOLD": "🟡", "WATCH": "🟠", "SELL": "🔴"}.get(sig, "⚪")
    direction = "▲" if chg >= 0 else "▼"

    lines.append(f"\n---\n")
    lines.append(f"## {sig_icon} {symbol} — Phân tích chi tiết\n")

    lines.append("### 📌 Thông tin giá\n")
    lines.append("| Chỉ số | Giá trị |")
    lines.append("| --- | ---: |")
    lines.append(f"| **Giá hiện tại** | **{fmt_price(price)} đ** |")
    lines.append(f"| Thay đổi | {direction} {fmt_price(abs(chg))} đ ({chg_pct:+.2f}%) |")
    lines.append(f"| 52W High / Low | {fmt_price(high52)} đ / {fmt_price(low52)} đ |")
    lines.append(f"| Volume | {volume:,.0f} |")
    lines.append(f"| Ngày | {df.index[-1].strftime('%d/%m/%Y')} |")
    lines.append("")

    score = result["composite_score"]
    filled = int(score / 5)
    bar = "█" * filled + "░" * (20 - filled)
    lines.append(f"### 🎯 Điểm tổng hợp\n")
    lines.append(f"`{bar}` **{score:.1f} / 100**\n")
    lines.append(f"**Tín hiệu: {sig_icon} {sig}**\n")

    lines.append("### 📂 Điểm từng nhóm\n")
    lines.append("| Nhóm | Score | Trọng số | Tín hiệu chính |")
    lines.append("| --- | ---: | ---: | --- |")
    for label, key, wt in GROUPS:
        s    = (result["scores"][key] + 100) / 2
        sigs = " · ".join(strip_markup(x) for x in result["signals"][key][:2]) if result["signals"][key] else "—"
        lines.append(f"| {label} | {s:.1f} | {wt*100:.0f}% | {sigs} |")
    lines.append("")

    rr = result["risk_reward"]
    lines.append("### 🛡️ Quản lý rủi ro\n")
    lines.append("| | Giá (đ) | % so với hiện tại | Ghi chú |")
    lines.append("| --- | ---: | ---: | --- |")
    lines.append(f"| **Giá hiện tại** | **{fmt_price(price)}** | — | |")
    lines.append(f"| 🔴 Stop Loss | {fmt_price(result['stop_loss'])} | {(result['stop_loss']/price-1)*100:.1f}% | Cắt lỗ nếu chạm |")
    lines.append(f"| 🟢 Mục tiêu 1 | {fmt_price(result['target_1'])} | +{(result['target_1']/price-1)*100:.1f}% | Kháng cự gần |")
    lines.append(f"| 🟢 Mục tiêu 2 | {fmt_price(result['target_2'])} | +{(result['target_2']/price-1)*100:.1f}% | Kỳ vọng xa hơn |")
    lines.append(f"| **Tỉ lệ R:R** | **{rr:.2f}** | | {rr_note(rr)} {'✅' if rr >= 2 else '⚠️' if rr >= 1.5 else '❌'} |")
    lines.append("")

    rsi_v = result["rsi"]; adx_v = result["adx"]; mfi_v = result["mfi"]
    vol_v = result["vol_ratio"]; atr_v = result["atr_pct"]; bb_v = result["bb_pct"]
    ema200_v   = result["ema200"]
    pct_ema200 = result["pct_vs_ema200"]
    roc_v      = result["roc"]
    sqz_on     = result["squeeze_on"]
    sqz_mom    = result["squeeze_momentum"]
    ema_trend  = result["ema_trend"]

    lines.append("### 📈 Chỉ số kỹ thuật\n")
    lines.append("| Chỉ số | Giá trị | Đánh giá |")
    lines.append("| --- | ---: | --- |")
    lines.append(f"| RSI (14) | {rsi_v:.1f} | {rsi_note(rsi_v)} |")
    lines.append(f"| ADX (14) | {adx_v:.1f} | {adx_note(adx_v)} |")
    lines.append(f"| MFI (14) | {mfi_v:.1f} | {mfi_note(mfi_v)} |")
    lines.append(f"| Volume Ratio | {vol_v:.2f}x | {vol_note(vol_v)} |")
    lines.append(f"| ATR% | {atr_v:.1f}% | Biến động TB/ngày |")
    lines.append(f"| BB %B | {bb_v:.2f} | {bb_note(bb_v)} |")
    lines.append(f"| EMA (200) | {fmt_price(ema200_v)} đ | |")
    lines.append(f"| Giá vs EMA200 | {pct_ema200:+.1f}% | {ema200_note(pct_ema200)} |")
    lines.append(f"| EMA Trend | {ema_trend} | ↑↑↑ full bullish · ↓↓↓ full bearish |")
    lines.append(f"| ROC (10d) | {roc_v:+.2f}% | Tốc độ tăng/giảm giá |")
    lines.append(f"| Squeeze | {'🔴 ĐANG NÉN' if sqz_on else '○ Không'} | {'Bứt phá sắp xảy ra' if sqz_on else '—'} |")
    lines.append(f"| Squeeze Mom | {sqz_mom:+,.0f} | {'Tích cực' if sqz_mom > 0 else 'Tiêu cực'} |")
    lines.append("")

    warnings = []
    if result["bearish_vol_div"]: warnings.append("⚠️ **Volume Divergence âm** — giá tăng nhưng volume thấp, đà tăng thiếu xác nhận")
    if result["rsi_bear_div"]:    warnings.append("⚠️ **RSI Bearish Divergence** — giá đỉnh cao hơn nhưng RSI thấp hơn, rủi ro đảo chiều")
    if result["bullish_vol_div"]: warnings.append("✅ **Volume Divergence dương** — giá giảm trên volume thấp, lực bán đang cạn")
    if result["rsi_bull_div"]:    warnings.append("✅ **RSI Bullish Divergence** — giá đáy thấp hơn nhưng RSI cao hơn, tín hiệu phục hồi")
    if sqz_on:                    warnings.append(f"🔴 **Squeeze đang nén** — momentum {'tích cực' if sqz_mom > 0 else 'tiêu cực'}, theo dõi bứt phá")

    lines.append("### ⚡ Cảnh báo & Tín hiệu đặc biệt\n")
    for w in (warnings or ["— Không có cảnh báo đặc biệt."]):
        lines.append(f"- {w}")
    lines.append("")

    lines.append("### 🔍 Tín hiệu chi tiết từng nhóm\n")
    for label, key, _ in GROUPS:
        sigs = result["signals"].get(key, [])
        if sigs:
            lines.append(f"**{label}:**")
            for s in sigs:
                lines.append(f"- {strip_markup(s)}")
            lines.append("")

    return "\n".join(lines)


def build_md_detail(symbol: str) -> str:
    r = L.analyze_symbol(symbol.upper())
    if "error" in r:
        return f"## ❌ Lỗi [{symbol.upper()}]\n\n{r['error']}"

    lines = []
    lines.append(f"# 📊 VN Stock Analyst — {symbol.upper()}")
    lines.append(f"*Thời gian: {datetime.now().strftime('%d/%m/%Y %H:%M')} · Nguồn: {' → '.join(L.DATA_SOURCES)}*\n")
    lines.append(md_detail(symbol.upper(), r["_df"], r["_result"]))
    lines.append("\n---\n")
    lines.append("### 📖 Hướng dẫn đọc tín hiệu\n")
    lines.append("| Tín hiệu | Ngưỡng | Ý nghĩa |")
    lines.append("| --- | --- | --- |")
    for sig, score_range, desc in LEGEND:
        lines.append(f"| {sig} | {score_range} | {desc} |")
    lines.append("\n> ⚠️ Phân tích kỹ thuật chỉ mang tính tham khảo. Không phải lời khuyên đầu tư.")
    return "\n".join(lines)


def build_md_scan(symbols: list, top_n: Optional[int], skip_foreign: bool) -> str:
    results, errors = _run_scan(symbols, skip_foreign)
    if not results:
        return "# ❌ Không lấy được dữ liệu\n\nKiểm tra kết nối mạng và API key."

    foreign_data = {}
    if not skip_foreign:
        print("  Đang tải khối ngoại...")
        foreign_data = L.fetch_foreign_data([r["symbol"] for r in results])

    lines = []
    lines.append(f"# 📊 VN Stock Analyst — Báo cáo phân tích kỹ thuật")
    lines.append(f"*Thời gian: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')} · Nguồn: {' → '.join(L.DATA_SOURCES)}*\n")

    buy_cnt  = sum(1 for r in results if "BUY"  in r["signal"])
    sell_cnt = sum(1 for r in results if r["signal"] == "SELL")
    hold_cnt = len(results) - buy_cnt - sell_cnt
    top3     = sorted(results, key=lambda x: x["score"], reverse=True)[:3]

    lines.append("## 🌐 Tổng quan thị trường\n")
    lines.append("| Chỉ số | Giá trị |")
    lines.append("| --- | --- |")
    lines.append(f"| Tổng mã phân tích | {len(results)} |")
    lines.append(f"| 🟢 Tín hiệu BUY | {buy_cnt} (STRONG BUY + BUY) |")
    lines.append(f"| 🟡 Tín hiệu HOLD | {hold_cnt} (HOLD + WATCH) |")
    lines.append(f"| 🔴 Tín hiệu SELL | {sell_cnt} |")
    lines.append(f"| 🏆 Top picks | " + " · ".join(f"**{r['symbol']}** (score={r['score']:.0f})" for r in top3) + " |")
    if errors:
        lines.append(f"| ❌ Không tải được | " + ", ".join(e["symbol"] for e in errors) + " |")
    lines.append("")

    lines.append(md_watchlist_table(results, foreign_data, top_n))
    lines.append("")

    sorted_r = sorted(results, key=lambda x: x["score"], reverse=True)
    if top_n:
        sorted_r = sorted_r[:top_n]

    lines.append("\n---\n")
    lines.append("## 🔬 Chi tiết từng mã *(sắp xếp theo Score giảm dần)*\n")
    for r in sorted_r:
        lines.append(md_detail(r["symbol"], r["_df"], r["_result"]))

    lines.append("\n---\n")
    lines.append("## 📖 Hướng dẫn đọc tín hiệu\n")
    lines.append("| Tín hiệu | Ngưỡng | Ý nghĩa |")
    lines.append("| --- | --- | --- |")
    for sig, score_range, desc in LEGEND:
        lines.append(f"| {sig} | {score_range} | {desc} |")
    lines.append("\n> ⚠️ Phân tích kỹ thuật chỉ mang tính tham khảo. Không phải lời khuyên đầu tư.")
    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Export báo cáo phân tích kỹ thuật VN Stock — txt hoặc Markdown",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Ví dụ:\n"
            "  python export_report.py                         # Watchlist, format txt\n"
            "  python export_report.py --format md             # Watchlist, format Markdown\n"
            "  python export_report.py -s ACB --format md      # Chi tiết ACB, Markdown\n"
            "  python export_report.py -t 10 --format md       # Top 10, Markdown\n"
            "  python export_report.py -w VCB ACB HPG          # Watchlist tuỳ chỉnh\n"
            "  python export_report.py --no-foreign            # Bỏ qua khối ngoại\n"
            "  python export_report.py -s ACB -o acb.md        # Tên file tuỳ chỉnh\n"
        )
    )
    parser.add_argument("--symbol",     "-s", type=str,   help="Chi tiết 1 mã (vd: ACB)")
    parser.add_argument("--top",        "-t", type=int,   help="Chỉ lấy top N mã tốt nhất")
    parser.add_argument("--watchlist",  "-w", nargs="+",  help="Danh sách mã tuỳ chỉnh")
    parser.add_argument("--output",     "-o", type=str,   default=None, help="Tên file output")
    parser.add_argument("--format",     "-f", choices=["txt", "md"], default="txt",
                        help="Format output: txt (mặc định) hoặc md (Markdown — AI đọc tốt hơn)")
    parser.add_argument("--no-foreign", action="store_true", help="Bỏ qua khối ngoại")
    parser.add_argument("--source", "-S", nargs="+",
                        choices=["VCI", "KBS", "vci", "kbs"], default=["VCI", "KBS"],
                        help="Nguồn dữ liệu (mặc định: VCI KBS)")
    args = parser.parse_args()

    L.DATA_SOURCES = [s.upper() for s in args.source]
    fmt = args.format
    ext = fmt  # "txt" hoặc "md"

    if args.output:
        out_path = args.output
    else:
        ts      = datetime.now().strftime("%Y%m%d_%H%M")
        sym_tag = args.symbol.upper() if args.symbol else "watchlist"
        out_path = f"report_{sym_tag}_{ts}.{ext}"

    print(f"\nVN Stock Analyst — Xuất báo cáo [{fmt.upper()}]")
    print(f"Output : {out_path}")
    print("-" * 50)

    if args.symbol:
        report = build_md_detail(args.symbol) if fmt == "md" else build_txt_detail(args.symbol)
    else:
        symbols = [s.upper() for s in args.watchlist] if args.watchlist else L.DEFAULT_WATCHLIST
        report  = build_md_scan(symbols, args.top, args.no_foreign) if fmt == "md" \
                  else build_txt_scan(symbols, args.top, args.no_foreign)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"\n✓ Đã lưu: {out_path}")
    print(f"  Kích thước : {len(report):,} ký tự  (~{len(report.splitlines()):,} dòng)")
    if fmt == "md":
        print(f"  → Upload file .md này thẳng vào Claude / ChatGPT để phân tích!")
    else:
        print(f"  → Upload file .txt này cho AI đọc và phân tích.")


if __name__ == "__main__":
    main()
